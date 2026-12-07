---
doc_id: ADR-0001
source: repo
title: "ADR-0001: Money is Decimal, rounded half-up at the end"
allowed_groups: [engineering-all]
updated: 2026-09-14
---
Status: accepted. All monetary values use `decimal.Decimal`. Floats are banned in
`claims_app/payments.py` (guardrail STD-08). Intermediate values keep full
precision; only the final amount is quantized to cents with ROUND_HALF_UP.
