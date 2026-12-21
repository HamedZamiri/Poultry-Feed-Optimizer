"""Auditable human disposition records for received ingredient lots.

Authorization is recorded by reference but is not independently authenticated by
this application. A disposition never certifies safety or regulatory compliance.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, Mapping


class IngredientDispositionError(ValueError):
    """Raised when a human lot disposition record is malformed or inconsistent."""


def _required_text(data: Mapping[str, Any], key: str, label: str) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise IngredientDispositionError(f"{label}.{key} is required.")
    return value.strip()


def _aware_timestamp(value: Any, label: str) -> datetime:
    if not isinstance(value, str):
        raise IngredientDispositionError(f"{label} must be a timezone-aware ISO-8601 timestamp.")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise IngredientDispositionError(
            f"{label} must be a timezone-aware ISO-8601 timestamp."
        ) from exc
    if parsed.tzinfo is None:
        raise IngredientDispositionError(f"{label} must be a timezone-aware ISO-8601 timestamp.")
    return parsed


def build_lot_disposition(
    dossier: Any, intake_report: Any, disposition: Any
) -> dict[str, Any]:
    """Validate an explicit human decision against one dossier and intake report."""
    if not isinstance(dossier, Mapping) or dossier.get("schema_version") != 1:
        raise IngredientDispositionError("dossier must be an object with schema_version 1.")
    if not isinstance(intake_report, Mapping) or intake_report.get("schema_version") != 1:
        raise IngredientDispositionError("intake_report must be an object with schema_version 1.")
    if not isinstance(disposition, Mapping) or disposition.get("schema_version") != 1:
        raise IngredientDispositionError("disposition must be an object with schema_version 1.")

    sample = dossier.get("sample")
    supplier = dossier.get("supplier")
    if not isinstance(sample, Mapping) or not isinstance(supplier, Mapping):
        raise IngredientDispositionError("dossier.sample and dossier.supplier must be objects.")

    expected = {
        "ingredient_id": _required_text(dossier, "ingredient_id", "dossier"),
        "lot_id": _required_text(dossier, "lot_id", "dossier"),
        "sample_id": _required_text(sample, "sample_id", "dossier.sample"),
        "receipt_id": _required_text(intake_report, "receipt_id", "intake_report"),
    }
    if intake_report.get("ingredient_id") != expected["ingredient_id"]:
        raise IngredientDispositionError("intake_report ingredient_id does not match dossier.")
    if intake_report.get("lot_id") != expected["lot_id"]:
        raise IngredientDispositionError("intake_report lot_id does not match dossier.")

    for key, value in expected.items():
        if _required_text(disposition, key, "disposition") != value:
            raise IngredientDispositionError(f"disposition.{key} does not match the linked records.")

    decision = disposition.get("decision")
    allowed = {"accepted_for_use", "rejected", "hold"}
    if decision not in allowed:
        raise IngredientDispositionError(
            "disposition.decision must be accepted_for_use, rejected, or hold."
        )
    decided_by = _required_text(disposition, "decided_by", "disposition")
    authority_role = _required_text(disposition, "authority_role", "disposition")
    authorization_reference = _required_text(
        disposition, "authorization_reference", "disposition"
    )
    decided_at = _aware_timestamp(disposition.get("decided_at"), "disposition.decided_at")
    received_at = _aware_timestamp(intake_report.get("received_at"), "intake_report.received_at")
    if decided_at < received_at:
        raise IngredientDispositionError("disposition.decided_at cannot precede intake_report.received_at.")
    evidence_timestamps = []
    for section_name, item_key, timestamp_key in (
        ("document_review", "items", "verified_at"),
        ("physical_inspection", "items", "checked_at"),
    ):
        section = intake_report.get(section_name, {})
        items = section.get(item_key, []) if isinstance(section, Mapping) else []
        if not isinstance(items, list):
            raise IngredientDispositionError(f"intake_report.{section_name}.items must be a list.")
        for item in items:
            if isinstance(item, Mapping) and item.get(timestamp_key) is not None:
                evidence_timestamps.append(
                    _aware_timestamp(item[timestamp_key], f"intake_report.{section_name}.{timestamp_key}")
                )
    latest_evidence_at = max(evidence_timestamps) if evidence_timestamps else received_at
    if decided_at < latest_evidence_at:
        raise IngredientDispositionError(
            "disposition.decided_at cannot precede the latest recorded document verification or physical inspection."
        )
    reason = _required_text(disposition, "reason", "disposition")

    raw_evidence = disposition.get("evidence_references")
    if not isinstance(raw_evidence, list) or not raw_evidence:
        raise IngredientDispositionError("disposition.evidence_references must be a non-empty list.")
    evidence = []
    seen = set()
    for index, item in enumerate(raw_evidence):
        label = f"disposition.evidence_references[{index}]"
        if not isinstance(item, Mapping):
            raise IngredientDispositionError(f"{label} must be an object.")
        reference_type = _required_text(item, "reference_type", label)
        reference = _required_text(item, "reference", label)
        key = (reference_type.casefold(), reference.casefold())
        if key in seen:
            raise IngredientDispositionError(f"{label} duplicates an evidence reference.")
        seen.add(key)
        evidence.append({"reference_type": reference_type, "reference": reference})

    intake_status = intake_report.get("review_status")
    if intake_status not in {"complete_for_authorized_human_decision", "hold_for_human_review"}:
        raise IngredientDispositionError("intake_report.review_status is invalid.")
    if decision == "accepted_for_use" and intake_status != "complete_for_authorized_human_decision":
        raise IngredientDispositionError(
            "accepted_for_use requires a complete intake review; the lot is on hold."
        )

    return {
        "schema_version": 1,
        **expected,
        "decision_id": _required_text(disposition, "decision_id", "disposition"),
        "decision": decision,
        "decided_by": decided_by,
        "authority_role": authority_role,
        "authorization_reference": authorization_reference,
        "authorization_status": "asserted_not_independently_verified",
        "decided_at": decided_at.isoformat(),
        "latest_recorded_intake_evidence_at": latest_evidence_at.isoformat(),
        "reason": reason,
        "evidence_references": evidence,
        "intake_review_status_at_decision": intake_status,
        "safety_status": "not_assessed",
        "regulatory_compliance_status": "not_assessed",
        "software_use_status": (
            "human_accepted_for_use"
            if decision == "accepted_for_use"
            else "blocked_by_human_disposition"
        ),
        "release_status": "not_authorized_by_software",
        "notice": (
            "This is a recorded human disposition, not an independently authenticated authorization, "
            "safety certification, regulatory conformity assessment, or software release authorization."
        ),
    }
