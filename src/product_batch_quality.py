"""Finished-feed batch sampling, laboratory evidence and human disposition.

No legal limits or product acceptance thresholds are inferred. Test requirements
and specification references are supplied by the responsible operator.
"""
from __future__ import annotations

from datetime import date, datetime
import math
import numbers
from typing import Any, Mapping


class ProductBatchQualityError(ValueError):
    """Raised when finished-product batch quality evidence is inconsistent."""


def _text(data: Mapping[str, Any], key: str, label: str) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ProductBatchQualityError(f"{label}.{key} is required.")
    return value.strip()


def _date(value: Any, label: str) -> date:
    if not isinstance(value, str):
        raise ProductBatchQualityError(f"{label} must be an ISO date.")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ProductBatchQualityError(f"{label} must be an ISO date.") from exc


def _aware(value: Any, label: str) -> datetime:
    if not isinstance(value, str):
        raise ProductBatchQualityError(f"{label} must be a timezone-aware ISO-8601 timestamp.")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ProductBatchQualityError(f"{label} must be a timezone-aware ISO-8601 timestamp.") from exc
    if parsed.tzinfo is None:
        raise ProductBatchQualityError(f"{label} must be a timezone-aware ISO-8601 timestamp.")
    return parsed


def _positive_number(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise ProductBatchQualityError(f"{label} must be a finite positive number.")
    result = float(value)
    if not math.isfinite(result) or result <= 0:
        raise ProductBatchQualityError(f"{label} must be a finite positive number.")
    return result


def build_product_batch_quality_report(
    sample_record: Any,
    production_execution_report: Any,
    production_order_plan: Any,
) -> dict[str, Any]:
    """Validate finished-feed sampling and test evidence against one completed batch.

    required_test_ids are operator-configured against an external product
    specification. This module checks evidence completeness only, not limits.
    """
    if not isinstance(sample_record, Mapping) or sample_record.get("schema_version") != 1:
        raise ProductBatchQualityError("sample_record must be an object with schema_version 1.")
    if not isinstance(production_execution_report, Mapping) or production_execution_report.get("schema_version") != 1:
        raise ProductBatchQualityError("production_execution_report must have schema_version 1.")
    if not isinstance(production_order_plan, Mapping) or production_order_plan.get("schema_version") != 1:
        raise ProductBatchQualityError("production_order_plan must have schema_version 1.")
    if production_execution_report.get("execution_status") != "completed":
        raise ProductBatchQualityError("Finished-product sampling requires a completed production execution.")
    if production_execution_report.get("status") != "reconciled_pending_human_review":
        raise ProductBatchQualityError("A reconciled production execution report is required.")
    if production_execution_report.get("inventory_mutated") is not False:
        raise ProductBatchQualityError("Production execution report must explicitly state inventory_mutated=false.")
    batch_id = _text(sample_record, "batch_id", "sample_record")
    execution_id = _text(sample_record, "execution_id", "sample_record")
    order_id = _text(sample_record, "order_id", "sample_record")
    if batch_id != production_execution_report.get("batch_id"):
        raise ProductBatchQualityError("sample_record.batch_id does not match production execution.")
    if execution_id != production_execution_report.get("execution_id"):
        raise ProductBatchQualityError("sample_record.execution_id does not match production execution.")
    if order_id != production_execution_report.get("order_id") or order_id != production_order_plan.get("order_id"):
        raise ProductBatchQualityError("sample_record.order_id does not match the production execution and order plan.")
    if production_execution_report.get("order_id") != production_order_plan.get("order_id"):
        raise ProductBatchQualityError("Production execution and order plan order_id values do not match.")

    sampled_at = _date(sample_record.get("sampled_at"), "sample_record.sampled_at")
    execution_ended = _aware(production_execution_report.get("ended_at"), "production_execution_report.ended_at")
    if sampled_at < execution_ended.date():
        raise ProductBatchQualityError("sample_record.sampled_at cannot precede production execution end date.")
    sample_id = _text(sample_record, "sample_id", "sample_record")
    sampler = _text(sample_record, "sampler", "sample_record")
    sampling_method = _text(sample_record, "sampling_method", "sample_record")
    sampling_plan_reference = _text(sample_record, "sampling_plan_reference", "sample_record")
    specification_reference = _text(sample_record, "specification_reference", "sample_record")
    lab_report = sample_record.get("laboratory_report")
    if not isinstance(lab_report, Mapping):
        raise ProductBatchQualityError("sample_record.laboratory_report must be an object.")
    report_id = _text(lab_report, "report_id", "laboratory_report")
    lab_name = _text(lab_report, "lab_name", "laboratory_report")
    report_date = _date(lab_report.get("report_date"), "laboratory_report.report_date")
    if report_date < sampled_at:
        raise ProductBatchQualityError("laboratory_report.report_date cannot precede sample_record.sampled_at.")

    required = sample_record.get("required_test_ids")
    if not isinstance(required, list) or not required:
        raise ProductBatchQualityError("sample_record.required_test_ids must be a non-empty operator-configured list.")
    required_clean = []
    for index, item in enumerate(required):
        if not isinstance(item, str) or not item.strip():
            raise ProductBatchQualityError(f"required_test_ids[{index}] must be a non-empty string.")
        normalized = item.strip()
        if normalized in required_clean:
            raise ProductBatchQualityError(f"Duplicate required test ID '{normalized}'.")
        required_clean.append(normalized)

    results = sample_record.get("results")
    if not isinstance(results, list):
        raise ProductBatchQualityError("sample_record.results must be a list.")
    seen: set[str] = set()
    clean_results = []
    for index, result in enumerate(results):
        label = f"results[{index}]"
        if not isinstance(result, Mapping):
            raise ProductBatchQualityError(f"{label} must be an object.")
        metric_id = _text(result, "test_id", label)
        if metric_id in seen:
            raise ProductBatchQualityError(f"Duplicate test_id '{metric_id}'.")
        seen.add(metric_id)
        if metric_id not in required_clean:
            raise ProductBatchQualityError(f"{label}.test_id '{metric_id}' is not in required_test_ids.")
        value = result.get("value")
        if isinstance(value, bool) or not (
            (isinstance(value, numbers.Real) and math.isfinite(float(value)))
            or (isinstance(value, str) and value.strip())
        ):
            raise ProductBatchQualityError(f"{label}.value must be a finite number or non-empty qualitative result.")
        unit = _text(result, "unit", label)
        method = _text(result, "analysis_method", label)
        result_type = result.get("result_type")
        if result_type != "measured":
            raise ProductBatchQualityError(f"{label}.result_type must be measured for finished-product release evidence.")
        tested_at = _date(result.get("tested_at"), f"{label}.tested_at")
        if tested_at < sampled_at or tested_at > report_date:
            raise ProductBatchQualityError(f"{label}.tested_at must be on or after sampling and no later than report_date.")
        if _text(result, "report_id", label) != report_id:
            raise ProductBatchQualityError(f"{label}.report_id must match laboratory_report.report_id.")
        clean_results.append({
            "test_id": metric_id,
            "value": float(value) if isinstance(value, numbers.Real) and not isinstance(value, bool) else value.strip(),
            "unit": unit,
            "analysis_method": method,
            "result_type": "measured",
            "tested_at": tested_at.isoformat(),
            "report_id": report_id,
        })
    missing = sorted(set(required_clean) - seen)
    issues = []
    if missing:
        issues.append("Missing required measured tests: " + ", ".join(missing))
    if not clean_results:
        issues.append("No measured finished-product laboratory results are recorded.")
    proposed_events = production_execution_report.get("proposed_inventory_events")
    if not isinstance(proposed_events, list):
        raise ProductBatchQualityError("production_execution_report.proposed_inventory_events must be a list.")
    consumed_lot_totals: dict[tuple[str, str, str], float] = {}
    seen_issue_ids: set[str] = set()
    for event in proposed_events:
        if not isinstance(event, Mapping) or event.get("event_type") != "issue":
            continue
        key = (event.get("ingredient_id"), event.get("lot_id"), event.get("reservation_id"))
        if not all(isinstance(part, str) and part for part in key):
            raise ProductBatchQualityError("Production execution contains an issue event with incomplete lot traceability.")
        event_id = _text(event, "event_id", "production issue event")
        if event_id in seen_issue_ids:
            raise ProductBatchQualityError(f"Duplicate production issue event_id '{event_id}'.")
        seen_issue_ids.add(event_id)
        reference = _text(event, "reference", "production issue event")
        if f"production_execution:{execution_id};batch:{batch_id};" not in reference:
            raise ProductBatchQualityError("Production issue event reference does not identify this exact execution and batch.")
        quantity = _positive_number(event.get("quantity_kg"), "production issue event.quantity_kg")
        consumed_lot_totals[key] = consumed_lot_totals.get(key, 0.0) + quantity
    consumed_lots = [
        {"ingredient_id": key[0], "lot_id": key[1], "reservation_id": key[2], "issued_quantity_kg": round(quantity, 9)}
        for key, quantity in sorted(consumed_lot_totals.items())
    ]
    if not consumed_lots:
        raise ProductBatchQualityError("Production execution contains no traceable ingredient issue events.")
    report_status = "evidence_complete_for_human_decision" if not issues else "incomplete_hold_for_human_review"
    return {
        "schema_version": 1,
        "batch_id": batch_id,
        "order_id": order_id,
        "execution_id": execution_id,
        "sample_id": sample_id,
        "sampled_at": sampled_at.isoformat(),
        "sampler": sampler,
        "sampling_method": sampling_method,
        "sampling_plan_reference": sampling_plan_reference,
        "specification_reference": specification_reference,
        "laboratory_report": {"report_id": report_id, "lab_name": lab_name, "report_date": report_date.isoformat()},
        "required_test_ids": required_clean,
        "measured_results": clean_results,
        "missing_required_test_ids": missing,
        "consumed_ingredient_lots": consumed_lots,
        "quality_evidence_status": report_status,
        "human_decision_required": True,
        "safety_status": "not_assessed",
        "regulatory_compliance_status": "not_assessed",
        "product_release_status": "not_authorized_by_software",
        "issues": issues,
        "notice": "This report checks sample identity, traceability and configured laboratory-evidence completeness only. It does not interpret acceptance limits, certify feed safety, assess Iranian regulatory conformity, verify laboratory accreditation, or authorize product release. Production inventory issue events remain proposals until committed separately.",
    }


def build_product_batch_disposition(
    quality_report: Any,
    disposition: Any,
) -> dict[str, Any]:
    """Validate a recorded human decision for one finished-product batch sample."""
    if not isinstance(quality_report, Mapping) or quality_report.get("schema_version") != 1:
        raise ProductBatchQualityError("quality_report must have schema_version 1.")
    if not isinstance(disposition, Mapping) or disposition.get("schema_version") != 1:
        raise ProductBatchQualityError("disposition must have schema_version 1.")
    for key in ("batch_id", "order_id", "execution_id", "sample_id"):
        if _text(disposition, key, "disposition") != quality_report.get(key):
            raise ProductBatchQualityError(f"disposition.{key} does not match quality report.")
    decision = disposition.get("decision")
    if decision not in {"released_for_intended_use", "rejected", "hold"}:
        raise ProductBatchQualityError("decision must be released_for_intended_use, rejected, or hold.")
    if decision == "released_for_intended_use" and quality_report.get("quality_evidence_status") != "evidence_complete_for_human_decision":
        raise ProductBatchQualityError("Product cannot be recorded as released while required quality evidence is incomplete.")
    decided_at = _aware(disposition.get("decided_at"), "disposition.decided_at")
    sampled_at = _date(quality_report.get("sampled_at"), "quality_report.sampled_at")
    report_date = _date(quality_report.get("laboratory_report", {}).get("report_date"), "quality_report.laboratory_report.report_date")
    if decided_at.date() < sampled_at:
        raise ProductBatchQualityError("disposition.decided_at cannot precede quality sample date.")
    if decided_at.date() < report_date:
        raise ProductBatchQualityError("disposition.decided_at cannot precede the laboratory report date.")
    evidence_refs = disposition.get("evidence_references")
    if not isinstance(evidence_refs, list) or not evidence_refs:
        raise ProductBatchQualityError("disposition.evidence_references must be a non-empty list.")
    clean_refs = []
    seen_refs = set()
    for index, item in enumerate(evidence_refs):
        label = f"evidence_references[{index}]"
        if not isinstance(item, Mapping):
            raise ProductBatchQualityError(f"{label} must be an object.")
        reference_type = _text(item, "reference_type", label)
        reference = _text(item, "reference", label)
        key = (reference_type.casefold(), reference.casefold())
        if key in seen_refs:
            raise ProductBatchQualityError(f"{label} duplicates an evidence reference.")
        seen_refs.add(key)
        clean_refs.append({"reference_type": reference_type, "reference": reference})
    return {
        "schema_version": 1,
        "decision_id": _text(disposition, "decision_id", "disposition"),
        "batch_id": quality_report["batch_id"],
        "order_id": quality_report["order_id"],
        "execution_id": quality_report["execution_id"],
        "sample_id": quality_report["sample_id"],
        "decision": decision,
        "decided_by": _text(disposition, "decided_by", "disposition"),
        "authority_role": _text(disposition, "authority_role", "disposition"),
        "authorization_reference": _text(disposition, "authorization_reference", "disposition"),
        "decided_at": decided_at.isoformat(),
        "reason": _text(disposition, "reason", "disposition"),
        "evidence_references": clean_refs,
        "authorization_status": "asserted_not_independently_verified",
        "quality_evidence_status_at_decision": quality_report["quality_evidence_status"],
        "safety_status": "not_assessed",
        "regulatory_compliance_status": "not_assessed",
        "product_release_status": (
            "human_recorded_release_for_intended_use"
            if decision == "released_for_intended_use"
            else "blocked_by_human_disposition"
        ),
        "notice": "This records a human decision only. Identity, authority, evidence authenticity, feed safety and regulatory conformity are not independently verified; software does not authorize physical dispatch or sale.",
    }
