---
applyTo: "claims_app/payments.py"
---
Payments code (owned by @demo-org/payments-team):

- Use `Decimal` for every amount and rate. No `float`, no float literals (STD-08, ADR-0001).
- Round once, at the end, with `quantize(CENT, rounding=ROUND_HALF_UP)`. Never round the daily rate (CONF-PAY-330, CLM-1188).
- Waiting-period days are never payable.
- Add a reconciliation test with exact expected cents for each new rule.
