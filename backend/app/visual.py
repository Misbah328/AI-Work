"""
Visual anomaly heuristic -- a deliberately simple stand-in for doc §5's
contrastive/triplet-trained "genuine-cluster" embedding network. A real
deployment needs a trained CV model with open-set distance thresholding;
that requires a labeled dataset this environment doesn't have. This module
instead computes a perceptual-hash distance between the captured image and
the enrolled reference, which captures the same *role* in the pipeline (a
cheap pre-filter that flags gross visual mismatches) without claiming to
catch a well-resourced counterfeiter using near-identical stock -- exactly
the scope limit the doc calls out.
"""
import cv2
import numpy as np


def average_hash(bgr_img: np.ndarray, hash_size: int = 16) -> np.ndarray:
    gray = cv2.cvtColor(bgr_img, cv2.COLOR_BGR2GRAY)
    small = cv2.resize(gray, (hash_size, hash_size), interpolation=cv2.INTER_AREA)
    mean = small.mean()
    return (small > mean).astype(np.uint8)


def hash_distance(a: np.ndarray, b: np.ndarray) -> int:
    return int(np.count_nonzero(a != b))


def anomaly_score(captured_bgr: np.ndarray, reference_bgr: np.ndarray) -> float:
    """0.0 = visually indistinguishable from the registered reference,
    1.0 = maximally different. Based on normalized Hamming distance of
    16x16 average-hashes (256 bits)."""
    ha = average_hash(captured_bgr)
    hb = average_hash(reference_bgr)
    dist = hash_distance(ha, hb)
    return float(np.clip(dist / ha.size, 0.0, 1.0))
