---
doc_id: ADR-0002
source: repo
title: "ADR-0002: PII-free logging and notifications"
allowed_groups: [engineering-all]
updated: 2026-11-21
---
Status: accepted. Logs, traces, notifications and pull request text carry claim
ids, decision codes and counts. They never carry names, dates of birth,
addresses, medical details or bank details (guardrail STD-02). Use
`claims_app.audit.record_decision` for decision events.
