"""Structured, PII-free audit logging for claim decisions (standard STD-02)."""

from __future__ import annotations

import logging

LOGGER = logging.getLogger("claims.audit")


def record_decision(claim_id: str, decision: str, reason_code: str) -> dict[str, str]:
    event = {"claim_id": claim_id, "decision": decision, "reason_code": reason_code}
    LOGGER.info("claim_decision", extra={"event": event})
    return event


def notify_outstanding_documents(claim_id: str, document_types: list[str]) -> dict[str, object]:
    request = {
        "claim_id": claim_id,
        "template": "DOCS_OUTSTANDING",
        "document_types": sorted(document_types),
    }
    LOGGER.info("notification_requested", extra={"event": {"claim_id": claim_id, "count": len(document_types)}})
    return request
