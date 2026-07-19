"""
Fusion and decision engine -- doc §7. Combines every verification signal
into one calibrated score with an auditable explanation, rather than an
opaque deep fusion network -- "regulators and brand customers will ask 'why
was this flagged,' and you need a defensible answer."

Weights below are reasoned starting points, not fitted coefficients -- a
real deployment calibrates them via Platt scaling/isotonic regression on
held-out labeled scan data, which does not exist yet for a brand-new
product. That gap is called out explicitly rather than hidden behind a
precise-looking number.
"""
from dataclasses import dataclass, field

VERDICTS = ("Genuine", "Suspicious", "Counterfeit", "Damaged/Unreadable", "Manual Review")

_WEIGHTS = {
    "decode_confidence": 0.25,
    "ecc_bonus": 0.15,
    "sync_confidence": 0.15,
    "cdp_similarity": 0.20,
    "visual_ok": 0.15,
    "replay_ok": 0.10,
}
_ECC_BONUS = {"clean": 1.0, "corrected": 0.55, "failed": 0.0}


@dataclass
class FusionInput:
    decode_success: bool
    ecc_status: str            # clean | corrected | failed
    decode_confidence: float   # 0..1
    sync_confidence: float     # 0..1 (fraction of sync markers found)
    cdp_similarity: float      # 0..1, generation-loss-adjusted
    visual_anomaly: float      # 0..1, 0 = matches reference
    mac_valid: bool
    record_found: bool
    record_revoked: bool
    replay_risk: float         # 0..1


@dataclass
class FusionResult:
    verdict: str
    confidence: float           # 0..1, probability-like score behind the verdict
    signals: dict = field(default_factory=dict)
    explanation: list = field(default_factory=list)


def fuse(inp: FusionInput) -> FusionResult:
    explanation = []
    signals = {
        "decode_success": inp.decode_success,
        "ecc_status": inp.ecc_status,
        "decode_confidence": round(inp.decode_confidence, 3),
        "sync_confidence": round(inp.sync_confidence, 3),
        "cdp_similarity": round(inp.cdp_similarity, 3),
        "visual_anomaly": round(inp.visual_anomaly, 3),
        "mac_valid": inp.mac_valid,
        "record_found": inp.record_found,
        "record_revoked": inp.record_revoked,
        "replay_risk": round(inp.replay_risk, 3),
    }

    # --- Hard overrides: these must never be masked by an otherwise-good score ---
    # decode_success is checked first: record_found/mac_valid are only meaningful once
    # a UID has actually been recovered from the image, so a decode failure must not
    # be misreported as "never enrolled" (we simply don't know the UID at all yet).
    if not inp.decode_success:
        if inp.sync_confidence < 0.5:
            explanation.append("Synchronization markers mostly undetected and watermark payload unrecoverable")
            explanation.append("Image quality too low, or authentication region is damaged/obscured")
            return FusionResult("Damaged/Unreadable", 0.4, signals, explanation)
        explanation.append("Watermark payload could not be recovered even after error correction")
        explanation.append("Could be a counterfeit, a badly degraded genuine unit, or an unsupported capture angle")
        return FusionResult("Manual Review", 0.3, signals, explanation)

    if not inp.record_found:
        explanation.append("UID not found in registry -- this code was never enrolled")
        return FusionResult("Counterfeit", 0.02, signals, explanation)

    if inp.record_revoked:
        explanation.append("Batch has been revoked or recalled server-side")
        return FusionResult("Counterfeit", 0.05, signals, explanation)

    if not inp.mac_valid:
        explanation.append("Integrity MAC mismatch -- payload does not match the line-key derivation")
        return FusionResult("Counterfeit", 0.05, signals, explanation)

    # --- Weighted score over graded signals ---
    ecc_bonus = _ECC_BONUS.get(inp.ecc_status, 0.0)
    score = (
        _WEIGHTS["decode_confidence"] * inp.decode_confidence
        + _WEIGHTS["ecc_bonus"] * ecc_bonus
        + _WEIGHTS["sync_confidence"] * inp.sync_confidence
        + _WEIGHTS["cdp_similarity"] * inp.cdp_similarity
        + _WEIGHTS["visual_ok"] * (1.0 - inp.visual_anomaly)
        + _WEIGHTS["replay_ok"] * (1.0 - inp.replay_risk)
    )
    score = max(0.0, min(1.0, score))

    if inp.decode_confidence < 0.6:
        explanation.append("Watermark decode confidence is low")
    if ecc_bonus < 1.0:
        explanation.append(
            "Error correction had to fix bit errors before payload recovery"
            if ecc_bonus > 0 else "Error correction failed"
        )
    if inp.sync_confidence < 1.0:
        explanation.append(f"Only {inp.sync_confidence * 4:.0f}/4 synchronization markers detected")
    if inp.cdp_similarity < 0.6:
        explanation.append("Physical copy-detection pattern shows entropy loss consistent with a reprint/copy")
    if inp.visual_anomaly > 0.3:
        explanation.append("Visual appearance differs noticeably from the registered reference image")
    if inp.replay_risk > 0.3:
        explanation.append("Scan pattern anomaly detected (rapid re-scan and/or implausible location change)")

    if inp.replay_risk > 0.7:
        explanation.insert(0, "High replay risk overrides an otherwise good score -- routed for manual review")
        return FusionResult("Manual Review", score, signals, explanation)

    if score >= 0.80:
        verdict = "Genuine"
        if not explanation:
            explanation.append("All signals consistent with a genuine, first-scan unit")
    elif score >= 0.55:
        verdict = "Suspicious"
    else:
        verdict = "Counterfeit"

    return FusionResult(verdict, score, signals, explanation)
