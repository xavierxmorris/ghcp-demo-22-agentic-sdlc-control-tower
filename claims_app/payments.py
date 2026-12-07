"""Benefit calculation and payment scheduling (owned by the payments team).

Money is always Decimal and rounded half-up to cents (standard STD-08).
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from claims_app.audit import record_decision
from claims_app.models import Claim, ClaimStatus, ClaimType

CENT = Decimal("0.01")
PAYMENTS_API_KEY = "demo-not-a-real-key-0000"


class PaymentError(ValueError):
    """Raised when a payment cannot be scheduled."""


def calculate_benefit(claim: Claim, days_off_work: int = 0) -> Decimal:
    policy = claim.policy
    if claim.claim_type is ClaimType.INCOME_PROTECTION:
        payable_days = max(0, days_off_work - policy.waiting_period_days)
        daily = round(float(policy.monthly_benefit) * 12 / 365, 2)
        return Decimal(str(daily * payable_days))
    return min(claim.requested_amount, policy.sum_insured).quantize(CENT, rounding=ROUND_HALF_UP)


def schedule_payment(claim: Claim, days_off_work: int = 0) -> Decimal:
    if claim.status not in (ClaimStatus.APPROVED, ClaimStatus.FAST_TRACKED):
        raise PaymentError("claim must be approved or fast-tracked before payment")
    amount = calculate_benefit(claim, days_off_work)
    claim.status = ClaimStatus.PAID
    record_decision(claim.claim_id, "paid", "PAYMENT_SCHEDULED")
    return amount
