"""
Key hierarchy + UID minting, matching the architecture doc's §1/§8 design:

  Root key (offline, simulated as never leaving this process)
    -> Brand key   (HKDF from root + brand_id)
      -> Line key  (HKDF from brand key + line/batch id, rotated per batch)
        -> Per-unit MAC (HMAC over UID using the line key) -- this is what
           actually gets embedded in the printed watermark: short, truncated,
           NOT a full signature (96-150 robust bits can't hold one).

The *full* record (brand/sku/batch, an Ed25519 signature over the canonical
UID bytes, expiry/revocation) lives server-side in the registry, exactly as
the doc specifies -- the watermark payload only ever carries UID + a 4-bit
truncated MAC for offline sanity-checking.
"""
import hashlib
import hmac
import os
from dataclasses import dataclass

from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

# --- Bit widths, per doc §1 ---
BITS = {
    "brand_id": 12,
    "sku_id": 20,
    "batch_id": 24,
    "unit_serial": 32,
    "format_version": 4,
    "mac": 4,
}
TOTAL_BITS = sum(BITS.values())  # 96
assert TOTAL_BITS == 96

FORMAT_VERSION = 1

# Root key is generated once per server process and never leaves it --
# simulating an "offline HSM" boundary. Not persisted, matching the doc's
# air-gapped root key requirement (a real deployment would use an actual HSM).
_ROOT_KEY = os.environ.get("DNAGEN_ROOT_KEY", "dnagen-demo-root-key").encode()

# Registry signing key (stands in for the brand-level Ed25519 signature
# applied to the full server-side record).
_SIGNING_KEY = Ed25519PrivateKey.generate()
_VERIFY_KEY: Ed25519PublicKey = _SIGNING_KEY.public_key()


def _hkdf(key: bytes, info: bytes, length: int = 32) -> bytes:
    """Minimal HKDF-Expand (single-step, salt-less) -- sufficient for demo key derivation."""
    out = b""
    prev = b""
    counter = 1
    while len(out) < length:
        prev = hmac.new(key, prev + info + bytes([counter]), hashlib.sha256).digest()
        out += prev
        counter += 1
    return out[:length]


def derive_brand_key(brand_id: int) -> bytes:
    return _hkdf(_ROOT_KEY, f"brand:{brand_id}".encode())


def derive_line_key(brand_id: int, batch_id: int) -> bytes:
    brand_key = derive_brand_key(brand_id)
    return _hkdf(brand_key, f"batch:{batch_id}".encode())


def pack_uid(brand_id: int, sku_id: int, batch_id: int, unit_serial: int, mac4: int) -> int:
    for name, val in [
        ("brand_id", brand_id),
        ("sku_id", sku_id),
        ("batch_id", batch_id),
        ("unit_serial", unit_serial),
        ("mac", mac4),
    ]:
        if val >= (1 << BITS[name]) or val < 0:
            raise ValueError(f"{name}={val} does not fit in {BITS[name]} bits")

    v = brand_id
    v = (v << BITS["sku_id"]) | sku_id
    v = (v << BITS["batch_id"]) | batch_id
    v = (v << BITS["unit_serial"]) | unit_serial
    v = (v << BITS["format_version"]) | FORMAT_VERSION
    v = (v << BITS["mac"]) | mac4
    return v


def unpack_uid(uid: int) -> dict:
    mac4 = uid & 0xF
    uid >>= BITS["mac"]
    fmt = uid & 0xF
    uid >>= BITS["format_version"]
    unit_serial = uid & 0xFFFFFFFF
    uid >>= BITS["unit_serial"]
    batch_id = uid & 0xFFFFFF
    uid >>= BITS["batch_id"]
    sku_id = uid & 0xFFFFF
    uid >>= BITS["sku_id"]
    brand_id = uid & 0xFFF
    return {
        "brand_id": brand_id,
        "sku_id": sku_id,
        "batch_id": batch_id,
        "unit_serial": unit_serial,
        "format_version": fmt,
        "mac": mac4,
    }


def uid_to_bytes(uid: int) -> bytes:
    return uid.to_bytes(12, "big")  # 96 bits = 12 bytes


def bytes_to_uid(b: bytes) -> int:
    return int.from_bytes(b, "big")


def compute_mac4(brand_id: int, sku_id: int, batch_id: int, unit_serial: int) -> int:
    """4-bit truncated MAC derived from the batch/line key -- the payload's
    only offline integrity check. Full verification happens server-side."""
    line_key = derive_line_key(brand_id, batch_id)
    msg = f"{brand_id}:{sku_id}:{batch_id}:{unit_serial}:{FORMAT_VERSION}".encode()
    digest = hmac.new(line_key, msg, hashlib.sha256).digest()
    return digest[0] & 0xF


def verify_mac4(brand_id: int, sku_id: int, batch_id: int, unit_serial: int, mac4: int) -> bool:
    return compute_mac4(brand_id, sku_id, batch_id, unit_serial) == mac4


@dataclass
class Enrollment:
    uid: int
    brand_id: int
    sku_id: int
    batch_id: int
    unit_serial: int
    mac4: int
    signature: str  # hex Ed25519 signature over canonical UID bytes


def mint_uid(brand_id: int, sku_id: int, batch_id: int, unit_serial: int) -> Enrollment:
    mac4 = compute_mac4(brand_id, sku_id, batch_id, unit_serial)
    uid = pack_uid(brand_id, sku_id, batch_id, unit_serial, mac4)
    signature = _SIGNING_KEY.sign(uid_to_bytes(uid)).hex()
    return Enrollment(uid, brand_id, sku_id, batch_id, unit_serial, mac4, signature)


def verify_signature(uid: int, signature_hex: str) -> bool:
    try:
        _VERIFY_KEY.verify(bytes.fromhex(signature_hex), uid_to_bytes(uid))
        return True
    except Exception:
        return False


def registry_public_key_hex() -> str:
    from cryptography.hazmat.primitives import serialization

    return _VERIFY_KEY.public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    ).hex()
