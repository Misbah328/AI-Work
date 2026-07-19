"""
Synchronization layer, per doc §2.3: "explicitly re-register the image first,
then decode." A learned spatial-transformer-network is the doc's recommended
production approach; here we use ArUco fiducial markers as the classical
substitute -- same *role* in the pipeline (detect known reference points,
solve a homography, warp the capture back to the canonical layout) without
requiring trained weights.

Four small markers sit at the four corners of the canonical canvas. A photo
of the printed package -- rotated, tilted, cropped-in, whatever -- gets
rectified back to the canonical square before watermark/CDP decode ever runs.
"""
from dataclasses import dataclass

import cv2
import numpy as np

from .watermark import CANVAS_SIZE, MARKER_ZONE

ARUCO_DICT = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
MARKER_PX = 64           # marker size, px
MARKER_BORDER = 28       # white quiet-zone width around the marker -- ArUco detection
                         # needs roughly 2.5 module-widths of quiet zone beyond the
                         # marker's own border module, or candidate contours get rejected
MARKER_MARGIN = 4        # inset from the reserved zone edge to the quiet-zone border

# marker_id -> reserved-zone origin (top-left) in canonical space
_ZONE_ORIGINS = {
    0: (0, 0),                                        # top-left
    1: (CANVAS_SIZE - MARKER_ZONE, 0),                  # top-right
    2: (CANVAS_SIZE - MARKER_ZONE, CANVAS_SIZE - MARKER_ZONE),  # bottom-right
    3: (0, CANVAS_SIZE - MARKER_ZONE),                  # bottom-left
}


def _marker_topleft(marker_id: int) -> tuple:
    zx, zy = _ZONE_ORIGINS[marker_id]
    return (zx + MARKER_MARGIN + MARKER_BORDER, zy + MARKER_MARGIN + MARKER_BORDER)


def _marker_center(marker_id: int) -> tuple:
    x, y = _marker_topleft(marker_id)
    return (x + MARKER_PX / 2.0, y + MARKER_PX / 2.0)


def embed_markers(bgr_canvas: np.ndarray) -> np.ndarray:
    out = bgr_canvas.copy()
    for marker_id in _ZONE_ORIGINS:
        x, y = _marker_topleft(marker_id)
        marker_img = cv2.aruco.generateImageMarker(ARUCO_DICT, marker_id, MARKER_PX)
        marker_bgr = cv2.cvtColor(marker_img, cv2.COLOR_GRAY2BGR)
        b = MARKER_BORDER
        out[y - b:y + MARKER_PX + b, x - b:x + MARKER_PX + b] = 255
        out[y:y + MARKER_PX, x:x + MARKER_PX] = marker_bgr
    return out


@dataclass
class SyncResult:
    success: bool
    markers_found: int
    homography: np.ndarray | None
    confidence: float  # markers_found / 4


def rectify(captured_bgr: np.ndarray) -> tuple:
    """Detects the 4 corner markers in an arbitrarily-sized/rotated/tilted
    capture and warps it back to the canonical CANVAS_SIZE square.
    Returns (rectified_bgr_or_none, SyncResult)."""
    detector = cv2.aruco.ArucoDetector(ARUCO_DICT, cv2.aruco.DetectorParameters())
    gray = cv2.cvtColor(captured_bgr, cv2.COLOR_BGR2GRAY)
    corners, ids, _ = detector.detectMarkers(gray)

    if ids is None or len(ids) < 4:
        found = 0 if ids is None else len(set(int(i) for i in ids.flatten()) & set(_ZONE_ORIGINS))
        return None, SyncResult(False, found, None, found / 4.0)

    detected = {}
    for c, i in zip(corners, ids.flatten()):
        i = int(i)
        if i in _ZONE_ORIGINS:
            center = c[0].mean(axis=0)
            detected[i] = center

    if len(detected) < 4:
        return None, SyncResult(False, len(detected), None, len(detected) / 4.0)

    src_pts = np.array([detected[i] for i in sorted(detected)], dtype=np.float32)
    dst_pts = np.array([_marker_center(i) for i in sorted(detected)], dtype=np.float32)

    homography, _ = cv2.findHomography(src_pts, dst_pts, method=0)
    if homography is None:
        return None, SyncResult(False, len(detected), None, len(detected) / 4.0)

    # LANCZOS4 preserves the mid-frequency DCT structure the watermark lives in far
    # better than the default bilinear interpolation -- bilinear resampling alone
    # (even for a near-identity homography with sub-pixel jitter from marker-center
    # estimation) measurably degrades watermark decode confidence.
    rectified = cv2.warpPerspective(
        captured_bgr, homography, (CANVAS_SIZE, CANVAS_SIZE), flags=cv2.INTER_LANCZOS4
    )
    return rectified, SyncResult(True, len(detected), homography, len(detected) / 4.0)
