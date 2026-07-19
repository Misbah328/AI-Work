"""
Print-resilient watermark: classical DCT mid-band coefficient-pair embedding
with spatial redundancy + Reed-Solomon ECC.

This is the doc's §2.2 "DCT mid-band" baseline, deliberately chosen over a
learned encoder/decoder (StegaStamp/HiDDeN-style) because that approach
requires real paired print-scan training data and GPU training infrastructure
neither of which exist in this environment (see §2.4). The doc itself
flags DCT mid-band as "good baseline, insufficient alone" for the full
production system, and recommends it as the Phase-1 floor to beat with a
learned model later -- that is exactly the role it plays here.

Scheme, per 8x8 luma block:
  - Take the block's 2D DCT.
  - Compare two fixed mid-frequency coefficients (positions P1, P2).
  - Perturb both symmetrically so |c[P1]| - |c[P2]| exceeds +DELTA (bit=1)
    or is below -DELTA (bit=0), by at least a minimum margin.
  - Mid-band is chosen deliberately: high-frequency coefficients die under
    JPEG/blur, low-frequency (DC-adjacent) perturbation is visually obvious.

Each payload bit is repeated across R blocks, scattered across the canvas
(not clustered) so a localized crease/glare/scratch cannot wipe out one bit
entirely. Decoding soft-votes across the R copies, then Reed-Solomon corrects
residual byte errors.
"""
from dataclasses import dataclass

import numpy as np
import cv2
from reedsolo import RSCodec, ReedSolomonError

from .crypto import TOTAL_BITS, uid_to_bytes, bytes_to_uid

CANVAS_SIZE = 512          # working canvas, px (square)
BLOCK = 8                  # DCT block size
RS_PARITY_BYTES = 10       # correct up to 5 byte errors out of 22
PAYLOAD_BYTES = TOTAL_BITS // 8         # 12
CODEWORD_BYTES = PAYLOAD_BYTES + RS_PARITY_BYTES  # 22
CODEWORD_BITS = CODEWORD_BYTES * 8       # 176
REDUNDANCY = 10             # copies of each bit across the canvas
DELTA = 32.0                # DCT coefficient margin (embedding strength)
P1 = (2, 3)                 # mid-band coefficient pair -- empirically the best
P2 = (3, 2)                 # survival/invisibility tradeoff of the pairs tried (see git history)

# Reserve these pixel regions (aligned to CANVAS_SIZE) for ArUco sync markers
# and the CDP patch -- watermark blocks must avoid overlapping them.
MARKER_ZONE = 128            # corner square, px -- must stay in sync with sync.py's marker+quiet-zone sizing
CDP_ZONE = (176, 340, 160, 160)  # x, y, w, h -- centered along bottom edge, clear of all four corner marker zones

_rs = RSCodec(RS_PARITY_BYTES)


def _reserved(bx: int, by: int) -> bool:
    """True if block-pixel top-left (bx,by) falls in a reserved zone."""
    for cx, cy in [(0, 0), (CANVAS_SIZE - MARKER_ZONE, 0),
                   (0, CANVAS_SIZE - MARKER_ZONE), (CANVAS_SIZE - MARKER_ZONE, CANVAS_SIZE - MARKER_ZONE)]:
        if cx <= bx < cx + MARKER_ZONE and cy <= by < cy + MARKER_ZONE:
            return True
    zx, zy, zw, zh = CDP_ZONE
    if zx <= bx < zx + zw and zy <= by < zy + zh:
        return True
    return False


def _block_positions() -> list:
    positions = []
    for by in range(0, CANVAS_SIZE, BLOCK):
        for bx in range(0, CANVAS_SIZE, BLOCK):
            if not _reserved(bx, by):
                positions.append((bx, by))
    return positions


_ALL_BLOCKS = _block_positions()


def _bit_block_map(seed: int) -> list:
    """Deterministic scatter assignment: for each of CODEWORD_BITS bits,
    pick REDUNDANCY block positions spread across the canvas (not clustered)."""
    rng = np.random.default_rng(seed)
    needed = CODEWORD_BITS * REDUNDANCY
    if needed > len(_ALL_BLOCKS):
        raise RuntimeError("Canvas too small for payload redundancy")
    order = rng.permutation(len(_ALL_BLOCKS))[:needed]
    mapping = []
    for bit in range(CODEWORD_BITS):
        idxs = order[bit * REDUNDANCY:(bit + 1) * REDUNDANCY]
        mapping.append([_ALL_BLOCKS[i] for i in idxs])
    return mapping


CANONICAL_SEED = 0xD5A6E17E
"""Fixed scatter seed shared by every unit of a given format_version.

Note: the bit->block scatter layout *cannot* be keyed per-UID, because the
decoder has no oracle for the UID before it has decoded it -- that's exactly
the chicken-and-egg the doc's synchronization template solves at the format
level, not the per-unit level. Per-unit secrecy instead comes from the MAC/
signature, not from hiding the embedding layout."""


def encode_payload(uid: int) -> bytes:
    """UID (12 bytes) -> RS codeword (22 bytes)."""
    payload = uid_to_bytes(uid)
    return bytes(_rs.encode(payload))


def _embed_bit(y_channel: np.ndarray, bx: int, by: int, bit: int) -> None:
    """Sets dct[P1] - dct[P2] to exactly +-DELTA, split symmetrically around
    their current midpoint (minimizes the visual change vs. their original
    values). Setting an explicit target -- rather than nudging by a fixed
    offset -- avoids a sign-flip failure mode: when the original coefficients
    are near zero (flat/low-detail image regions), an offset nudge can push a
    coefficient past zero and invert the intended abs()-based relationship,
    silently destroying the embedded bit. A direct signed-difference target
    has no such edge case."""
    block = y_channel[by:by + BLOCK, bx:bx + BLOCK].astype(np.float32)
    dct = cv2.dct(block)
    c1, c2 = dct[P1], dct[P2]
    mid = (c1 + c2) / 2.0
    target_sign = 1 if bit == 1 else -1
    half = DELTA / 2.0
    dct[P1] = mid + target_sign * half
    dct[P2] = mid - target_sign * half
    y_channel[by:by + BLOCK, bx:bx + BLOCK] = cv2.idct(dct)


def _read_bit(y_channel: np.ndarray, bx: int, by: int) -> float:
    """Returns a soft vote in [-1, 1]: sign = bit guess, magnitude = confidence."""
    block = y_channel[by:by + BLOCK, bx:bx + BLOCK].astype(np.float32)
    dct = cv2.dct(block)
    diff = dct[P1] - dct[P2]
    return float(np.clip(diff / DELTA, -1.0, 1.0))


def embed_watermark(bgr_image: np.ndarray, uid: int) -> tuple:
    """Resizes to the canonical canvas and embeds the UID+ECC payload.
    Returns (watermarked_bgr, canvas_original_bgr) both at CANVAS_SIZE."""
    canvas = cv2.resize(bgr_image, (CANVAS_SIZE, CANVAS_SIZE), interpolation=cv2.INTER_AREA)
    original = canvas.copy()

    ycrcb = cv2.cvtColor(canvas, cv2.COLOR_BGR2YCrCb).astype(np.float32)
    y = ycrcb[:, :, 0].copy()

    codeword = encode_payload(uid)
    bits = []
    for byte in codeword:
        for i in range(7, -1, -1):
            bits.append((byte >> i) & 1)

    mapping = _bit_block_map(CANONICAL_SEED)
    for bit, positions in zip(bits, mapping):
        for (bx, by) in positions:
            _embed_bit(y, bx, by, bit)

    ycrcb[:, :, 0] = np.clip(y, 0, 255)
    watermarked = cv2.cvtColor(ycrcb.astype(np.uint8), cv2.COLOR_YCrCb2BGR)
    return watermarked, original


@dataclass
class DecodeResult:
    success: bool
    uid: int | None
    ecc_status: str          # "clean" | "corrected" | "failed"
    bit_error_rate: float    # fraction of soft votes that disagreed with final decision
    decode_confidence: float  # mean |soft vote| magnitude, 0..1
    bytes_corrected: int


def decode_watermark(bgr_canvas: np.ndarray) -> DecodeResult:
    """bgr_canvas must already be geometrically rectified to CANVAS_SIZE x CANVAS_SIZE."""
    if bgr_canvas.shape[0] != CANVAS_SIZE or bgr_canvas.shape[1] != CANVAS_SIZE:
        bgr_canvas = cv2.resize(bgr_canvas, (CANVAS_SIZE, CANVAS_SIZE), interpolation=cv2.INTER_AREA)

    ycrcb = cv2.cvtColor(bgr_canvas, cv2.COLOR_BGR2YCrCb).astype(np.float32)
    y = ycrcb[:, :, 0]

    mapping = _bit_block_map(CANONICAL_SEED)

    votes = []
    for positions in mapping:
        soft = [_read_bit(y, bx, by) for (bx, by) in positions]
        votes.append(float(np.mean(soft)))

    bits = [1 if v >= 0 else 0 for v in votes]
    decode_confidence = float(np.mean([abs(v) for v in votes]))

    byte_vals = bytearray()
    for i in range(0, len(bits), 8):
        byte = 0
        for b in bits[i:i + 8]:
            byte = (byte << 1) | b
        byte_vals.append(byte)

    try:
        decoded = _rs.decode(bytes(byte_vals))
        payload, _, corrected_ecc = decoded if isinstance(decoded, tuple) else (decoded, None, [])
        n_corrected = len(corrected_ecc) if corrected_ecc is not None else 0
        status = "clean" if n_corrected == 0 else "corrected"
        uid = bytes_to_uid(bytes(payload))
        # recompute an honest BER: fraction of low-confidence (near-zero-margin) votes
        ber = float(np.mean([abs(v) < 0.15 for v in votes]))
        return DecodeResult(True, uid, status, ber, decode_confidence, n_corrected)
    except ReedSolomonError:
        ber = float(np.mean([abs(v) < 0.15 for v in votes]))
        return DecodeResult(False, None, "failed", ber, decode_confidence, 0)


def psnr_ssim(original_bgr: np.ndarray, watermarked_bgr: np.ndarray) -> tuple:
    mse = float(np.mean((original_bgr.astype(np.float32) - watermarked_bgr.astype(np.float32)) ** 2))
    psnr = 99.0 if mse == 0 else 20 * np.log10(255.0 / np.sqrt(mse))

    def _ssim_gray(a, b):
        a = cv2.cvtColor(a, cv2.COLOR_BGR2GRAY).astype(np.float64)
        b = cv2.cvtColor(b, cv2.COLOR_BGR2GRAY).astype(np.float64)
        C1, C2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
        mu_a, mu_b = a.mean(), b.mean()
        var_a, var_b = a.var(), b.var()
        cov = ((a - mu_a) * (b - mu_b)).mean()
        return ((2 * mu_a * mu_b + C1) * (2 * cov + C2)) / ((mu_a ** 2 + mu_b ** 2 + C1) * (var_a + var_b + C2))

    ssim = float(_ssim_gray(original_bgr, watermarked_bgr))
    return float(psnr), ssim
