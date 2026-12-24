"""Post-optimization explanation of nutrient margins, ingredient contributions, and cost."""
from __future__ import annotations
import math
import numbers
from typing import Any, Mapping


class FormulationAnalysisError(ValueError):
    """Raised when a formulation cannot be analyzed safely."""


def _finite(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise FormulationAnalysisError(f"{label} must be a finite number.")
    result = float(value)
    if not math.isfinite(result):
        raise FormulationAnalysisError(f"{label} must be a finite number.")
    return result


def analyze_formulation(
    ingredients: list[Mapping[str, Any]],
    nutrient_constraints: Mapping[str, Mapping[str, Any]],
    quantities_kg: Mapping[str, Any],
    *,
    batch_weight_kg: float,
    binding_relative_tolerance: float = 1e-4,
) -> dict[str, Any]:
    """Explain nutrient margins and arithmetic contributions without changing the LP solution."""
    batch = _finite(batch_weight_kg, "batch_weight_kg")
    tolerance = _finite(binding_relative_tolerance, "binding_relative_tolerance")
    if batch <= 0 or tolerance < 0:
        raise FormulationAnalysisError("Batch weight must be positive and tolerance non-negative.")
    if not isinstance(ingredients, list) or not ingredients:
        raise FormulationAnalysisError("ingredients must be a non-empty list.")
    if not isinstance(nutrient_constraints, Mapping) or not nutrient_constraints:
        raise FormulationAnalysisError("nutrient_constraints must be a non-empty object.")
    if not isinstance(quantities_kg, Mapping) or not quantities_kg:
        raise FormulationAnalysisError("quantities_kg must be a non-empty object.")

    names, rows, total_cost = set(), [], 0.0
    for index, ingredient in enumerate(ingredients):
        if not isinstance(ingredient, Mapping):
            raise FormulationAnalysisError(f"ingredients[{index}] must be an object.")
        name = ingredient.get("name")
        if not isinstance(name, str) or not name.strip() or name in names:
            raise FormulationAnalysisError(f"ingredients[{index}] has an invalid or duplicate name.")
        names.add(name)
        if name not in quantities_kg:
            raise FormulationAnalysisError(f"Missing quantity for ingredient '{name}'.")
        amount = _finite(quantities_kg[name], f"quantities_kg.{name}")
        price = _finite(ingredient.get("price_per_kg"), f"{name}.price_per_kg")
        lower = _finite(ingredient.get("min_kg", 0), f"{name}.min_kg")
        upper_raw = ingredient.get("max_kg")
        upper = None if upper_raw is None else _finite(upper_raw, f"{name}.max_kg")
        if amount < 0 or price < 0 or lower < 0 or (upper is not None and upper < lower):
            raise FormulationAnalysisError(f"{name} has invalid amount, price, or inclusion bounds.")
        if amount < lower - 1e-6 or (upper is not None and amount > upper + 1e-6):
            raise FormulationAnalysisError(f"{name} quantity is outside its inclusion bounds.")
        analyses = ingredient.get("nutrient_analyses")
        if not isinstance(analyses, Mapping):
            raise FormulationAnalysisError(f"{name}.nutrient_analyses must be an object.")
        missing = set(nutrient_constraints) - set(analyses)
        if missing:
            raise FormulationAnalysisError(f"{name} is missing analyses: {sorted(missing)}.")
        cost = amount * price
        total_cost += cost
        rows.append({"name": name, "quantity_kg": amount, "inclusion_pct": amount / batch * 100.0,
                     "price_per_kg": price, "ingredient_cost": cost, "nutrient_analyses": analyses})
    extra = set(quantities_kg) - names
    if extra:
        raise FormulationAnalysisError(f"Unexpected ingredient quantities: {sorted(extra)}.")
    total_weight = sum(row["quantity_kg"] for row in rows)
    if abs(total_weight - batch) > 1e-6:
        raise FormulationAnalysisError(f"Ingredient quantities total {total_weight} kg; expected {batch} kg.")
    if not math.isfinite(total_cost):
        raise FormulationAnalysisError("Computed ingredient cost is not finite.")
    for row in rows:
        row["cost_share_pct"] = row["ingredient_cost"] / total_cost * 100.0 if total_cost > 0 else None

    active_rows = [row for row in rows if row["quantity_kg"] > 0]
    inclusion_shares = sorted(
        [
            {"ingredient": row["name"], "share_pct": row["quantity_kg"] / batch * 100.0}
            for row in active_rows
        ],
        key=lambda item: (-item["share_pct"], item["ingredient"]),
    )
    inclusion_hhi = sum(item["share_pct"] ** 2 for item in inclusion_shares)
    ingredient_concentration = {
        "status": "descriptive_only",
        "active_ingredient_count": len(active_rows),
        "largest_ingredient": inclusion_shares[0]["ingredient"] if inclusion_shares else None,
        "largest_inclusion_share_pct": inclusion_shares[0]["share_pct"] if inclusion_shares else 0.0,
        "top_three_inclusion_share_pct": sum(item["share_pct"] for item in inclusion_shares[:3]),
        "herfindahl_index_0_10000": inclusion_hhi,
        "effective_ingredient_count": 10000.0 / inclusion_hhi if inclusion_hhi > 0 else None,
        "inclusion_shares": inclusion_shares,
        "interpretation_notice": "This is a mathematical concentration indicator, not a validated risk threshold or proof of supply, nutritional, or biological resilience.",
    }

    nutrient_report = {}
    for nutrient_id, constraint in nutrient_constraints.items():
        if not isinstance(nutrient_id, str) or not nutrient_id.strip() or not isinstance(constraint, Mapping):
            raise FormulationAnalysisError("Each nutrient constraint must be a named object.")
        unit, basis = constraint.get("unit"), constraint.get("basis")
        if not isinstance(unit, str) or not unit.strip() or basis not in ("as_fed", "dry_matter"):
            raise FormulationAnalysisError(f"{nutrient_id} has invalid unit or analytical basis.")
        low_raw, high_raw = constraint.get("min"), constraint.get("max")
        if low_raw is None and high_raw is None:
            raise FormulationAnalysisError(f"{nutrient_id} must define min and/or max.")
        low = None if low_raw is None else _finite(low_raw, f"{nutrient_id}.min")
        high = None if high_raw is None else _finite(high_raw, f"{nutrient_id}.max")
        if (low is not None and low < 0) or (high is not None and high < 0) or (
            low is not None and high is not None and low > high
        ):
            raise FormulationAnalysisError(f"{nutrient_id} has invalid constraint bounds.")
        contributions, evidence_counts, achieved = [], {"measured": 0, "predicted": 0, "calculated": 0}, 0.0
        for row in rows:
            analysis = row["nutrient_analyses"][nutrient_id]
            if not isinstance(analysis, Mapping):
                raise FormulationAnalysisError(f"{row['name']}.{nutrient_id} analysis must be an object.")
            if analysis.get("unit") != unit or analysis.get("basis") != basis:
                raise FormulationAnalysisError(f"{row['name']}.{nutrient_id} unit/basis does not match the constraint.")
            value = _finite(analysis.get("value"), f"{row['name']}.{nutrient_id}.value")
            if value < 0:
                raise FormulationAnalysisError(f"{row['name']}.{nutrient_id}.value cannot be negative.")
            result_type = analysis.get("result_type")
            if result_type not in evidence_counts:
                raise FormulationAnalysisError(f"{row['name']}.{nutrient_id}.result_type must be measured, predicted, or calculated.")
            evidence_counts[result_type] += 1
            contribution = row["quantity_kg"] * value / batch
            achieved += contribution
            contribution_record = {
                "ingredient": row["name"],
                "quantity_kg": row["quantity_kg"],
                "analysis_value": value,
                "contribution": contribution,
                "contribution_share_pct": None,
                "result_type": result_type,
            }
            if analysis.get("laboratory_report_id") is not None:
                contribution_record["laboratory_report_id"] = analysis["laboratory_report_id"]
            contributions.append(contribution_record)
        for item in contributions:
            item["contribution_share_pct"] = item["contribution"] / achieved * 100.0 if achieved > 0 else None
        ranked_sources = sorted(
            [
                {"ingredient": item["ingredient"], "contribution_share_pct": item["contribution_share_pct"]}
                for item in contributions if item["contribution"] > 0
            ],
            key=lambda item: (-item["contribution_share_pct"], item["ingredient"]),
        )
        source_hhi = sum(item["contribution_share_pct"] ** 2 for item in ranked_sources)
        contribution_concentration = {
            "active_source_count": len(ranked_sources),
            "largest_source": ranked_sources[0]["ingredient"] if ranked_sources else None,
            "largest_source_share_pct": ranked_sources[0]["contribution_share_pct"] if ranked_sources else 0.0,
            "top_three_source_share_pct": sum(item["contribution_share_pct"] for item in ranked_sources[:3]),
            "herfindahl_index_0_10000": source_hhi,
            "effective_source_count": 10000.0 / source_hhi if source_hhi > 0 else None,
            "ranked_sources": ranked_sources,
        }
        min_margin = None if low is None else achieved - low
        max_margin = None if high is None else high - achieved
        binding = []
        if low is not None and min_margin <= tolerance * max(abs(low), 1.0):
            binding.append("minimum")
        if high is not None and max_margin <= tolerance * max(abs(high), 1.0):
            binding.append("maximum")
        within = (low is None or achieved >= low - 1e-6) and (high is None or achieved <= high + 1e-6)
        nutrient_report[nutrient_id] = {
            "achieved": achieved, "unit": unit, "basis": basis, "minimum": low, "maximum": high,
            "minimum_margin": min_margin, "maximum_margin": max_margin, "binding_sides": binding,
            "status": "within_constraints" if within else "outside_constraints",
            "analysis_evidence_counts": evidence_counts, "contributions": contributions,
            "contribution_concentration": contribution_concentration,
        }

    warnings = []
    if any(count for item in nutrient_report.values()
           for result_type, count in item["analysis_evidence_counts"].items() if result_type != "measured"):
        warnings.append("One or more ingredient nutrient inputs are predicted or calculated rather than measured; no confidence score is inferred.")
    if any(item["binding_sides"] for item in nutrient_report.values()):
        warnings.append("One or more nutrient constraints are near a boundary; review input uncertainty and practical formulation margins.")
    return {
        "status": "analyzed", "batch_weight_kg": batch, "ingredient_cost": total_cost,
        "ingredient_cost_per_kg": total_cost / batch, "binding_relative_tolerance": tolerance,
        "ingredients": [{key: value for key, value in row.items() if key != "nutrient_analyses"} for row in rows],
        "ingredient_concentration": ingredient_concentration,
        "nutrients": nutrient_report, "warnings": warnings,
        "interpretation_notice": "Contributions are arithmetic mass-balance contributions using supplied analyses. They do not represent biological response, safety, legal compliance, or robustness to uncertain inputs.",
    }
