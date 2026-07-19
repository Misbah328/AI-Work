"""
DNA Gen MVP -- FastAPI backend.

Implements the software-only slice of the master architecture doc that's
honestly buildable without physical printers, cameras, or trained deep
models (see module docstrings for exactly which classical technique stands
in for which doc-recommended production component, and why):

  crypto.py     -> §1 UID structure, §8 key hierarchy
  watermark.py  -> §2 print-resilient watermark (DCT baseline + RS ECC)
  sync.py       -> §2.3 synchronization / rectification (ArUco substitute for STN)
  cdp.py        -> §4 Tier-1 copy-detection pattern
  distortion.py -> §3 print-channel simulator (non-differentiable, demo-only)
  visual.py     -> §5 visual anomaly heuristic (aHash substitute for contrastive net)
  fusion.py     -> §7 fusion/decision engine
  db.py         -> §8 registry + hash-chained ledger

Physical print-and-photograph validation -- the doc's actual Phase-0 gate
(§15/§17) -- is out of scope for a web demo and is called out as such
wherever it matters.
"""
import base64
import hashlib
import json
import time
from pathlib import Path

import logging

import cv2
import numpy as np
from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import cdp, crypto, db, distortion, fusion, sync, visual, watermark

logger = logging.getLogger("dnagen")

app = FastAPI(title="DNA Gen MVP API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def _unhandled_exception_handler(request: Request, exc: Exception):
    # A bare unhandled exception otherwise reaches the client as an opaque,
    # non-JSON 500 -- which the frontend's `handle()` can't parse into a useful
    # message. Logging it server-side and returning structured JSON means a
    # real bug shows up as a readable error in the UI instead of "Failed to
    # fetch" (that specific message is what a *network*-level failure -- e.g.
    # backend not running -- looks like; this handler is for bugs once a
    # request actually lands).
    logger.exception("Unhandled exception on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": f"Internal error: {exc}"})

DATA_DIR = Path(__file__).parent.parent / "data"
REF_DIR = DATA_DIR / "references"
REF_DIR.mkdir(parents=True, exist_ok=True)


@app.on_event("startup")
def _startup():
    db.init_db()


# ---------- helpers ----------

def _stable_id(namespace: str, *parts, bits: int) -> int:
    h = hashlib.sha256((namespace + ":" + ":".join(map(str, parts))).encode()).digest()
    return int.from_bytes(h[:4], "big") % (1 << bits)


def _decode_upload(file_bytes: bytes) -> np.ndarray:
    arr = np.frombuffer(file_bytes, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise HTTPException(
            400,
            "Could not decode image file -- use a common format such as PNG or JPEG "
            "(HEIC/HEIC photos straight off an iPhone are not supported; export/convert to JPEG first)",
        )
    return img


def _encode_png_b64(img: np.ndarray) -> str:
    ok, buf = cv2.imencode(".png", img)
    if not ok:
        raise HTTPException(500, "Encoding failure")
    return base64.b64encode(buf.tobytes()).decode()


def _blur_variance(img: np.ndarray) -> float:
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def _uid_to_str(uid: int) -> str:
    return str(uid)


# ---------- brands ----------

@app.post("/api/brands")
def create_brand(name: str = Form(...)):
    brand_id = db.create_brand(name.strip())
    db.append_ledger("brand_created", {"brand_id": brand_id, "name": name.strip()})
    return {"brand_id": brand_id, "name": name.strip()}


@app.get("/api/brands")
def get_brands():
    return db.list_brands()


# ---------- enrollment ----------

@app.post("/api/enroll")
async def enroll(
    brand_name: str = Form(...),
    sku_name: str = Form(...),
    batch_label: str = Form(...),
    file: UploadFile = File(...),
):
    brand_id = db.create_brand(brand_name.strip())
    sku_id = _stable_id("sku", brand_id, sku_name.strip().lower(), bits=crypto.BITS["sku_id"])
    batch_id = _stable_id("batch", brand_id, sku_id, batch_label.strip().lower(), bits=crypto.BITS["batch_id"])
    unit_serial = db.next_unit_serial(brand_id, sku_id, batch_id)
    if unit_serial >= (1 << crypto.BITS["unit_serial"]):
        raise HTTPException(400, "Batch unit serial space exhausted")

    enrollment = crypto.mint_uid(brand_id, sku_id, batch_id, unit_serial)
    uid_str = _uid_to_str(enrollment.uid)

    raw = await file.read()
    src_img = _decode_upload(raw)

    watermarked, original = watermark.embed_watermark(src_img, enrollment.uid)
    # PSNR/SSIM measure the *invisible* watermark only -- the sync markers and CDP
    # patch are deliberately visible (doc §4), so including them here would misreport
    # the perceptual-invisibility metric the brand-approval threshold (doc §12) cares about.
    psnr, ssim = watermark.psnr_ssim(original, watermarked)
    canvas = sync.embed_markers(watermarked)
    canvas = cdp.embed_patch(canvas, enrollment.uid, watermark.CDP_ZONE)

    ref_path = REF_DIR / f"{uid_str}.png"
    cv2.imwrite(str(ref_path), canvas)

    cdp_bits = cdp.reference_bits(enrollment.uid)

    db.save_enrollment(
        {
            "uid": uid_str,
            "brand_id": brand_id,
            "sku_id": sku_id,
            "sku_name": sku_name.strip(),
            "batch_id": batch_id,
            "batch_label": batch_label.strip(),
            "unit_serial": unit_serial,
            "mac4": enrollment.mac4,
            "signature": enrollment.signature,
            "cdp_reference": json.dumps(cdp_bits.tolist()),
            "reference_thumb_path": str(ref_path),
            "psnr": psnr,
            "ssim": ssim,
            "created_at": time.time(),
        }
    )
    db.append_ledger(
        "enroll",
        {"uid": uid_str, "brand_id": brand_id, "sku_id": sku_id, "batch_id": batch_id, "unit_serial": unit_serial},
    )

    return {
        "uid": uid_str,
        "uid_hex": f"{enrollment.uid:024x}",
        "brand_id": brand_id,
        "brand_name": brand_name.strip(),
        "sku_id": sku_id,
        "sku_name": sku_name.strip(),
        "batch_id": batch_id,
        "batch_label": batch_label.strip(),
        "unit_serial": unit_serial,
        "mac4": enrollment.mac4,
        "signature": enrollment.signature,
        "psnr_db": round(psnr, 2),
        "ssim": round(ssim, 4),
        "watermarked_image_png_b64": _encode_png_b64(canvas),
    }


@app.get("/api/enrollments")
def get_enrollments():
    rows = db.list_enrollments()
    for r in rows:
        r.pop("cdp_reference", None)
        r.pop("reference_thumb_path", None)
    return rows


@app.post("/api/enrollments/{uid}/revoke")
def revoke(uid: str):
    if not db.get_enrollment(uid):
        raise HTTPException(404, "UID not found")
    db.revoke_enrollment(uid)
    db.append_ledger("revoke", {"uid": uid})
    return {"ok": True}


@app.get("/api/registry/{uid}")
def registry_lookup(uid: str):
    rec = db.get_enrollment(uid)
    if not rec:
        raise HTTPException(404, "UID not found in registry")
    return {
        "uid": rec["uid"],
        "brand_id": rec["brand_id"],
        "sku_name": rec["sku_name"],
        "batch_label": rec["batch_label"],
        "unit_serial": rec["unit_serial"],
        "revoked": bool(rec["revoked"]),
        "signature_valid": crypto.verify_signature(int(rec["uid"]), rec["signature"]),
        "enrolled_at": rec["created_at"],
    }


# ---------- distortion simulation (demo utility, stands in for a real photo) ----------

@app.post("/api/simulate-distortion")
async def simulate_distortion(
    file: UploadFile = File(...),
    level: str = Form("moderate"),
    generations: int = Form(1),
):
    raw = await file.read()
    img = _decode_upload(raw)
    out = distortion.apply_print_scan(img, level=level, generations=generations)
    return {"image_png_b64": _encode_png_b64(out), "level": level, "generations": generations}


# ---------- verification ----------

@app.post("/api/verify")
async def verify(file: UploadFile = File(...), location: str = Form("")):
    raw = await file.read()
    captured = _decode_upload(raw)

    quality_ok = _blur_variance(captured) > 15.0  # heuristic Laplacian-variance floor

    rectified, sync_result = sync.rectify(captured)
    used_fallback = False
    if rectified is None:
        rectified = cv2.resize(captured, (watermark.CANVAS_SIZE, watermark.CANVAS_SIZE))
        used_fallback = True

    decode_result = watermark.decode_watermark(rectified)

    uid_str = None
    fields = None
    enrollment = None
    mac_valid = False
    record_found = False
    record_revoked = False

    if decode_result.success:
        uid_str = _uid_to_str(decode_result.uid)
        fields = crypto.unpack_uid(decode_result.uid)
        mac_valid = crypto.verify_mac4(
            fields["brand_id"], fields["sku_id"], fields["batch_id"], fields["unit_serial"], fields["mac"]
        )
        enrollment = db.get_enrollment(uid_str)
        record_found = enrollment is not None
        record_revoked = bool(enrollment["revoked"]) if enrollment else False

    cdp_similarity = 0.0
    visual_anomaly = 1.0
    if enrollment:
        ref_bits = np.array(json.loads(enrollment["cdp_reference"]), dtype=np.uint8)
        captured_bits = cdp.extract_bits(rectified, watermark.CDP_ZONE)
        raw_sim = cdp.similarity(captured_bits, ref_bits)
        cdp_similarity = cdp.generation_loss_penalty(raw_sim)

        ref_img = cv2.imread(enrollment["reference_thumb_path"])
        if ref_img is not None:
            visual_anomaly = visual.anomaly_score(rectified, ref_img)

    replay_risk = 0.0
    if uid_str:
        recent = db.recent_scans_for_uid(uid_str, limit=1)
        if recent:
            last = recent[0]
            dt = time.time() - last["created_at"]
            same_loc = (location or "").strip().lower() == (last["location"] or "").strip().lower()
            if not same_loc and location and last["location"] and dt < 300:
                replay_risk = 0.9
            elif dt < 3:
                replay_risk = 0.5

    fusion_input = fusion.FusionInput(
        decode_success=decode_result.success,
        ecc_status=decode_result.ecc_status,
        decode_confidence=decode_result.decode_confidence,
        sync_confidence=sync_result.confidence,
        cdp_similarity=cdp_similarity,
        visual_anomaly=visual_anomaly,
        mac_valid=mac_valid,
        record_found=record_found,
        record_revoked=record_revoked,
        replay_risk=replay_risk,
    )
    result = fusion.fuse(fusion_input)

    if not quality_ok:
        result.explanation.insert(0, "Capture quality is low (blurry/low-detail) -- result may be unreliable")

    db.save_scan(uid_str, result.verdict, result.confidence, result.signals, result.explanation, location or None)
    db.append_ledger(
        "scan",
        {"uid": uid_str, "verdict": result.verdict, "confidence": round(result.confidence, 3), "location": location},
    )

    return {
        "verdict": result.verdict,
        "confidence": round(result.confidence, 4),
        "explanation": result.explanation,
        "signals": result.signals,
        "quality_ok": quality_ok,
        "used_fallback_rectification": used_fallback,
        "uid": uid_str,
        "fields": fields,
        "product": (
            {
                "brand_id": enrollment["brand_id"],
                "sku_name": enrollment["sku_name"],
                "batch_label": enrollment["batch_label"],
                "unit_serial": enrollment["unit_serial"],
            }
            if enrollment
            else None
        ),
        "rectified_preview_png_b64": _encode_png_b64(rectified),
    }


# ---------- dashboard ----------

@app.get("/api/scans")
def get_scans(limit: int = 200):
    rows = db.list_scans(limit=limit)
    for r in rows:
        r["signals"] = json.loads(r.pop("signals_json"))
        r["explanation"] = json.loads(r.pop("explanation_json"))
    return rows


@app.get("/api/stats")
def get_stats():
    return db.stats()


@app.get("/api/ledger/verify")
def ledger_verify():
    return db.verify_ledger()


@app.get("/api/health")
def health():
    return {"ok": True, "registry_pubkey": crypto.registry_public_key_hex()}
