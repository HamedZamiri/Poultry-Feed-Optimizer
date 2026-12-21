"""Human-configurable ingredient receipt checklist and review report.

The checklist contains site/company requirements supplied by the operator. This
module invents no legal document list, laboratory panel, or acceptance limits.
It never releases a lot or changes optimizer inputs.
"""
from __future__ import annotations

from datetime import date, datetime
from typing import Any, Mapping

from src.ingredient_lot import IngredientLotError, validate_ingredient_lot_dossier
from src.ingredient_quality import load_quality_indicator_registry


class IngredientIntakeError(ValueError):
    """Raised when an intake checklist or its evidence is malformed."""


def _text(obj: Mapping[str, Any], key: str, label: str) -> str:
    value = obj.get(key)
    if not isinstance(value, str) or not value.strip():
        raise IngredientIntakeError(f"{label}.{key} is required.")
    return value.strip()


def _date(value: Any, label: str) -> date:
    if not isinstance(value, str):
        raise IngredientIntakeError(f"{label} must be an ISO date.")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise IngredientIntakeError(f"{label} must be an ISO date.") from exc


def _aware_timestamp(value: Any, label: str) -> datetime:
    if not isinstance(value, str):
        raise IngredientIntakeError(f"{label} must be a timezone-aware ISO-8601 timestamp.")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise IngredientIntakeError(f"{label} must be a timezone-aware ISO-8601 timestamp.") from exc
    if parsed.tzinfo is None:
        raise IngredientIntakeError(f"{label} must be a timezone-aware ISO-8601 timestamp.")
    return parsed


def build_lot_intake_review(dossier: Any, intake_review: Any) -> dict[str, Any]:
    """Validate configured receipt evidence and return a non-release review report.

    Every document and test requirement must be explicitly configured with a
    reference supplied by the operator. A complete report is only ready for an
    authorized human decision; it is not legal conformity or release approval.
    """
    try:
        validated = validate_ingredient_lot_dossier(dossier)
    except IngredientLotError as exc:
        raise IngredientIntakeError(f"Invalid lot dossier: {exc}") from exc
    if not isinstance(intake_review, Mapping) or intake_review.get("schema_version") != 1:
        raise IngredientIntakeError("intake_review must be an object with schema_version 1.")
    receipt_id = _text(intake_review, "receipt_id", "intake_review")
    received_at = _aware_timestamp(intake_review.get("received_at"), "received_at")
    reviewer = _text(intake_review, "reviewer", "intake_review")
    if received_at.date() != date.fromisoformat(validated["receipt_date"]):
        raise IngredientIntakeError("received_at calendar date must match dossier.receipt_date.")

    required_documents = intake_review.get("required_documents", [])
    documents = intake_review.get("documents", [])
    if not isinstance(required_documents, list) or not isinstance(documents, list):
        raise IngredientIntakeError("required_documents and documents must be lists.")
    required_doc_map: dict[str, str] = {}
    for i, requirement in enumerate(required_documents):
        label = f"required_documents[{i}]"
        if not isinstance(requirement, Mapping):
            raise IngredientIntakeError(f"{label} must be an object.")
        kind = _text(requirement, "document_type", label)
        if kind in required_doc_map:
            raise IngredientIntakeError(f"Duplicate required document_type '{kind}'.")
        required_doc_map[kind] = _text(requirement, "requirement_reference", label)

    provided: dict[str, dict[str, Any]] = {}
    for i, document in enumerate(documents):
        label = f"documents[{i}]"
        if not isinstance(document, Mapping):
            raise IngredientIntakeError(f"{label} must be an object.")
        kind = _text(document, "document_type", label)
        if kind in provided:
            raise IngredientIntakeError(f"Duplicate document_type '{kind}'.")
        status = document.get("status")
        if status not in {"provided_unverified", "verified"}:
            raise IngredientIntakeError(f"{label}.status must be provided_unverified or verified.")
        entry = {
            "document_type": kind,
            "document_reference": _text(document, "document_reference", label),
            "status": status,
            "issuer": _text(document, "issuer", label),
            "issued_at": _date(document.get("issued_at"), f"{label}.issued_at").isoformat(),
        }
        if status == "verified":
            entry["verified_by"] = _text(document, "verified_by", label)
            verified_at = _aware_timestamp(document.get("verified_at"), f"{label}.verified_at")
            if verified_at > received_at:
                raise IngredientIntakeError(f"{label}.verified_at cannot be after received_at.")
            if verified_at.date() < date.fromisoformat(entry["issued_at"]):
                raise IngredientIntakeError(f"{label}.verified_at cannot precede issued_at.")
            entry["verified_at"] = verified_at.isoformat()
        provided[kind] = entry

    document_results = []
    missing_documents = []
    unverified_documents = []
    for kind, requirement_reference in required_doc_map.items():
        evidence = provided.get(kind)
        if evidence is None:
            missing_documents.append(kind)
            document_results.append({
                "document_type": kind, "requirement_reference": requirement_reference,
                "status": "missing",
            })
        else:
            document_results.append({
                **evidence, "requirement_reference": requirement_reference,
            })
            if evidence["status"] != "verified":
                unverified_documents.append(kind)

    required_metrics = intake_review.get("required_quality_metrics", [])
    if not isinstance(required_metrics, list):
        raise IngredientIntakeError("required_quality_metrics must be a list.")
    registry = {item["metric_id"]: item for item in load_quality_indicator_registry()["indicators"]}
    required_metric_map: dict[str, str] = {}
    for i, requirement in enumerate(required_metrics):
        label = f"required_quality_metrics[{i}]"
        if not isinstance(requirement, Mapping):
            raise IngredientIntakeError(f"{label} must be an object.")
        metric_id = _text(requirement, "metric_id", label)
        if metric_id not in registry:
            raise IngredientIntakeError(f"{label}.metric_id is not registered.")
        if metric_id in required_metric_map:
            raise IngredientIntakeError(f"Duplicate required metric_id '{metric_id}'.")
        required_metric_map[metric_id] = _text(requirement, "requirement_reference", label)

    result_by_metric = {item["metric_id"]: item for item in validated["results"]}
    missing_metrics = []
    non_measured_metrics = []
    metric_results = []
    for metric_id, requirement_reference in required_metric_map.items():
        result = result_by_metric.get(metric_id)
        if result is None:
            missing_metrics.append(metric_id)
            metric_results.append({
                "metric_id": metric_id, "requirement_reference": requirement_reference,
                "status": "missing",
            })
        else:
            status = "recorded_measured" if result["result_type"] == "measured" else "recorded_non_measured"
            metric_results.append({
                "metric_id": metric_id, "requirement_reference": requirement_reference,
                "status": status, "value": result["value"], "unit": result["unit"],
                "basis": result["basis"], "result_type": result["result_type"],
                "report_id": result["report_id"],
            })
            if result["result_type"] != "measured":
                non_measured_metrics.append(metric_id)

    inspections = intake_review.get("physical_inspections", [])
    if not isinstance(inspections, list):
        raise IngredientIntakeError("physical_inspections must be a list.")
    inspection_results = []
    seen_checks = set()
    failed_checks = []
    unchecked_checks = []
    for i, inspection in enumerate(inspections):
        label = f"physical_inspections[{i}]"
        if not isinstance(inspection, Mapping):
            raise IngredientIntakeError(f"{label} must be an object.")
        check_id = _text(inspection, "check_id", label)
        if check_id in seen_checks:
            raise IngredientIntakeError(f"Duplicate check_id '{check_id}'.")
        seen_checks.add(check_id)
        requirement_reference = _text(inspection, "requirement_reference", label)
        result = inspection.get("result")
        if result not in {"pass", "fail", "not_checked"}:
            raise IngredientIntakeError(f"{label}.result must be pass, fail, or not_checked.")
        entry = {
            "check_id": check_id,
            "requirement_reference": requirement_reference,
            "result": result,
        }
        if result in {"pass", "fail"}:
            entry["checked_by"] = _text(inspection, "checked_by", label)
            checked_at = _aware_timestamp(inspection.get("checked_at"), f"{label}.checked_at")
            if checked_at > received_at:
                raise IngredientIntakeError(f"{label}.checked_at cannot be after received_at.")
            entry["checked_at"] = checked_at.isoformat()
        for key in ("observed_value", "unit", "notes"):
            if key in inspection:
                entry[key] = inspection[key]
        inspection_results.append(entry)
        if result == "fail":
            failed_checks.append(check_id)
        elif result == "not_checked":
            unchecked_checks.append(check_id)

    flags = []
    if missing_documents:
        flags.append("Required receipt documents are missing.")
    if unverified_documents:
        flags.append("Some receipt documents were supplied but not verified by the reviewer.")
    if missing_metrics:
        flags.append("Some explicitly required laboratory indicators are missing.")
    if non_measured_metrics:
        flags.append("Some required indicators are predicted or calculated rather than measured.")
    if failed_checks:
        flags.append("One or more physical inspection checks are marked fail and require disposition.")
    if unchecked_checks:
        flags.append("One or more physical inspection checks have not been completed.")
    if validated["warnings"]:
        flags.append("The lot dossier contains traceability or laboratory provenance warnings.")

    checklist_configured = bool(required_doc_map or required_metric_map or inspection_results)
    if not checklist_configured:
        flags.append("No receipt checklist requirements or physical inspections were configured.")
    blockers = bool(
        not checklist_configured or missing_documents or unverified_documents or missing_metrics
        or non_measured_metrics or failed_checks or unchecked_checks
    )
    status = "hold_for_human_review" if blockers else "complete_for_authorized_human_decision"
    return {
        "schema_version": 1,
        "jurisdiction": "IR",
        "receipt_id": receipt_id,
        "lot_id": validated["lot_id"],
        "ingredient_id": validated["ingredient_id"],
        "supplier": validated["supplier"],
        "received_at": received_at.isoformat(),
        "reviewer": reviewer,
        "document_review": {
            "required_count": len(required_doc_map),
            "verified_count": sum(1 for item in document_results if item["status"] == "verified"),
            "missing": missing_documents,
            "unverified": unverified_documents,
            "items": document_results,
        },
        "laboratory_review": {
            "required_metric_count": len(required_metric_map),
            "recorded_measured_count": sum(1 for item in metric_results if item["status"] == "recorded_measured"),
            "missing": missing_metrics,
            "not_measured": non_measured_metrics,
            "items": metric_results,
        },
        "physical_inspection": {
            "failed": failed_checks,
            "not_checked": unchecked_checks,
            "items": inspection_results,
        },
        "review_status": status,
        "checklist_configuration_status": "configured" if checklist_configured else "not_configured",
        "safety_status": "not_assessed",
        "regulatory_compliance_status": "not_assessed",
        "release_status": "not_authorized_by_software",
        "flags": flags,
        "notice": "This report checks only the operator-configured receipt checklist. It does not define legal requirements, interpret numeric limits, certify feed safety, determine regulatory conformity, or authorize lot release. A complete report still requires an authorized human decision.",
    }
