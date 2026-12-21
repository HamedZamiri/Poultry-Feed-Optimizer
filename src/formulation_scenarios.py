"""Deterministic what-if scenarios for ingredient prices and availability caps."""
from __future__ import annotations
import math
import numbers
from copy import deepcopy
from typing import Any, Mapping
from src.optimizer import OptimizationError, InvalidInputError, optimize_feed


class FormulationScenarioError(ValueError):
    """Raised when a what-if scenario is malformed or unsafe to interpret."""


def _finite(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise FormulationScenarioError(f"{label} must be a finite number.")
    result = float(value)
    if not math.isfinite(result):
        raise FormulationScenarioError(f"{label} must be finite.")
    return result


def compare_formulation_scenarios(ingredients, formulation, scenarios):
    """Re-solve the same LP under explicit price and availability assumptions."""
    if not isinstance(ingredients, list) or not ingredients:
        raise FormulationScenarioError("ingredients must be a non-empty list.")
    if not isinstance(formulation, Mapping):
        raise FormulationScenarioError("formulation must be an object.")
    if not isinstance(scenarios, list):
        raise FormulationScenarioError("scenarios must be a list.")
    names = [item.get("name") if isinstance(item, Mapping) else None for item in ingredients]
    if any(not isinstance(name, str) or not name.strip() for name in names) or len(set(names)) != len(names):
        raise FormulationScenarioError("Ingredient names must be non-empty and unique.")
    name_set = set(names)
    baseline_formulation = deepcopy(dict(formulation))
    try:
        baseline = optimize_feed(deepcopy(ingredients), baseline_formulation)
    except (OptimizationError, InvalidInputError) as exc:
        raise FormulationScenarioError(f"Baseline formulation must be feasible: {exc}") from exc

    prepared, seen_ids = [], {"baseline"}
    for index, raw in enumerate(scenarios):
        if not isinstance(raw, Mapping):
            raise FormulationScenarioError(f"scenarios[{index}] must be an object.")
        unexpected = set(raw) - {"scenario_id", "price_multipliers", "price_overrides", "max_inclusion_kg"}
        if unexpected:
            raise FormulationScenarioError(f"scenarios[{index}] has unsupported fields: {sorted(unexpected)}.")
        scenario_id = raw.get("scenario_id")
        if not isinstance(scenario_id, str) or not scenario_id.strip() or scenario_id in seen_ids:
            raise FormulationScenarioError(f"scenarios[{index}] has a missing or duplicate scenario_id.")
        seen_ids.add(scenario_id)
        multipliers, overrides, caps = raw.get("price_multipliers", {}), raw.get("price_overrides", {}), raw.get("max_inclusion_kg", {})
        for field, mapping in (("price_multipliers", multipliers), ("price_overrides", overrides), ("max_inclusion_kg", caps)):
            if not isinstance(mapping, Mapping):
                raise FormulationScenarioError(f"{scenario_id}.{field} must be an object.")
            if any(not isinstance(key, str) or not key.strip() for key in mapping):
                raise FormulationScenarioError(f"{scenario_id}.{field} ingredient names must be non-empty strings.")
            unknown = set(mapping) - name_set
            if unknown:
                raise FormulationScenarioError(f"{scenario_id}.{field} contains unknown ingredients: {sorted(unknown)}.")
        overlap = set(multipliers) & set(overrides)
        if overlap:
            raise FormulationScenarioError(f"{scenario_id} cannot set both a price multiplier and override for {sorted(overlap)}.")
        changed = deepcopy(ingredients)
        for item in changed:
            name = item["name"]
            if name in multipliers:
                multiplier = _finite(multipliers[name], f"{scenario_id}.price_multipliers.{name}")
                if multiplier <= 0:
                    raise FormulationScenarioError("Price multipliers must be greater than zero.")
                item["price_per_kg"] = _finite(_finite(item["price_per_kg"], f"{name}.price_per_kg") * multiplier, f"{scenario_id}.{name}.scenario_price")
            if name in overrides:
                price = _finite(overrides[name], f"{scenario_id}.price_overrides.{name}")
                if price < 0:
                    raise FormulationScenarioError("Price overrides cannot be negative.")
                item["price_per_kg"] = price
            if name in caps:
                cap = _finite(caps[name], f"{scenario_id}.max_inclusion_kg.{name}")
                if cap < 0:
                    raise FormulationScenarioError("Availability caps cannot be negative.")
                configured_max = item.get("max_kg")
                if configured_max is not None and cap > _finite(configured_max, f"{name}.max_kg") + 1e-9:
                    raise FormulationScenarioError(f"{scenario_id} availability cap for {name} cannot exceed its configured maximum.")
                minimum = _finite(item.get("min_kg", 0), f"{name}.min_kg")
                if cap < minimum:
                    raise FormulationScenarioError(f"{scenario_id} availability cap for {name} is below its configured minimum.")
                item["max_kg"] = cap
        prepared.append((scenario_id, deepcopy(dict(raw)), changed))

    def serialize(result, base, scenario_id, assumptions):
        quantities = result.quantities
        cost_change = result.total_cost - base.total_cost
        return {
            "scenario_id": scenario_id, "status": "feasible", "assumptions": deepcopy(dict(assumptions)),
            "ingredient_cost": result.total_cost, "ingredient_cost_per_kg": result.total_cost / result.batch_weight_kg,
            "baseline_cost": base.total_cost, "cost_change": cost_change,
            "cost_change_pct": cost_change / base.total_cost * 100.0 if base.total_cost > 0 else None,
            "quantities_kg": deepcopy(quantities),
            "ingredient_quantity_changes": {
                name: {"baseline_kg": base.quantities[name], "scenario_kg": quantities[name],
                       "change_kg": quantities[name] - base.quantities[name]} for name in names
            },
            "nutrients": deepcopy(result.nutrient_values), "solver_message": result.solver_message,
        }

    results = [serialize(baseline, baseline, "baseline", {})]
    for scenario_id, assumptions, changed in prepared:
        try:
            result = optimize_feed(changed, baseline_formulation)
            results.append(serialize(result, baseline, scenario_id, assumptions))
        except (OptimizationError, InvalidInputError) as exc:
            results.append({
                "scenario_id": scenario_id, "status": "infeasible", "assumptions": deepcopy(dict(assumptions)),
                "reason": str(exc), "ingredient_cost": None, "cost_change": None, "cost_change_pct": None,
                "quantities_kg": None, "ingredient_quantity_changes": None, "nutrients": None,
            })
    feasible = [item for item in results if item["status"] == "feasible"]
    lowest = min(feasible, key=lambda item: item["ingredient_cost"])
    return {
        "status": "compared", "scenario_count": len(results),
        "feasible_scenario_count": len(feasible), "infeasible_scenario_count": len(results) - len(feasible),
        "lowest_cost_scenario_id": lowest["scenario_id"], "scenarios": results,
        "interpretation_notice": "What-if results are deterministic LP re-solves using the same nutrient constraints and selected ingredient analyses. Price changes and availability caps are user-supplied assumptions, not forecasts or verified supplier quotes. A feasible scenario is not a safety, legal, or biological performance certification.",
    }
