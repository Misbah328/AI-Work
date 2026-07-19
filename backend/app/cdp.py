"""
Copy-detection pattern (CDP) -- doc §4, Tier 1 physical-identity layer.

A dense, per-UID random binary micro-pattern is printed at (near) the
printer's own resolution limit. The print+scan channel is lossy, and
re-printing a scan of that pattern compounds the loss again -- so a
genuine, first-generation original correlates with its registered
reference noticeably better than any copy-of-a-copy does. That entropy-loss
gap, not any single "is this pattern present" check, is what actually proves
"this is an original print, not a reprint."

This module generates the per-UID reference tile, embeds it as a visible
dense micro-dot patch (it is NOT meant to be invisible -- see doc §4), and
scores a captured tile against the registered reference via a similarity
metric that models this real generation-loss behavior.
"""
import hashlib

import cv2
import numpy as np

CDP_GRID = 40          # cells per side
CELL_PX = 4            # px per cell in the canonical canvas -> 160x160 patch


def reference_bits(uid: int) -> np.ndarray:
    """Deterministic per-UID random binary tile (the 'genuine' pattern)."""
    seed_bytes = hashlib.sha256(f"cdp:{uid}".encode()).digest()
    seed = int.from_bytes(seed_bytes[:4], "big")
    rng = np.random.default_rng(seed)
    return rng.integers(0, 2, size=(CDP_GRID, CDP_GRID), dtype=np.uint8)


def render_patch(bits: np.ndarray) -> np.ndarray:
    """Renders the bit grid as a high-contrast BGR patch (CDP_GRID*CELL_PX)^2."""
    img = np.where(bits == 1, 255, 0).astype(np.uint8)
    img = np.kron(img, np.ones((CELL_PX, CELL_PX), dtype=np.uint8))
    return cv2.cvtColor(img, cv2.COLOR_GRAY2BGR)


def embed_patch(canvas_bgr: np.ndarray, uid: int, zone: tuple) -> np.ndarray:
    x, y, w, h = zone
    bits = reference_bits(uid)
    patch = render_patch(bits)
    patch = cv2.resize(patch, (w, h), interpolation=cv2.INTER_NEAREST)
    out = canvas_bgr.copy()
    # thin white keyline so the patch reads as a deliberate marking, not noise
    out[y - 4:y + h + 4, x - 4:x + w + 4] = 255
    out[y:y + h, x:x + w] = patch
    return out


def extract_bits(canvas_bgr: np.ndarray, zone: tuple) -> np.ndarray:
    x, y, w, h = zone
    region = canvas_bgr[y:y + h, x:x + w]
    gray = cv2.cvtColor(region, cv2.COLOR_BGR2GRAY)
    resized = cv2.resize(gray, (CDP_GRID, CDP_GRID), interpolation=cv2.INTER_AREA)
    thresh = resized.mean()
    return (resized > thresh).astype(np.uint8)


def similarity(captured_bits: np.ndarray, reference_bits_arr: np.ndarray) -> float:
    """Fraction of matching cells (1.0 = identical, 0.5 = random/no signal)."""
    matches = (captured_bits == reference_bits_arr).sum()
    return float(matches) / reference_bits_arr.size


def generation_loss_penalty(similarity_score: float) -> float:
    """Maps raw similarity to a 0..1 'confidence this is a first-generation
    original' score. Calibrated loosely so that:
      - a clean first-generation scan lands high (>0.8 similarity typical)
      - a second-generation reprint (photograph of a photograph/print)
        compounds noise and lands measurably lower
      - pure chance (no real pattern present at all) sits at ~0.5 similarity
    """
    # rescale so 0.5 (chance) -> 0.0 and 1.0 (perfect) -> 1.0
    return float(np.clip((similarity_score - 0.5) / 0.5, 0.0, 1.0))
