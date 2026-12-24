"""Validated, source-attributed nutrient analyses for feed ingredients.

No assumed composition values are stored here. Each analytical result is
attached to an ingredient, semantic nutrient ID, unit, basis, method, and source.
"""
from __future__ import annotations

from typing import Any, Mapping
from copy import deepcopy
import math
import numbers

from src.nutrient_requirements import NUTRIENT_DEFINITIONS, NutrientRequirementError, _validate_source


class IngredientMatrixError(ValueError):
    """Raised when an ingredient nutrient matrix is incomplete or incompatible."""


def _finite(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise IngredientMatrixError(f"{label} must be a finite number.")
    result = float(value)
    if not math.isfinite(result):
        raise IngredientMatrixError(f"{label} must be a finite number.")
    return result


def _metadata_matches(record: Mapping[str, Any], requirement: Mapping[str, Any], label: str) -> None:
    for field in ("unit", "basis", "analytical_form", "digestibility_method", "energy_system"):
        expected = requirement.get(field)
        if record.get(field) != expected:
            raise IngredientMatrixError(
                f"{label}.{field} does not match the selected requirement ({expected!r})."
            )


def _validate_analysis_source(source: Any, label: str) -> dict[str, Any]:
    try:
        return _validate_source(source)
    except NutrientRequirementError as exc:
        raise IngredientMatrixError(f"{label} has invalid source provenance: {exc}") from exc


def validate_ingredient_matrix(
    ingredients: Any,
    requirements: Mapping[str, Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Validate ingredient analyses against an already selected requirement map."""
    if not isinstance(ingredients, list) or not ingredients:
        raise IngredientMatrixError("ingredients must be a non-empty list.")
    if not isinstance(requirements, Mapping) or not requirements:
        raise IngredientMatrixError("requirements must be a non-empty mapping.")

    clean_requirements: dict[str, dict[str, Any]] = {}
    for nutrient_id, requirement in requirements.items():
        if nutrient_id not in NUTRIENT_DEFINITIONS or not isinstance(requirement, Mapping):
            raise IngredientMatrixError(f"Invalid requirement entry '{nutrient_id}'.")
        clean_requirements[nutrient_id] = dict(requirement)

    result: list[dict[str, Any]] = []
    seen_names: set[str] = set()
    for index, item in enumerate(ingredients):
        if not isinstance(item, Mapping):
            raise IngredientMatrixError(f"Ingredient {index} must be an object.")
        name = item.get("name")
        if not isinstance(name, str) or not name.strip() or name in seen_names:
            raise IngredientMatrixError(f"Ingredient {index} has an invalid or duplicate name.")
        seen_names.add(name)
        price = _finite(item.get("price_per_kg"), f"{name}.price_per_kg")
        lower = _finite(item.get("min_kg", 0), f"{name}.min_kg")
        upper_raw = item.get("max_kg")
        upper = None if upper_raw is None else _finite(upper_raw, f"{name}.max_kg")
        if price < 0 or lower < 0 or (upper is not None and upper < lower):
            raise IngredientMatrixError(f"{name} has invalid price or inclusion bounds.")

        analyses = item.get("nutrient_analyses")
        if not isinstance(analyses, Mapping):
            raise IngredientMatrixError(f"{name}.nutrient_analyses must be an object.")
        missing = set(clean_requirements) - set(analyses)
        extra = set(analyses) - set(clean_requirements)
        if missing or extra:
            raise IngredientMatrixError(
                f"{name} nutrient IDs do not match requirements (missing={sorted(missing)}, extra={sorted(extra)})."
            )

        clean_analyses: dict[str, dict[str, Any]] = {}
        for nutrient_id, requirement in clean_requirements.items():
            raw = analyses[nutrient_id]
            if not isinstance(raw, Mapping):
                raise IngredientMatrixError(f"{name}.{nutrient_id} analysis must be an object.")
            label = f"{name}.{nutrient_id}"
            _metadata_matches(raw, requirement, label)
            value = _finite(raw.get("value"), f"{label}.value")
            if value < 0 or (requirement.get("unit") == "fraction" and value > 1):
                raise IngredientMatrixError(f"{label}.value is outside the valid range.")
            method = raw.get("analysis_method")
            if not isinstance(method, str) or not method.strip():
                raise IngredientMatrixError(f"{label}.analysis_method must describe the analytical or calculation method.")
            result_type = raw.get("result_type")
            if result_type not in {"measured", "predicted", "calculated"}:
                raise IngredientMatrixError(
                    f"{label}.result_type must be measured, predicted, or calculated."
                )
            clean_analyses[nutrient_id] = {
                "value": value,
                "analysis_method": method,
                "result_type": result_type,
                "unit": requirement["unit"],
                "basis": requirement["basis"],
                "analytical_form": requirement["analytical_form"],
                "digestibility_method": requirement.get("digestibility_method"),
                "energy_system": requirement.get("energy_system"),
                "source": _validate_analysis_source(raw.get("source"), label),
            }
            laboratory_report_id = raw.get("laboratory_report_id")
            if laboratory_report_id is not None:
                if not isinstance(laboratory_report_id, str) or not laboratory_report_id.strip():
                    raise IngredientMatrixError(
                        f"{label}.laboratory_report_id must be a non-empty string when supplied."
                    )
                clean_analyses[nutrient_id]["laboratory_report_id"] = laboratory_report_id.strip()
        result.append({
            "name": name,
            "price_per_kg": price,
            "min_kg": lower,
            "max_kg": upper,
            "nutrient_analyses": clean_analyses,
        })
    return result


def prepare_optimizer_inputs(
    ingredients: Any,
    requirements: Mapping[str, Mapping[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """Prepare legacy LP inputs only after exact nutrient metadata validation."""
    clean = validate_ingredient_matrix(ingredients, requirements)
    bases = {req.get("basis") for req in requirements.values()}
    if len(bases) != 1:
        raise IngredientMatrixError(
            "The current optimizer accepts one analytical basis per formulation; mixed bases are not supported."
        )
    basis = next(iter(bases))
    if basis not in ("as_fed", "dry_matter"):
        raise IngredientMatrixError("Requirement basis must be as_fed or dry_matter.")

    optimizer_ingredients: list[dict[str, Any]] = []
    for item in clean:
        analyses = item["nutrient_analyses"]
        optimizer_ingredients.append({
            "name": item["name"],
            "price_per_kg": item["price_per_kg"],
            "min_kg": item["min_kg"],
            "max_kg": item["max_kg"],
            "nutrients": {key: value["value"] for key, value in analyses.items()},
            "nutrient_units": {key: value["unit"] for key, value in analyses.items()},
            "nutrient_basis": basis,
        })

    optimizer_constraints = {
        key: {
            "min": req.get("min"),
            "max": req.get("max"),
            "unit": req["unit"],
            "basis": req["basis"],
        }
        for key, req in requirements.items()
    }
    return optimizer_ingredients, optimizer_constraints
