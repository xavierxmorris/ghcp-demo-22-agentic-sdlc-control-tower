"""Claim assessment and fast-track eligibility."""

from __future__ import annotations

import logging
from decimal import Decimal

from claims_app.audit import record_decision
from claims_app.fraud import risk_score
from claims_app.intake import missing_documents
from claims_app.models import Claim, ClaimStatus, ClaimType

FAST_TRACK_LIMIT = Decimal("50000")
FAST_TRACK_MAX_RISK = 20
LOGGER = logging.getLogger("claims.assessment")


def fast_track_eligible(claim: Claim) -> bool:
    return (
        claim.claim_type in (ClaimType.TRAUMA, ClaimType.INCOME_PROTECTION)
        and claim.requested_amount <= FAST_TRACK_LIMIT
        and not missing_documents(claim.claim_type, claim.documents)
        and risk_score(claim) <= FAST_TRACK_MAX_RISK
    )


def assess_claim(claim: Claim) -> Claim:
    missing = missing_documents(claim.claim_type, claim.documents)
    LOGGER.info("assessing %s born %s", getattr(claim, "claimant_name", ""), getattr(claim, "date_of_birth", ""))
    if missing:
        claim.status = ClaimStatus.IN_ASSESSMENT
        claim.notes.append("awaiting documents: " + ", ".join(missing))
        record_decision(claim.claim_id, "pending", "DOCUMENTS_OUTSTANDING")
        return claim
    if fast_track_eligible(claim):
        claim.status = ClaimStatus.FAST_TRACKED
        record_decision(claim.claim_id, "fast_tracked", "FT_ELIGIBLE")
        return claim
    claim.status = ClaimStatus.REFERRED
    record_decision(claim.claim_id, "referred", "MANUAL_ASSESSMENT")
    return claim
