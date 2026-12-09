"""Domain records for the synthetic life-insurance claims service.

All data in this repository is fictional. Identifiers are opaque and never
derived from a real person.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import Enum


class ClaimType(str, Enum):
    DEATH = "death"
    TPD = "total_permanent_disability"
    INCOME_PROTECTION = "income_protection"
    TRAUMA = "trauma"


class ClaimStatus(str, Enum):
    LODGED = "lodged"
    IN_ASSESSMENT = "in_assessment"
    FAST_TRACKED = "fast_tracked"
    REFERRED = "referred"
    APPROVED = "approved"
    DECLINED = "declined"
    PAID = "paid"


@dataclass(frozen=True)
class Policy:
    policy_id: str
    product: str
    sum_insured: Decimal
    start_date: date
    in_force: bool = True
    monthly_benefit: Decimal = Decimal("0")
    waiting_period_days: int = 0


@dataclass
class Claim:
    claim_id: str
    policy: Policy
    claim_type: ClaimType
    event_date: date
    lodged_date: date
    requested_amount: Decimal
    documents: list[str] = field(default_factory=list)
    status: ClaimStatus = ClaimStatus.LODGED
    notes: list[str] = field(default_factory=list)
    notifications: list[dict[str, object]] = field(default_factory=list)
