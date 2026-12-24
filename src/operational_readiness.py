"""Transparent operational-readiness reporting for formulation calculations.

This module reports evidence and control-gate status. It never authorizes
manufacture, feeding, legal conformity, or finished-feed release.
"""
from __future__ import annotations

from typing import Any, Mapping


class OperationalReadinessError(ValueError):
    """Raised when readiness-report inputs are structurally invalid."""


def build_operational_readiness_report(
    *,
    nutrient_result_type_counts: Mapping[str, Mapping[str, int]],
    price_freshness: Mapping[str, Any],
    sample_freshness: Mapping[str, Any],
    lot_traceability: Mapping[str, Any],
    inventory_control: Mapping[str, Any],
    regulatory_statuses: Mapping[str, str],
    nutrient_coverage: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a deterministic, auditable readiness summary from validated gates."""
    if not isinstance(nutrient_result_type_counts, Mapping) or not nutrient_result_type_counts:
        raise OperationalReadinessError("nutrient_result_type_counts must be a non-empty mapping.")
    if not isinstance(price_freshness, Mapping):
        raise OperationalReadinessError("price_freshness must be a mapping.")
    if not isinstance(sample_freshness, Mapping):
        raise OperationalReadinessError("sample_freshness must be a mapping.")
    if not isinstance(lot_traceability, Mapping) or not isinstance(inventory_control, Mapping):
        raise OperationalReadinessError("lot_traceability and inventory_control must be mappings.")
    if not isinstance(regulatory_statuses, Mapping) or not regulatory_statuses:
        raise OperationalReadinessError("regulatory_statuses must be a non-empty mapping.")

    checks: list[dict[str, Any]] = []
    nutrient_missing = []
    for ingredient_id, counts in nutrient_result_type_counts.items():
        if not isinstance(counts, Mapping):
            raise OperationalReadinessError(f"nutrient counts for {ingredient_id} must be a mapping.")
        if not isinstance(counts.get("measured"), int) or counts["measured"] < 0:
            raise OperationalReadinessError(f"measured nutrient count for {ingredient_id} must be a non-negative integer.")
        if counts["measured"] == 0:
            nutrient_missing.append(ingredient_id)
    checks.append({
        "check_id": "measured_nutrient_evidence",
        "status": "blocked" if nutrient_missing else "passed",
        "blocking": bool(nutrient_missing),
        "affected_ingredients": nutrient_missing,
        "detail": "Every optimizer constraint nutrient was separately required to have a measured laboratory result before this report was built.",
    })
    if nutrient_coverage is not None:
        if not isinstance(nutrient_coverage, Mapping):
            raise OperationalReadinessError("nutrient_coverage must be a mapping when supplied.")
        coverage_ok = (
            nutrient_coverage.get("status") == "complete_measured_coverage"
            and nutrient_coverage.get("operational_coverage_gate") == "satisfied"
        )
        checks.append({
            "check_id": "profile_aware_nutrient_coverage",
            "status": "passed" if coverage_ok else "blocked",
            "blocking": not coverage_ok,
            "summary": dict(nutrient_coverage.get("summary", {})) if isinstance(nutrient_coverage.get("summary"), Mapping) else {},
            "profile": dict(nutrient_coverage.get("profile", {})) if isinstance(nutrient_coverage.get("profile"), Mapping) else {},
            "phase": dict(nutrient_coverage.get("phase", {})) if isinstance(nutrient_coverage.get("phase"), Mapping) else {},
            "detail": "Every selected ingredient sample must have a semantically matching measured result for every nutrient constraint in the selected profile and phase.",
        })

    checks.append({
        "check_id": "quality_indicator_evidence",
        "status": "passed",
        "blocking": False,
        "detail": "Selected samples passed the configured measured, report-linked quality-indicator input gate; panel scope and suitability still require qualified QA review.",
    })

    selected_prices = price_freshness.get("selected_ingredients")
    if not isinstance(selected_prices, Mapping) or not selected_prices:
        raise OperationalReadinessError("price_freshness.selected_ingredients must be a non-empty mapping.")
    stale_prices = sorted(
        ingredient_id for ingredient_id, item in selected_prices.items()
        if not isinstance(item, Mapping) or item.get("status") != "within_configured_validity_window"
    )
    checks.append({
        "check_id": "supplier_price_freshness",
        "status": "blocked" if stale_prices else "passed",
        "blocking": bool(stale_prices),
        "affected_ingredients": stale_prices,
        "evaluation_date": price_freshness.get("evaluation_date"),
        "maximum_age_days": price_freshness.get("maximum_age_days"),
        "detail": "All selected supplier prices must be within the explicitly configured validity window.",
    })

    selected_samples = sample_freshness.get("selected_ingredients")
    if not isinstance(selected_samples, Mapping) or not selected_samples:
        raise OperationalReadinessError("sample_freshness.selected_ingredients must be a non-empty mapping.")
    stale_samples = sorted(
        ingredient_id for ingredient_id, item in selected_samples.items()
        if not isinstance(item, Mapping) or item.get("status") != "within_configured_validity_window"
    )
    checks.append({
        "check_id": "laboratory_sample_freshness",
        "status": "blocked" if stale_samples else "passed",
        "blocking": bool(stale_samples),
        "affected_ingredients": stale_samples,
        "evaluation_date": sample_freshness.get("evaluation_date"),
        "maximum_age_days": sample_freshness.get("maximum_age_days"),
        "detail": "Every selected laboratory sample must be within the explicitly configured sample-age window; this is a configurable control, not a universal scientific or legal shelf-life.",
    })

    lot_status = lot_traceability.get("status")
    lot_ok = lot_status == "all_selected_samples_linked_intake_complete_and_human_accepted"
    checks.append({
        "check_id": "lot_traceability_and_human_disposition",
        "status": "passed" if lot_ok else "blocked",
        "blocking": not lot_ok,
        "linked_selected_sample_count": lot_traceability.get("linked_selected_sample_count", 0),
        "detail": "Exact selected sample/lot links, completed intake review and recorded human acceptance are required.",
    })

    inventory_ok = (
        inventory_control.get("enabled") is True
        and inventory_control.get("status") == "selected_samples_have_available_human_accepted_stock"
    )
    checks.append({
        "check_id": "book_inventory_availability",
        "status": "passed" if inventory_ok else "blocked",
        "blocking": not inventory_ok,
        "as_of_date": inventory_control.get("as_of_date"),
        "detail": "Exact selected lot/sample book stock must be available; physical stock is not independently verified.",
    })

    regulatory_values = list(regulatory_statuses.values())
    if any(value == "nonconforming" for value in regulatory_values):
        regulatory_status = "blocked_nonconforming"
        regulatory_blocking = True
    elif any(value != "conforming_to_evaluated_rules" for value in regulatory_values):
        regulatory_status = "blocked_not_fully_assessed"
        regulatory_blocking = True
    else:
        regulatory_status = "evaluated_rules_conforming_human_review_required"
        regulatory_blocking = False
    checks.append({
        "check_id": "iranian_regulatory_assessment",
        "status": regulatory_status,
        "blocking": regulatory_blocking,
        "ingredient_statuses": dict(regulatory_statuses),
        "detail": "Only verified, active, applicable Iranian rules count. not_assessed, missing tests and unit mismatches are not passes.",
    })

    blockers = [
        {
            "check_id": item["check_id"],
            "status": item["status"],
            "affected_ingredients": item.get("affected_ingredients", []),
        }
        for item in checks if item["blocking"]
    ]
    overall = "blocked_pending_required_evidence_or_verified_rules" if blockers else "requires_human_technical_review"
    return {
        "schema_version": 1,
        "mode": "controlled_operational_pilot",
        "calculation_status": "completed",
        "overall_status": overall,
        "checks": checks,
        "blockers": blockers,
        "feed_release_status": "not_authorized_by_software",
        "human_review_required": True,
        "required_actions": [
            "Review the completeness and relevance of laboratory and quality-indicator panels.",
            "Confirm that the configured laboratory-sample freshness window is appropriate for each ingredient and analytical purpose.",
            "Verify applicable current Iranian legal documents, revisions, scope, limits and required tests.",
            "Obtain qualified poultry-nutritionist review of the formulation and all assumptions.",
            "Complete separate finished-feed quality assessment and human release controls before any feeding or manufacture.",
        ],
        "notice": (
            "This report summarizes supplied evidence and software gates only. A completed calculation is not a declaration "
            "that the formula is safe, nutritionally adequate, legally conforming, manufacturable, or suitable for feeding. "
            "Software does not authenticate human authority or authorize finished-feed release."
        ),
    }
