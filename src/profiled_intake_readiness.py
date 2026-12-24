"""Profile-aware laboratory evidence gap report for intake worksheets.

This joins a collection worksheet to the exact nutrient panel required by a
selected poultry profile/phase. It never fills, converts, or mutates evidence.
"""
from __future__ import annotations

from copy import deepcopy
import math
import numbers
from typing import Any, Mapping

from src.laboratory_test_plan import (
    LaboratoryTestPlanError,
    build_laboratory_test_plan,
)


class ProfiledIntakeReadinessError(ValueError):
    """Raised when a profile-aware intake audit request is invalid."""


_MATCH_FIELDS = (
    "unit", "basis", "analytical_form", "digestibility_method", "energy_system",
)


def build_profiled_intake_readiness_report(
    *,
    intake_worksheet: Mapping[str, Any],
    profile_request: Mapping[str, Any],
) -> dict[str, Any]:
    """Compare every worksheet sample with every exact profile nutrient test."""
    if not isinstance(intake_worksheet, Mapping):
        raise ProfiledIntakeReadinessError("intake_worksheet must be an object.")
    if intake_worksheet.get("schema_version_target") != 1:
        raise ProfiledIntakeReadinessError("intake_worksheet.schema_version_target must be 1.")
    worksheet_ingredients = intake_worksheet.get("ingredients")
    if not isinstance(worksheet_ingredients, list) or not worksheet_ingredients:
        raise ProfiledIntakeReadinessError("intake_worksheet.ingredients must be a non-empty array.")
    if not isinstance(profile_request, Mapping):
        raise ProfiledIntakeReadinessError("profile_request must be an object.")

    plan_args = deepcopy(dict(profile_request))
    plan_args["ingredients"] = [
        {
            "ingredient_id": item.get("ingredient_id"),
            "name": item.get("name"),
        }
        for item in worksheet_ingredients if isinstance(item, Mapping)
    ]
    try:
        plan = build_laboratory_test_plan(**plan_args)
    except (LaboratoryTestPlanError, TypeError) as exc:
        raise ProfiledIntakeReadinessError(str(exc)) from exc

    by_id: dict[str, Mapping[str, Any]] = {}
    duplicate_ids: list[str] = []
    for item in worksheet_ingredients:
        if not isinstance(item, Mapping):
            continue
        ingredient_id = item.get("ingredient_id")
        if isinstance(ingredient_id, str) and ingredient_id:
            if ingredient_id in by_id:
                duplicate_ids.append(ingredient_id)
            by_id[ingredient_id] = item
    if duplicate_ids:
        raise ProfiledIntakeReadinessError(
            f"Duplicate worksheet ingredient IDs: {sorted(set(duplicate_ids))}."
        )

    ingredient_reports = []
    totals = {"required_slots": 0, "measured_covered": 0, "missing": 0,
              "predicted_or_calculated": 0, "metadata_mismatch": 0,
              "report_link_mismatch": 0, "invalid_result": 0}
    for request in plan["ingredient_requests"]:
        ingredient_id = request["ingredient_id"]
        ingredient = by_id.get(ingredient_id)
        if ingredient is None:
            raise ProfiledIntakeReadinessError(
                f"Profile ingredient '{ingredient_id}' could not be matched to the worksheet."
            )
        samples = ingredient.get("samples")
        if not isinstance(samples, list) or not samples:
            samples = [None]
        sample_reports = []
        for sample_index, sample in enumerate(samples):
            analyses = sample.get("nutrient_analyses") if isinstance(sample, Mapping) else {}
            analyses = analyses if isinstance(analyses, Mapping) else {}
            report_meta = sample.get("analysis_report") if isinstance(sample, Mapping) else {}
            report_meta = report_meta if isinstance(report_meta, Mapping) else {}
            report_id = report_meta.get("report_id")
            nutrient_reports = []
            for required in plan["requirements"]:
                totals["required_slots"] += 1
                nutrient_id = required["nutrient_id"]
                analysis = analyses.get(nutrient_id)
                reasons = []
                if not isinstance(analysis, Mapping):
                    status = "missing"
                    reasons.append("No analysis record exists for this required nutrient.")
                    totals["missing"] += 1
                else:
                    mismatches = [
                        field for field in _MATCH_FIELDS
                        if analysis.get(field) != required.get(field)
                    ]
                    if mismatches:
                        status = "metadata_mismatch"
                        reasons.extend(
                            f"{field}: expected {required.get(field)!r}, found {analysis.get(field)!r}."
                            for field in mismatches
                        )
                        totals["metadata_mismatch"] += 1
                    elif analysis.get("result_type") != "measured":
                        status = "predicted_or_calculated"
                        reasons.append("Only a measured laboratory result can cover an operational evidence slot.")
                        totals["predicted_or_calculated"] += 1
                    elif not isinstance(report_id, str) or not report_id.strip() or analysis.get("laboratory_report_id") != report_id:
                        status = "report_link_mismatch"
                        reasons.append("Measured result laboratory_report_id must exactly match this sample's analysis_report.report_id.")
                        totals["report_link_mismatch"] += 1
                    elif (
                        isinstance(analysis.get("value"), bool)
                        or not isinstance(analysis.get("value"), numbers.Real)
                        or not math.isfinite(float(analysis.get("value")))
                        or float(analysis.get("value")) < 0
                        or not isinstance(analysis.get("analysis_method"), str)
                        or not analysis.get("analysis_method", "").strip()
                        or not isinstance(analysis.get("source"), Mapping)
                        or any(
                            not isinstance(analysis["source"].get(field), str)
                            or not analysis["source"].get(field, "").strip()
                            for field in ("publisher", "document_title", "edition", "page_or_table", "url", "retrieved_date")
                        )
                    ):
                        status = "invalid_result"
                        reasons.append("Measured result needs a finite non-negative numeric value, analysis method, and complete source provenance.")
                        totals["invalid_result"] += 1
                    else:
                        status = "measured_covered"
                        totals["measured_covered"] += 1
                nutrient_reports.append({
                    "nutrient_id": nutrient_id,
                    "status": status,
                    "value": analysis.get("value") if isinstance(analysis, Mapping) else None,
                    "unit": analysis.get("unit") if isinstance(analysis, Mapping) else None,
                    "basis": analysis.get("basis") if isinstance(analysis, Mapping) else None,
                    "laboratory_report_id": analysis.get("laboratory_report_id") if isinstance(analysis, Mapping) else None,
                    "reasons": reasons,
                })
            sample_reports.append({
                "sample_index": sample_index,
                "sample_id": sample.get("sample_id") if isinstance(sample, Mapping) else None,
                "report_id": report_id,
                "required_nutrient_count": len(nutrient_reports),
                "measured_covered_count": sum(x["status"] == "measured_covered" for x in nutrient_reports),
                "nutrients": nutrient_reports,
            })
        ingredient_reports.append({
            "ingredient_id": ingredient_id,
            "name": ingredient.get("name"),
            "sample_count": len(sample_reports),
            "samples": sample_reports,
        })

    extras = sorted(set(by_id) - {item["ingredient_id"] for item in plan["ingredient_requests"]})
    status = "complete_measured_coverage" if totals["required_slots"] and totals["measured_covered"] == totals["required_slots"] else "evidence_gaps"
    return {
        "schema_version": 1,
        "report_type": "profile_aware_intake_evidence_readiness",
        "status": status,
        "profile": plan["profile"],
        "phase": plan["phase"],
        "summary": {
            **totals,
            "ingredient_count": len(ingredient_reports),
            "extra_worksheet_ingredient_ids": extras,
        },
        "ingredients": ingredient_reports,
        "laboratory_test_plan": plan,
        "notice": (
            "This report checks evidence presence and exact semantic metadata only. It does not validate "
            "the scientific accuracy or representativeness of results, laboratory accreditation, analytical "
            "method suitability, ingredient quality acceptance, nutritional adequacy, safety, Iranian legal "
            "conformity, manufacturing approval, or authorization to feed. Finished-feed constraints are "
            "not ingredient acceptance limits. No values, conversions, or missing records are inferred."
        ),
    }
