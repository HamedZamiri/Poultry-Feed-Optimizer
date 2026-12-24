"""Profile-aware laboratory nutrient test request planner.

Creates a test checklist from selected poultry profile requirements. It never
creates laboratory results, ingredient composition values, or acceptance limits.
"""
from __future__ import annotations

from copy import deepcopy
from typing import Any, Mapping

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


class LaboratoryTestPlanError(ValueError):
    """Raised when a laboratory nutrient test plan cannot be built safely."""


def build_laboratory_test_plan(
    *,
    profile_id: str,
    phase_id: str,
    phase_observation: Mapping[str, Any],
    ingredients: list[Mapping[str, Any]],
    feed_intake: Mapping[str, Any] | None = None,
    requirements: list[Mapping[str, Any]] | None = None,
    allow_provisional_reference_basis: bool = False,
) -> dict[str, Any]:
    """Build a lab request checklist for every ingredient and required nutrient."""
    try:
        profile = get_profile(profile_id)
        phase = get_phase(profile_id, phase_id)
        if not isinstance(phase_observation, Mapping):
            raise LaboratoryTestPlanError("phase_observation must be an object.")
        validate_phase_observation(phase, phase_observation)

        if not isinstance(allow_provisional_reference_basis, bool):
            raise LaboratoryTestPlanError("allow_provisional_reference_basis must be a boolean.")
        if requirements is None:
            resolved = get_reference_requirements(
                profile_id,
                phase_id,
                allow_provisional_basis=allow_provisional_reference_basis,
            )
            if profile["species"] == "layer" and phase["phase_type"] == "layer_production":
                age_weeks = phase_observation.get("age_weeks")
                if age_weeks is None:
                    raise LaboratoryTestPlanError(
                        "Layer production test planning also needs age_weeks for age-banded calcium and phosphorus."
                    )
                resolved += get_age_based_reference_requirements(
                    profile_id, phase_id, age_weeks
                )
        else:
            if not isinstance(requirements, list):
                raise LaboratoryTestPlanError("requirements must be a list.")
            resolved = deepcopy(requirements)

        normalized: list[dict[str, Any]] = []
        for raw in resolved:
            if not isinstance(raw, Mapping):
                raise LaboratoryTestPlanError("Each nutrient requirement must be an object.")
            item = deepcopy(dict(raw))
            if item.get("measurement_basis") == "daily_intake_per_bird":
                if not isinstance(feed_intake, Mapping):
                    raise LaboratoryTestPlanError(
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
        if not isinstance(ingredients, list) or not ingredients:
            raise LaboratoryTestPlanError("ingredients must be a non-empty list.")

        clean_ingredients: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        for index, raw in enumerate(ingredients):
            if not isinstance(raw, Mapping):
                raise LaboratoryTestPlanError(f"ingredients[{index}] must be an object.")
            ingredient_id, name = raw.get("ingredient_id"), raw.get("name")
            if not isinstance(ingredient_id, str) or not ingredient_id.strip() or ingredient_id in seen_ids:
                raise LaboratoryTestPlanError(f"ingredients[{index}].ingredient_id must be non-empty and unique.")
            if not isinstance(name, str) or not name.strip():
                raise LaboratoryTestPlanError(f"{ingredient_id}.name is required.")
            record = {"ingredient_id": ingredient_id, "name": name.strip()}
            for field in ("ingredient_class", "supplier", "lot_id", "sample_id"):
                value = raw.get(field)
                if value is not None:
                    if not isinstance(value, str) or not value.strip():
                        raise LaboratoryTestPlanError(f"{ingredient_id}.{field} must be a non-empty string when supplied.")
                    record[field] = value.strip()
            clean_ingredients.append(record)
            seen_ids.add(ingredient_id)

        nutrient_tests = []
        for nutrient_id, constraint in constraints.items():
            raw_requirement = next(item for item in normalized if item["nutrient_id"] == nutrient_id)
            nutrient_tests.append({
                "nutrient_id": nutrient_id,
                "unit": constraint["unit"],
                "basis": constraint["basis"],
                "analytical_form": constraint["analytical_form"],
                "digestibility_method": constraint.get("digestibility_method"),
                "energy_system": constraint.get("energy_system"),
                "finished_feed_constraint": {
                    "measurement_basis": raw_requirement["measurement_basis"],
                    "minimum": constraint["min"],
                    "maximum": constraint["max"],
                    "unit": constraint["unit"],
                    "basis": constraint["basis"],
                },
                "require_laboratory_result_type": "measured",
                "require_laboratory_report_id_link": True,
                "source": deepcopy(constraint["source"]),
            })

        requests = []
        for ingredient in clean_ingredients:
            requests.append({
                **ingredient,
                "requested_nutrient_tests": deepcopy(nutrient_tests),
                "laboratory_report_fields_to_capture": [
                    "report_id",
                    "analysis_date",
                    "report_reference",
                    "laboratory",
                    "report_uri",
                    "document_integrity_sha256_and_byte_size_when_available",
                ],
            })

        return {
            "schema_version": 1,
            "report_type": "profile_aware_laboratory_nutrient_test_plan",
            "status": "ready_to_request",
            "profile": {
                "profile_id": profile_id,
                "species": profile["species"],
                "genetic_line": profile.get("genetic_line"),
            },
            "phase": {
                "phase_id": phase_id,
                "phase_type": phase["phase_type"],
                "selection_basis": phase["selection_basis"],
                "observation": deepcopy(dict(phase_observation)),
            },
            "summary": {
                "ingredient_count": len(requests),
                "required_nutrient_count_per_ingredient": len(nutrient_tests),
                "total_ingredient_nutrient_tests": len(requests) * len(nutrient_tests),
                "nutrient_ids": [item["nutrient_id"] for item in nutrient_tests],
            },
            "requirements": nutrient_tests,
            "ingredient_requests": requests,
            "notice": (
                "This is a laboratory test request checklist, not a laboratory method validation, "
                "ingredient acceptance specification, nutritional adequacy assessment, safety assessment, "
                "Iranian legal conformity decision, manufacturing approval, or authorization to feed. "
                "Finished-feed constraints shown for context are not ingredient acceptance limits. "
                "No ingredient values, laboratory results, sample IDs, or acceptance thresholds are inferred. "
                "Do not convert nutrient units, analytical bases, digestibility forms, or energy systems implicitly."
            ),
        }
    except (ProfileCatalogError, ReferenceRequirementCatalogError, NutrientRequirementError) as exc:
        raise LaboratoryTestPlanError(str(exc)) from exc
