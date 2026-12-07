import unittest
from datetime import date
from decimal import Decimal

from claims_app.assessment import assess_claim, fast_track_eligible
from claims_app.fraud import risk_score, risk_signals
from claims_app.intake import IntakeError, lodge_claim, missing_documents
from claims_app.models import ClaimStatus, ClaimType, Policy
from claims_app.payments import PaymentError, calculate_benefit, schedule_payment

POLICY = Policy("POL-0001", "income-protection", Decimal("250000"), date(2024, 1, 1),
                monthly_benefit=Decimal("6000"), waiting_period_days=30)
TRAUMA_DOCS = ["claim_form", "specialist_report"]


def claim(claim_type=ClaimType.TRAUMA, amount="20000", docs=TRAUMA_DOCS, event=date(2026, 3, 1), policy=POLICY):
    return lodge_claim("CLM-T-1", policy, claim_type, event, date(2026, 3, 10), Decimal(amount), list(docs))


class IntakeTests(unittest.TestCase):
    def test_lodges_valid_claim(self):
        self.assertEqual(claim().status, ClaimStatus.LODGED)

    def test_rejects_policy_not_in_force(self):
        lapsed = Policy("POL-0002", "trauma", Decimal("100000"), date(2024, 1, 1), in_force=False)
        with self.assertRaises(IntakeError):
            claim(policy=lapsed)

    def test_rejects_event_before_cover(self):
        with self.assertRaises(IntakeError):
            claim(event=date(2023, 12, 31))

    def test_lists_missing_documents(self):
        self.assertEqual(missing_documents(ClaimType.DEATH, ["claim_form"]), ["death_certificate", "proof_of_identity"])


class AssessmentTests(unittest.TestCase):
    def test_fast_tracks_simple_trauma_claim(self):
        c = claim()
        self.assertTrue(fast_track_eligible(c))
        self.assertEqual(assess_claim(c).status, ClaimStatus.FAST_TRACKED)

    def test_refers_large_claim(self):
        self.assertEqual(assess_claim(claim(amount="80000")).status, ClaimStatus.REFERRED)

    def test_waits_for_documents(self):
        c = assess_claim(claim(docs=["claim_form"]))
        self.assertEqual(c.status, ClaimStatus.IN_ASSESSMENT)
        self.assertIn("specialist_report", c.notes[0])

    def test_notifies_claimant_of_missing_document_types_only(self):
        c = assess_claim(claim(docs=[]))
        self.assertEqual(c.notifications, [{
            "claim_id": "CLM-T-1",
            "template": "DOCS_OUTSTANDING",
            "document_types": ["claim_form", "specialist_report"],
        }])

    def test_death_claims_never_fast_track(self):
        docs = ["claim_form", "death_certificate", "proof_of_identity"]
        self.assertFalse(fast_track_eligible(claim(ClaimType.DEATH, docs=docs)))


class FraudTests(unittest.TestCase):
    def test_early_claim_signal(self):
        early = Policy("POL-0003", "trauma", Decimal("100000"), date(2026, 1, 1))
        c = claim(policy=early)
        self.assertIn("EARLY_CLAIM", risk_signals(c))
        self.assertEqual(risk_score(c), 40)


class PaymentTests(unittest.TestCase):
    def test_income_protection_prorates_after_waiting_period(self):
        c = claim(ClaimType.INCOME_PROTECTION, docs=["claim_form", "medical_report", "income_evidence"])
        self.assertEqual(calculate_benefit(c, days_off_work=45), Decimal("2958.90"))

    def test_waiting_period_is_never_paid(self):
        c = claim(ClaimType.INCOME_PROTECTION, docs=["claim_form", "medical_report", "income_evidence"])
        self.assertEqual(calculate_benefit(c, days_off_work=30), Decimal("0.00"))

    def test_payment_requires_approval(self):
        with self.assertRaises(PaymentError):
            schedule_payment(claim())

    def test_schedules_fast_tracked_payment(self):
        c = assess_claim(claim())
        self.assertEqual(schedule_payment(c), Decimal("20000.00"))
        self.assertEqual(c.status, ClaimStatus.PAID)


if __name__ == "__main__":
    unittest.main()
