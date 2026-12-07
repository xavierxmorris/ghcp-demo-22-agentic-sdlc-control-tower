# Feature spec: Fast-track claims v2

- spec-id: SPEC-FT2
- status: approved for planning
- product owner: claims-product (synthetic)
- related knowledge: CONF-CLM-210, CONF-PAY-330, CONF-FRD-440, ADR-0001, ADR-0002

## Why

Simple trauma and income-protection claims wait days for manual assessment even
when every document is present and no fraud signal fires. Claimants also do not
hear that documents are outstanding. Fast-track v2 shortens time-to-decision for
low-risk claims without weakening fraud controls or payment accuracy.

## Out of scope

- Death claims never fast-track.
- No change to payment channels or bank integrations.
- No production deployment from an agent run; releases stay human-approved.

## Requirements

### FR-001: Tell the claimant which documents are outstanding
- component: claims_app/assessment.py::assess_claim
- depends: none
- risk: low
- acceptance:
  - Given a claim missing documents, when it is assessed, then a notification request lists each missing document type.
  - The notification contains the claim id and document types only, never personal details (STD-02).

### FR-002: Extend fast-track to TPD claims up to 30,000
- component: claims_app/assessment.py::fast_track_eligible
- depends: FR-004
- risk: medium
- acceptance:
  - Given a TPD claim of 30,000 or less with all documents and risk score at or below the threshold, then it is fast-tracked.
  - A TPD claim above 30,000 is referred for manual assessment.

### FR-003: Prorate income-protection benefit for partial months
- component: claims_app/payments.py::calculate_benefit
- depends: none
- risk: high
- acceptance:
  - Benefit is calculated per day from the monthly benefit and rounded half-up to cents (ADR-0001, CONF-PAY-330).
  - Days inside the waiting period are never paid.

### FR-004: Flag repeat claims on the same policy within 90 days
- component: claims_app/fraud.py::risk_signals
- depends: none
- risk: high
- acceptance:
  - A second claim on the same policy within 90 days adds the REPEAT_CLAIM signal.
  - REPEAT_CLAIM alone prevents fast-tracking.

### FR-005: Expose decision reason codes for the status page
- component: claims_app/audit.py::record_decision
- depends: FR-001
- risk: low
- acceptance:
  - The status view returns the latest decision and reason code for a claim id.
  - No personal information is returned or logged.
