"""Profile-aware coverage audit for measured ingredient nutrient evidence.

This is a preflight report, not a formulation or feed-release approval.
"""
from __future__ import annotations

from copy import deepcopy
from typing import Any, Mapping

from src.ingredient_catalog import IngredientCatalogError, validate_catalog
from src.ingredient_matrix import IngredientMatrixError, validate_ingredient_matrix
from src.nutrient_requirements import (
    NutrientRequirementError,
    build_optimizer_constraints,
    convert_daily_intake_to_concentration,
)
from src.reference_requirements import (
    ReferenceRequirementCatalogError,
    get_age_based_reference_requirements,
    get_reference_requirements,
)
from src.species_profiles import (
    ProfileCatalogError,
    get_phase,
    get_profile,
    validate_phase_observation,
)


class NutrientCoverageError(ValueError):
    """Raised when a coverage audit request cannot be interpreted safely."""


MATCH_FIELDS = (
    "unit",
    "basis",
    "analytical_form",
    "digestibility_method",
    "energy_system",
)


def build_nutrient_coverage_report(
    *,
    profile_id: str,
    phase_id: str,
    phase_observation: Mapping[str, Any],
    ingredient_catalog: Mapping[str, Any],
    sample_selection: Mapping[str, str],
    feed_intake: Mapping[str, Any] | None = None,
    requirements: list[Mapping[str, Any]] | None = None,
    allow_provisional_reference_basis: bool = False,
) -> dict[str, Any]:
    """Audit selected samples against the exact nutrient constraints for a profile phase.

    By default, requirements come from the versioned source-backed reference
    catalogue. Caller-supplied requirements are accepted only after the same
    semantic/profile/phase validation used by the formulation pipeline.
    """
    try:
        profile = get_profile(profile_id)
        phase = get_phase(profile_id, phase_id)
        if not isinstance(phase_observation, Mapping):
            raise NutrientCoverageError("phase_observation must be an object.")
        validate_phase_observation(phase, phase_observation)

        if requirements is None:
            if not isinstance(allow_provisional_reference_basis, bool):
                raise NutrientCoverageError("allow_provisional_reference_basis must be a boolean.")
            resolved = get_reference_requirements(
                profile_id,
                phase_id,
                allow_provisional_basis=allow_provisional_reference_basis,
            )
            if profile["species"] == "layer" and phase["phase_type"] == "layer_production":
                age_weeks = phase_observation.get("age_weeks")
                if age_weeks is None:
                    raise NutrientCoverageError(
                        "Layer production coverage also needs age_weeks to resolve age-banded calcium and phosphorus requirements."
                    )
                resolved += get_age_based_reference_requirements(
                    profile_id, phase_id, age_weeks
                )
        else:
            if not isinstance(requirements, list):
                raise NutrientCoverageError("requirements must be a list.")
            resolved = deepcopy(requirements)

        normalized = []
        for raw in resolved:
            if not isinstance(raw, Mapping):
                raise NutrientCoverageError("Each requirement must be an object.")
            item = deepcopy(dict(raw))
            if item.get("measurement_basis") == "daily_intake_per_bird":
                if not isinstance(feed_intake, Mapping):
                    raise NutrientCoverageError(
                        "Daily-intake requirements need explicit feed_intake value, unit, and basis."
                    )
                item = convert_daily_intake_to_concentration(
                    item,
                    feed_intake_value=feed_intake.get("value"),
                    feed_intake_unit=feed_intake.get("unit"),
                    feed_intake_basis=feed_intake.get("basis"),
                )
            normalized.append(item)

        constraints = build_optimizer_constraints(
            normalized, profile_id=profile_id, phase_id=phase_id
        )
        catalog = validate_catalog(ingredient_catalog)
        if not isinstance(sample_selection, Mapping) or not sample_selection:
            raise NutrientCoverageError("sample_selection must be a non-empty ingredient-to-sample mapping.")

        catalog_by_id = {item["ingredient_id"]: item for item in catalog["ingredients"]}
        if set(sample_selection) != set(catalog_by_id):
            missing = sorted(set(catalog_by_id) - set(sample_selection))
            extra = sorted(set(sample_selection) - set(catalog_by_id))
            raise NutrientCoverageError(
                f"sample_selection must select exactly one sample per catalogue ingredient (missing={missing}, extra={extra})."
            )
        selected = []
        for ingredient_id, sample_id in sample_selection.items():
            ingredient = catalog_by_id.get(ingredient_id)
            if ingredient is None:
                raise NutrientCoverageError(f"Unknown selected ingredient '{ingredient_id}'.")
            sample = next(
                (entry for entry in ingredient["samples"] if entry["sample_id"] == sample_id),
                None,
            )
            if sample is None:
                raise NutrientCoverageError(
                    f"Selected sample '{sample_id}' does not exist for ingredient '{ingredient_id}'."
                )
            selected.append((ingredient_id, ingredient, sample))

        results = []
        for ingredient_id, ingredient, sample in selected:
            analyses = sample.get("nutrient_analyses", {})
            nutrient_results = []
            for nutrient_id, constraint in constraints.items():
                record = analyses.get(nutrient_id)
                if not isinstance(record, Mapping):
                    status = "missing"
                    reasons = ["No analysis record exists for this required nutrient."]
                    result_type = None
                else:
                    reasons = []
                    for field in MATCH_FIELDS:
                        if record.get(field) != constraint.get(field):
                            reasons.append(
                                f"{field} mismatch: expected {constraint.get(field)!r}, found {record.get(field)!r}."
                            )
                    result_type = record.get("result_type")
                    sample_report_id = (
                        sample.get("analysis_report", {}).get("report_id")
                        if isinstance(sample.get("analysis_report"), Mapping) else None
                    )
                    linked_report_id = record.get("laboratory_report_id")
                    if result_type == "measured" and linked_report_id != sample_report_id:
                        reasons.append(
                            "Measured nutrient evidence must explicitly reference the exact sample laboratory report "
                            f"(expected laboratory_report_id={sample_report_id!r}, found {linked_report_id!r})."
                        )
                    try:
                        validate_ingredient_matrix(
                            [{
                                "name": ingredient["name"],
                                "price_per_kg": ingredient["price_per_kg"],
                                "min_kg": ingredient["min_kg"],
                                "max_kg": ingredient["max_kg"],
                                "nutrient_analyses": {nutrient_id: record},
                            }],
                            {nutrient_id: constraint},
                        )
                    except IngredientMatrixError as exc:
                        reasons.append(f"Invalid nutrient analysis record: {exc}")
                    if result_type != "measured":
                        reasons.append(
                            f"Evidence is {result_type!r}; only measured laboratory results count for operational nutrient constraints."
                        )
                    if reasons:
                        status = "not_covered"
                    else:
                        status = "covered_by_measured_result"
                nutrient_results.append({
                    "nutrient_id": nutrient_id,
                    "status": status,
                    "result_type": result_type,
                    "value": record.get("value") if isinstance(record, Mapping) else None,
                    "analysis_method": record.get("analysis_method") if isinstance(record, Mapping) else None,
                    "laboratory_report_id": record.get("laboratory_report_id") if isinstance(record, Mapping) else None,
                    "source": deepcopy(record.get("source")) if isinstance(record, Mapping) and isinstance(record.get("source"), Mapping) else None,
                    "unit": record.get("unit") if isinstance(record, Mapping) else None,
                    "basis": record.get("basis") if isinstance(record, Mapping) else None,
                    "reasons": reasons,
                })
            missing = sum(item["status"] != "covered_by_measured_result" for item in nutrient_results)
            results.append({
                "ingredient_id": ingredient_id,
                "ingredient_name": ingredient["name"],
                "sample_id": sample["sample_id"],
                "laboratory_report_id": sample.get("analysis_report", {}).get("report_id") if isinstance(sample.get("analysis_report"), Mapping) else None,
                "laboratory_report_date": sample.get("analysis_report", {}).get("analysis_date") if isinstance(sample.get("analysis_report"), Mapping) else None,
                "supplier": sample.get("supplier"),
                "lot_id": sample.get("lot_id"),
                "required_nutrient_count": len(nutrient_results),
                "measured_coverage_count": len(nutrient_results) - missing,
                "not_covered_count": missing,
                "status": "complete_measured_coverage" if missing == 0 else "incomplete_measured_coverage",
                "nutrients": nutrient_results,
            })

        total_required = sum(item["required_nutrient_count"] for item in results)
        total_covered = sum(item["measured_coverage_count"] for item in results)
        all_covered = total_required > 0 and total_covered == total_required
        return {
            "schema_version": 1,
            "report_type": "profile_aware_measured_nutrient_coverage",
            "status": "complete_measured_coverage" if all_covered else "incomplete_measured_coverage",
            "operational_coverage_gate": "satisfied" if all_covered else "blocked",
            "profile": {
                "profile_id": profile["profile_id"],
                "species": profile["species"],
                "genetic_line": profile["genetic_line"],
                "production_system": profile["production_system"],
            },
            "phase": {
                "phase_id": phase["phase_id"],
                "label": phase["label"],
                "observation": deepcopy(dict(phase_observation)),
            },
            "requirements": [
                {
                    "nutrient_id": nutrient_id,
                    "measurement_basis": "diet_concentration",
                    "minimum": constraint.get("min"),
                    "maximum": constraint.get("max"),
                    "unit": constraint["unit"],
                    "basis": constraint["basis"],
                    "analytical_form": constraint["analytical_form"],
                    "digestibility_method": constraint.get("digestibility_method"),
                    "energy_system": constraint.get("energy_system"),
                    "source": deepcopy(constraint["source"]),
                }
                for nutrient_id, constraint in constraints.items()
            ],
            "summary": {
                "selected_ingredient_count": len(results),
                "required_nutrient_count_per_ingredient": len(constraints),
                "total_required_evidence_slots": total_required,
                "measured_evidence_slots_covered": total_covered,
                "not_covered_evidence_slots": total_required - total_covered,
            },
            "ingredients": results,
            "notice": (
                "This is an evidence-coverage preflight only. It does not assess nutrient adequacy, "
                "analytical accuracy, sample representativeness, ingredient safety, Iranian legal conformity, "
                "manufacturability, or authorization to feed. Literature, predicted and calculated values "
                "are not counted as measured laboratory evidence. No nutrient, unit, basis, digestibility, "
                "or energy-system conversion is inferred."
            ),
        }
    except (ProfileCatalogError, ReferenceRequirementCatalogError, NutrientRequirementError, IngredientCatalogError) as exc:
        raise NutrientCoverageError(str(exc)) from exc
