"""Claim lodgement and document validation."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from claims_app.audit import record_decision
from claims_app.models import Claim, ClaimType, Policy

REQUIRED_DOCUMENTS: dict[ClaimType, tuple[str, ...]] = {
    ClaimType.DEATH: ("claim_form", "death_certificate", "proof_of_identity"),
    ClaimType.TPD: ("claim_form", "medical_report", "employer_statement"),
    ClaimType.INCOME_PROTECTION: ("claim_form", "medical_report", "income_evidence"),
    ClaimType.TRAUMA: ("claim_form", "specialist_report"),
}


class IntakeError(ValueError):
    """Raised when a claim cannot be lodged."""


def missing_documents(claim_type: ClaimType, documents: list[str]) -> list[str]:
    return [doc for doc in REQUIRED_DOCUMENTS[claim_type] if doc not in documents]


def lodge_claim(
    claim_id: str,
    policy: Policy,
    claim_type: ClaimType,
    event_date: date,
    lodged_date: date,
    requested_amount: Decimal,
    documents: list[str],
) -> Claim:
    if not policy.in_force:
        record_decision(claim_id, "rejected_at_intake", "POLICY_NOT_IN_FORCE")
        raise IntakeError("policy is not in force")
    if event_date < policy.start_date:
        record_decision(claim_id, "rejected_at_intake", "EVENT_BEFORE_COVER")
        raise IntakeError("event occurred before cover started")
    if event_date > lodged_date:
        raise IntakeError("event date cannot be after lodgement date")
    if requested_amount <= 0:
        raise IntakeError("requested amount must be positive")
    claim = Claim(claim_id, policy, claim_type, event_date, lodged_date, requested_amount, list(documents))
    record_decision(claim_id, "lodged", "OK")
    return claim
