---
doc_id: CONF-PAY-330
source: confluence
space: PAY
title: Benefit payment rounding and proration rules
allowed_groups: [payments-team]
updated: 2026-10-30
---
Income-protection benefit accrues daily: monthly benefit multiplied by 12 and
divided by 365, then multiplied by payable days. Payable days exclude the
waiting period. Round the final amount half-up to cents; never round the daily
rate first. Incident CLM-1188 (synthetic) was caused by rounding the daily rate,
which underpaid partial months by up to 0.18. Payment changes need payments-team
review and a reconciliation test against the golden cases in the payments suite.
