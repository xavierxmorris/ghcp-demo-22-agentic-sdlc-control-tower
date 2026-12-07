---
doc_id: CONF-ENG-101
source: confluence
space: ENG
title: Claims platform engineering standards
allowed_groups: [engineering-all]
updated: 2026-11-02
---
Every change to the claims platform follows the repository AGENTS.md standards.
Money is represented with Decimal and rounded half-up to cents. Logs, traces and
notifications carry opaque identifiers, decision codes and counts only; never a
name, date of birth, address, medical detail or bank account. Payments and fraud
modules are owned by their teams and need an owner review before merge. Every
pull request links an approved requirement (FR id) or issue and includes tests
for changed behaviour. Agents may open pull requests but never merge or deploy.
