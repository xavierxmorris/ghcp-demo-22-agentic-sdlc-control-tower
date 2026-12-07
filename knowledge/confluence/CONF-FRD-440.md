---
doc_id: CONF-FRD-440
source: confluence
space: FRD
title: Fraud rules playbook
allowed_groups: [fraud-team]
updated: 2026-11-21
---
Restricted. Fraud signals and weights are tuned by the fraud team only. Repeat
claims on one policy inside 90 days carry the REPEAT_CLAIM signal with weight 30.
Early claims inside 180 days of cover carry EARLY_CLAIM. Thresholds are never
published in claimant-facing text, logs or pull request descriptions. Agents
must not tune weights; they may add a signal behind a fraud-team review.
