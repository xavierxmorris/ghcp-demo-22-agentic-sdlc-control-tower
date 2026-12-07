"""Rules-based fraud and complexity signals (owned by the fraud team)."""

from __future__ import annotations

from claims_app.models import Claim

EARLY_CLAIM_DAYS = 180


def risk_signals(claim: Claim) -> list[str]:
    signals: list[str] = []
    if (claim.event_date - claim.policy.start_date).days < EARLY_CLAIM_DAYS:
        signals.append("EARLY_CLAIM")
    if claim.requested_amount > claim.policy.sum_insured:
        signals.append("EXCEEDS_SUM_INSURED")
    if (claim.lodged_date - claim.event_date).days > 3 * 365:
        signals.append("LATE_LODGEMENT")
    return signals


def risk_score(claim: Claim) -> int:
    weights = {"EARLY_CLAIM": 40, "EXCEEDS_SUM_INSURED": 50, "LATE_LODGEMENT": 20}
    return min(100, sum(weights[signal] for signal in risk_signals(claim)))
