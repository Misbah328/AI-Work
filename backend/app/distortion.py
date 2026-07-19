"""
Print-scan channel simulator -- a lightweight, non-differentiable stand-in
for the doc's §3 "print-channel digital twin." It applies the same real
distortion *families* the doc lists (geometric warp, blur/MTF, halftone-like
noise, tone/gamma shift, JPEG recompression) so the demo can show the
watermark/CDP pipeline actually surviving a simulated photograph of a printed
label, rather than only ever seeing pristine round-trip images.

This is explicitly NOT a differentiable twin and is not used for any
training loop -- it exists only to produce believable in-demo "photo of the
printed package" test images. Real robustness numbers require the doc's
§2.4 real print-and-photograph calibration loop, which this cannot replace.
"""
import cv2
import numpy as np

LEVELS = {
    "none": dict(blur=0.0, noise=0.0, jpeg_q=100, rotate=0.0, perspective=0.0, gamma=1.0, brightness=0),
    "light": dict(blur=0.6, noise=4.0, jpeg_q=85, rotate=1.5, perspective=0.01, gamma=1.05, brightness=5),
    "moderate": dict(blur=1.1, noise=9.0, jpeg_q=65, rotate=4.0, perspective=0.02, gamma=1.15, brightness=-10),
    "heavy": dict(blur=1.8, noise=16.0, jpeg_q=45, rotate=8.0, perspective=0.035, gamma=1.3, brightness=-20),
}


def _rotate_and_warp(img: np.ndarray, rotate_deg: float, perspective: float) -> np.ndarray:
    h, w = img.shape[:2]
    center = (w / 2, h / 2)
    M = cv2.getRotationMatrix2D(center, rotate_deg, 1.0)
    rotated = cv2.warpAffine(img, M, (w, h), borderMode=cv2.BORDER_REPLICATE)

    if perspective > 0:
        src = np.float32([[0, 0], [w, 0], [w, h], [0, h]])
        jitter = perspective * min(w, h)
        rng = np.random.default_rng(int(rotate_deg * 1000) + 1)
        offsets = rng.uniform(-jitter, jitter, size=(4, 2)).astype(np.float32)
        dst = src + offsets
        Hm = cv2.getPerspectiveTransform(src, dst)
        rotated = cv2.warpPerspective(rotated, Hm, (w, h), borderMode=cv2.BORDER_REPLICATE)
    return rotated


def _halftone_like_noise(img: np.ndarray, sigma: float) -> np.ndarray:
    if sigma <= 0:
        return img
    noise = np.random.default_rng(42).normal(0, sigma, img.shape).astype(np.float32)
    out = img.astype(np.float32) + noise
    return np.clip(out, 0, 255).astype(np.uint8)


def _gamma_brightness(img: np.ndarray, gamma: float, brightness: int) -> np.ndarray:
    f = img.astype(np.float32) / 255.0
    f = np.power(f, gamma)
    out = f * 255.0 + brightness
    return np.clip(out, 0, 255).astype(np.uint8)


def _jpeg_recompress(img: np.ndarray, quality: int) -> np.ndarray:
    if quality >= 100:
        return img
    ok, enc = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, int(quality)])
    if not ok:
        return img
    return cv2.imdecode(enc, cv2.IMREAD_COLOR)


def apply_print_scan(img: np.ndarray, level: str = "moderate", generations: int = 1) -> np.ndarray:
    """Applies a simulated print+scan degradation. `generations`>1 simulates
    a reprint-of-a-reprint (copy-of-a-copy), used to demonstrate the CDP
    generation-loss effect described in doc §4/§9."""
    params = LEVELS.get(level, LEVELS["moderate"])
    out = img.copy()
    for _ in range(max(1, generations)):
        out = _rotate_and_warp(out, params["rotate"], params["perspective"])
        if params["blur"] > 0:
            k = max(1, int(round(params["blur"] * 2)) | 1)
            out = cv2.GaussianBlur(out, (k, k), params["blur"])
        out = _halftone_like_noise(out, params["noise"])
        out = _gamma_brightness(out, params["gamma"], params["brightness"])
        out = _jpeg_recompress(out, params["jpeg_q"])
    return out
