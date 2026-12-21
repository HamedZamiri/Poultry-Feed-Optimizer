"""Least-cost feed formulation using linear programming."""
from __future__ import annotations
from dataclasses import dataclass
import math
import numbers
from typing import Any
from scipy.optimize import linprog

class OptimizationError(Exception):
    """Raised when a formulation cannot be optimized."""

class InvalidInputError(ValueError):
    """Raised when formulation input is invalid."""

@dataclass(frozen=True)
class OptimizationResult:
    """Optimal ingredient quantities and formulation metrics."""
    quantities: dict[str, float]
    total_cost: float
    batch_weight_kg: float
    nutrient_values: dict[str, float]
    solver_message: str

def _number(value: Any, label: str) -> float:
    """Return value as a finite float; reject bool, str, None, NaN, Infinity."""
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise InvalidInputError(f"{label} must be numeric.")
    try:
        result = float(value)
    except (OverflowError, ValueError) as exc:
        raise InvalidInputError(f"{label} must be numeric.") from exc
    if not math.isfinite(result):
        raise InvalidInputError(f"{label} must be finite.")
    return result

def optimize_feed(ingredients: list[dict[str, Any]], formulation: dict[str, Any]) -> OptimizationResult:
    """Minimize ingredient cost; require explicit, matching nutrient units and analytical bases."""
    if not isinstance(ingredients, list) or not ingredients:
        raise InvalidInputError("At least one ingredient is required.")
    if not isinstance(formulation, dict):
        raise InvalidInputError("Formulation must be an object.")
    batch = _number(formulation.get("batch_weight_kg"), "batch_weight_kg")
    if batch <= 0:
        raise InvalidInputError("batch_weight_kg must be greater than zero.")
    specs = formulation.get("nutrients")
    if not isinstance(specs, dict) or not specs:
        raise InvalidInputError("At least one nutrient constraint is required.")
    if any(not isinstance(key, str) or not key.strip() for key in specs):
        raise InvalidInputError("Nutrient names must be non-empty strings.")
    for nutrient, spec in specs.items():
        if not isinstance(spec, dict):
            raise InvalidInputError(f"{nutrient} specification must be an object.")
        unit, basis = spec.get("unit"), spec.get("basis")
        if not isinstance(unit, str) or not unit.strip():
            raise InvalidInputError(f"{nutrient}.unit must be a non-empty string.")
        if basis not in {"as_fed", "dry_matter"}:
            raise InvalidInputError(f"{nutrient}.basis must be 'as_fed' or 'dry_matter'.")
    names, costs, bounds = [], [], []
    profiles = {key: [] for key in specs}
    seen = set()
    for index, item in enumerate(ingredients):
        if not isinstance(item, dict):
            raise InvalidInputError(f"Ingredient {index} must be an object.")
        name = item.get("name")
        if not isinstance(name, str) or not name.strip() or name in seen:
            raise InvalidInputError(f"Ingredient {index} has an invalid or duplicate name.")
        seen.add(name)
        cost = _number(item.get("price_per_kg"), f"{name}.price_per_kg")
        lower = _number(item.get("min_kg", 0), f"{name}.min_kg")
        upper_raw = item.get("max_kg")
        upper = None if upper_raw is None else _number(upper_raw, f"{name}.max_kg")
        if cost < 0 or lower < 0 or (upper is not None and upper < lower):
            raise InvalidInputError(f"{name} has invalid price or inclusion bounds.")
        profile = item.get("nutrients")
        units = item.get("nutrient_units")
        basis = item.get("nutrient_basis")
        if not isinstance(profile, dict):
            raise InvalidInputError(f"{name}.nutrients must be an object.")
        if not isinstance(units, dict):
            raise InvalidInputError(f"{name}.nutrient_units must be an object.")
        if basis not in {"as_fed", "dry_matter"}:
            raise InvalidInputError(f"{name}.nutrient_basis must be 'as_fed' or 'dry_matter'.")
        names.append(name); costs.append(cost); bounds.append((lower, upper))
        for nutrient, spec in specs.items():
            if nutrient not in profile:
                raise InvalidInputError(f"{name} is missing nutrient '{nutrient}'.")
            if units.get(nutrient) != spec["unit"]:
                raise InvalidInputError(f"{name}.{nutrient} unit does not match formulation unit '{spec['unit']}'.")
            if basis != spec["basis"]:
                raise InvalidInputError(f"{name}.{nutrient} basis does not match formulation basis '{spec['basis']}'.")
            value = _number(profile[nutrient], f"{name}.nutrients.{nutrient}")
            if value < 0 or (spec["unit"] == "fraction" and value > 1):
                raise InvalidInputError(f"{name}.{nutrient} is outside the valid range for unit '{spec['unit']}'.")
            profiles[nutrient].append(value)
    if sum(low for low, _ in bounds) > batch + 1e-9:
        raise InvalidInputError("Ingredient minimums exceed the batch weight.")
    if all(high is not None for _, high in bounds) and sum(high for _, high in bounds) < batch - 1e-9:
        raise InvalidInputError("Ingredient maximums are below the batch weight.")
    a_ub, b_ub = [], []
    for nutrient, spec in specs.items():
        if spec.get("min") is None and spec.get("max") is None:
            raise InvalidInputError(f"{nutrient} must define min and/or max.")
        minimum = None if spec.get("min") is None else _number(spec["min"], f"{nutrient}.min")
        maximum = None if spec.get("max") is None else _number(spec["max"], f"{nutrient}.max")
        if (minimum is not None and minimum < 0) or (maximum is not None and maximum < 0):
            raise InvalidInputError(f"{nutrient} limits cannot be negative.")
        if minimum is not None and maximum is not None and minimum > maximum:
            raise InvalidInputError(f"{nutrient}.min cannot exceed max.")
        if spec["unit"] == "fraction" and any(v is not None and v > 1 for v in (minimum, maximum)):
            raise InvalidInputError(f"{nutrient} is a fraction; limits must be within [0, 1].")
        if minimum is not None:
            a_ub.append([-v for v in profiles[nutrient]])
            b_ub.append(-batch * minimum)
        if maximum is not None:
            a_ub.append(profiles[nutrient])
            b_ub.append(batch * maximum)
    result = linprog(c=costs, A_ub=a_ub or None, b_ub=b_ub or None,
                     A_eq=[[1.0] * len(names)], b_eq=[batch], bounds=bounds, method="highs")
    if not result.success or result.x is None:
        raise OptimizationError(f"Optimization failed ({result.status}): {result.message}")
    if not all(math.isfinite(float(v)) for v in result.x) or not math.isfinite(float(result.fun)):
        raise OptimizationError("Solver returned a non-finite solution.")
    quantities = {name: float(result.x[i]) for i, name in enumerate(names)}
    nutrients = {key: float(sum(profiles[key][i] * result.x[i] for i in range(len(names))) / batch)
                 for key in specs}
    return OptimizationResult(quantities, float(result.fun), float(sum(result.x)), nutrients, str(result.message))
