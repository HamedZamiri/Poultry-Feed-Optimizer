"""Independent validation of optimized feed formulations.

This module deliberately does NOT import anything from ``src.optimizer``.
It re-validates every input and recomputes batch weight, ingredient bounds,
nutrient values, and ingredient cost from the raw data, so a faulty optimizer
result can never be rubber-stamped.
"""
from __future__ import annotations

import math
import numbers
from typing import Any, Mapping


class QualityControlError(Exception):
    """Raised when a formulation fails independent quality checks."""


class InvalidQCInputError(QualityControlError, ValueError):
    """Raised when QC input is malformed (structure, type, NaN/Infinity).

    It subclasses ``ValueError`` so callers that caught the previous
    ``ValueError`` for a bad tolerance keep working.
    """


def _finite(value: Any, label: str) -> float:
    """Return ``value`` as a finite float or raise InvalidQCInputError."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise InvalidQCInputError(f"{label} must be a real number, got {value!r}.")
    try:
        result = float(value)
    except (OverflowError, ValueError) as exc:
        raise InvalidQCInputError(f"{label} is not representable as a number.") from exc
    if not math.isfinite(result):
        raise InvalidQCInputError(f"{label} must be finite (NaN/Infinity rejected).")
    return result


def _check_finite_result(value: float, label: str) -> float:
    if not math.isfinite(value):
        raise QualityControlError(f"Computed {label} is not finite.")
    return value


def _validate_inputs(ingredients: Any, formulation: Any, quantities: Any) -> tuple[float, dict, dict, dict]:
    if not isinstance(ingredients, list) or not ingredients:
        raise InvalidQCInputError("ingredients must be a non-empty list.")
    if not isinstance(formulation, Mapping):
        raise InvalidQCInputError("formulation must be an object.")
    if not isinstance(quantities, Mapping) or not quantities:
        raise InvalidQCInputError("quantities must be a non-empty mapping of name -> kg.")

    batch = _finite(formulation.get("batch_weight_kg"), "batch_weight_kg")
    if batch <= 0:
        raise InvalidQCInputError("batch_weight_kg must be greater than zero.")

    specs = formulation.get("nutrients")
    if not isinstance(specs, Mapping) or not specs:
        raise InvalidQCInputError("formulation.nutrients must be a non-empty object.")
    clean_specs: dict[str, dict[str, float | None]] = {}
    for nutrient, spec in specs.items():
        if not isinstance(nutrient, str) or not nutrient.strip():
            raise InvalidQCInputError("Nutrient names must be non-empty strings.")
        if not isinstance(spec, Mapping) or (spec.get("min") is None and spec.get("max") is None):
            raise InvalidQCInputError(f"Nutrient '{nutrient}' must define min and/or max.")
        low = None if spec.get("min") is None else _finite(spec["min"], f"{nutrient}.min")
        high = None if spec.get("max") is None else _finite(spec["max"], f"{nutrient}.max")
        if (low is not None and low < 0) or (high is not None and high < 0):
            raise InvalidQCInputError(f"Nutrient '{nutrient}' limits cannot be negative.")
        if low is not None and high is not None and low > high:
            raise InvalidQCInputError(f"Nutrient '{nutrient}': min cannot exceed max.")
        if spec.get("unit") == "fraction" and any(v is not None and v > 1 for v in (low, high)):
            raise InvalidQCInputError(f"Nutrient '{nutrient}' is a fraction; limits must be within [0, 1].")
        clean_specs[nutrient] = {"min": low, "max": high}

    clean_ingredients: dict[str, dict[str, Any]] = {}
    for index, item in enumerate(ingredients):
        if not isinstance(item, Mapping):
            raise InvalidQCInputError(f"Ingredient {index} must be an object.")
        name = item.get("name")
        if not isinstance(name, str) or not name.strip():
            raise InvalidQCInputError(f"Ingredient {index} has an invalid name.")
        if name in clean_ingredients:
            raise InvalidQCInputError(f"Duplicate ingredient name '{name}'.")
        price = _finite(item.get("price_per_kg"), f"{name}.price_per_kg")
        lower = _finite(item.get("min_kg", 0), f"{name}.min_kg")
        upper_raw = item.get("max_kg")
        upper = None if upper_raw is None else _finite(upper_raw, f"{name}.max_kg")
        if price < 0 or lower < 0 or (upper is not None and upper < lower):
            raise InvalidQCInputError(f"{name} has an invalid price or inclusion bounds.")
        profile = item.get("nutrients")
        if not isinstance(profile, Mapping):
            raise InvalidQCInputError(f"{name}.nutrients must be an object.")
        values = {}
        for nutrient in clean_specs:
            if nutrient not in profile:
                raise InvalidQCInputError(f"{name} is missing nutrient '{nutrient}'.")
            value = _finite(profile[nutrient], f"{name}.nutrients.{nutrient}")
            if value < 0:
                raise InvalidQCInputError(f"{name}.{nutrient} cannot be negative.")
            values[nutrient] = value
        clean_ingredients[name] = {"price": price, "min": lower, "max": upper, "nutrients": values}

    if set(quantities) != set(clean_ingredients):
        missing = sorted(set(clean_ingredients) - set(quantities))
        extra = sorted(set(quantities) - set(clean_ingredients))
        raise QualityControlError(
            f"Quantity keys do not match ingredient list (missing={missing}, unexpected={extra}).")
    clean_quantities = {name: _finite(quantities[name], f"quantity[{name}]") for name in clean_ingredients}
    return batch, clean_specs, clean_ingredients, clean_quantities


def validate_formulation(ingredients: list[dict[str, Any]], formulation: dict[str, Any],
                         quantities: dict[str, float], *, tolerance: float = 1e-6) -> dict[str, Any]:
    """Recalculate batch weight, ingredient bounds, nutrients, and ingredient cost.

    A successful report includes a snapshot of the exact validated quantities
    under ``validated_quantities_kg``. Manufacturing must receive those same
    quantities; it does not accept a report containing only a passing flag.

    Raises ``InvalidQCInputError`` (a ``QualityControlError`` and ``ValueError``)
    for malformed input and ``QualityControlError`` when a check fails. A report
    with ``passed=True`` is only returned if every check succeeded.
    """
    tol = _finite(tolerance, "tolerance")
    if tol <= 0:
        raise InvalidQCInputError("tolerance must be positive.")
    batch, specs, by_name, amounts = _validate_inputs(ingredients, formulation, quantities)

    for name, amount in amounts.items():
        item = by_name[name]
        if amount < -tol:
            raise QualityControlError(f"{name} quantity is negative.")
        if amount < item["min"] - tol or (item["max"] is not None and amount > item["max"] + tol):
            raise QualityControlError(f"{name} is outside inclusion bounds.")

    total_weight = _check_finite_result(sum(amounts.values()), "batch weight")
    if abs(total_weight - batch) > tol:
        raise QualityControlError(f"Batch weight mismatch: expected {batch}, got {total_weight}.")

    nutrient_values: dict[str, float] = {}
    for nutrient, spec in specs.items():
        value = _check_finite_result(
            sum(amounts[name] * by_name[name]["nutrients"][nutrient] for name in by_name) / batch,
            f"nutrient '{nutrient}'")
        nutrient_values[nutrient] = value
        if spec["min"] is not None and value < spec["min"] - tol:
            raise QualityControlError(f"{nutrient} is below its minimum.")
        if spec["max"] is not None and value > spec["max"] + tol:
            raise QualityControlError(f"{nutrient} exceeds its maximum.")

    cost = _check_finite_result(sum(amounts[name] * by_name[name]["price"] for name in by_name),
                                "ingredient cost")
    return {"passed": True, "batch_weight_kg": total_weight, "nutrient_values": nutrient_values,
            "ingredient_cost": cost, "validated_quantities_kg": dict(amounts),
            "checks": ["batch_weight", "ingredient_bounds", "nutrient_constraints", "ingredient_cost"]}
