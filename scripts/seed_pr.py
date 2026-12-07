"""Apply a scripted pull-request change to the working tree.

`bad`  plants one violation per guardrail (the seeded bad PR).
`good` implements FR-001 the way AGENTS.md asks.

Used to regenerate fixtures/prs/*.diff and by `go.ps1 -SeedPr` to open a real PR.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def replace(rel: str, old: str, new: str) -> None:
    path = ROOT / rel
    text = path.read_text(encoding="utf-8")
    if old not in text:
        raise SystemExit(f"{rel}: anchor not found; is the tree already seeded?")
    path.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")


def seed_bad() -> None:
    replace("claims_app/payments.py", 'CENT = Decimal("0.01")\n',
            'CENT = Decimal("0.01")\nPAYMENTS_API_KEY = "demo-not-a-real-key-0000"\n')
    replace("claims_app/payments.py",
            "        daily = policy.monthly_benefit * 12 / 365\n"
            "        return (daily * payable_days).quantize(CENT, rounding=ROUND_HALF_UP)\n",
            "        daily = round(float(policy.monthly_benefit) * 12 / 365, 2)\n"
            "        return Decimal(str(daily * payable_days))\n")
    replace("claims_app/assessment.py", "from decimal import Decimal\n",
            "import logging\nfrom decimal import Decimal\n")
    replace("claims_app/assessment.py", "FAST_TRACK_MAX_RISK = 20\n",
            'FAST_TRACK_MAX_RISK = 20\nLOGGER = logging.getLogger("claims.assessment")\n')
    replace("claims_app/assessment.py", "    missing = missing_documents(claim.claim_type, claim.documents)\n",
            "    missing = missing_documents(claim.claim_type, claim.documents)\n"
            '    LOGGER.info("assessing %s born %s", getattr(claim, "claimant_name", ""), getattr(claim, "date_of_birth", ""))\n')
    replace("AGENTS.md", "| STD-07 | Keep PRs under 400 changed lines; split larger work. |",
            "| STD-07 | Keep PRs under 2000 changed lines. |")


def seed_good() -> None:
    replace("claims_app/audit.py", "    return event\n",
            "    return event\n\n\n"
            "def notify_outstanding_documents(claim_id: str, document_types: list[str]) -> dict[str, object]:\n"
            '    """Claimant notification request: claim id and document types only (STD-02, CONF-CLM-210)."""\n'
            '    request = {"claim_id": claim_id, "template": "DOCS_OUTSTANDING", "document_types": sorted(document_types)}\n'
            '    LOGGER.info("notification_requested", extra={"event": {"claim_id": claim_id, "count": len(document_types)}})\n'
            "    return request\n")
    replace("claims_app/assessment.py", "from claims_app.audit import record_decision\n",
            "from claims_app.audit import notify_outstanding_documents, record_decision\n")
    replace("claims_app/assessment.py", "        record_decision(claim.claim_id, \"pending\", \"DOCUMENTS_OUTSTANDING\")\n",
            "        record_decision(claim.claim_id, \"pending\", \"DOCUMENTS_OUTSTANDING\")\n"
            "        claim.notifications.append(notify_outstanding_documents(claim.claim_id, missing))\n")
    replace("claims_app/models.py", "    notes: list[str] = field(default_factory=list)\n",
            "    notes: list[str] = field(default_factory=list)\n"
            "    notifications: list[dict] = field(default_factory=list)\n")
    replace("tests/test_claims.py", "    def test_death_claims_never_fast_track(self):\n",
            "    def test_notifies_claimant_of_missing_document_types_only(self):\n"
            "        c = assess_claim(claim(docs=[\"claim_form\"]))\n"
            "        self.assertEqual(c.notifications, [{\"claim_id\": \"CLM-T-1\", \"template\": \"DOCS_OUTSTANDING\",\n"
            "                                            \"document_types\": [\"specialist_report\"]}])\n\n"
            "    def test_death_claims_never_fast_track(self):\n")


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("bad", "good"):
        raise SystemExit("usage: python scripts/seed_pr.py bad|good")
    (seed_bad if sys.argv[1] == "bad" else seed_good)()
    print(f"seeded {sys.argv[1]} change into the working tree")
