"""Run the isolated, reference-based research/demo optimization example.

This entry point is deliberately separate from the operational profile-aware
formulation pipeline and never creates laboratory or supplier-lot evidence.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any, Mapping

from src.optimizer import InvalidInputError, OptimizationError, optimize_feed
from src.quality_control import QualityControlError, validate_formulation


class ResearchDemoError(ValueError):
    """Raised when the research/demo bundle is incomplete or inconsistent."""


def evaluate_research_demo(
    ingredients: Any, formulation: Any, provenance: Any
) -> dict[str, Any]:
    """Validate demo provenance, optimize the toy problem, and independently QC it."""
    if not isinstance(provenance, Mapping) or provenance.get("schema_version") != 1:
        raise ResearchDemoError("provenance must be an object with schema_version 1.")
    if provenance.get("mode") != "research_demo_only":
        raise ResearchDemoError("Only mode='research_demo_only' is accepted.")
    if not isinstance(provenance.get("notice"), str) or not provenance["notice"].strip():
        raise ResearchDemoError("A clear research-demo notice is required.")

    price = provenance.get("price_assumptions")
    if not isinstance(price, Mapping) or price.get("currency_code") != "XTS":
        raise ResearchDemoError("Demo prices must use the XTS test-credit code.")
    if price.get("values_are_fictional") is not True:
        raise ResearchDemoError("Demo prices must be explicitly marked fictional.")

    mapping = provenance.get("nutrient_mapping")
    if not isinstance(mapping, Mapping) or mapping.get("optimizer_key") != "protein":
        raise ResearchDemoError("Only the explicitly mapped crude-protein demo constraint is supported.")
    if mapping.get("reference_nutrient") != "crude_protein":
        raise ResearchDemoError("The demo nutrient must map to crude_protein.")
    if mapping.get("target_status") != "illustrative_algorithm_test_constraint_not_animal_requirement":
        raise ResearchDemoError("The demo target must be labelled as an algorithm-test constraint.")

    if not isinstance(ingredients, list) or not ingredients:
        raise ResearchDemoError("Demo ingredients must be a non-empty list.")
    if not isinstance(formulation, Mapping):
        raise ResearchDemoError("Demo formulation must be an object.")
    specs = formulation.get("nutrients")
    if not isinstance(specs, Mapping) or set(specs) != {"protein"}:
        raise ResearchDemoError("Research demo accepts exactly one nutrient: protein.")
    spec = specs["protein"]
    if not isinstance(spec, Mapping):
        raise ResearchDemoError("protein constraint must be an object.")
    if (
        spec.get("unit") != mapping.get("unit")
        or spec.get("basis") != mapping.get("basis")
        or spec.get("min") != mapping.get("target_min")
        or spec.get("max") is not None
    ):
        raise ResearchDemoError("Formulation protein constraint does not match provenance metadata.")

    records = provenance.get("ingredients")
    if not isinstance(records, list) or len(records) != len(ingredients):
        raise ResearchDemoError("Each optimizer ingredient must have exactly one provenance record.")
    records_by_name = {}
    for record in records:
        if not isinstance(record, Mapping):
            raise ResearchDemoError("Each provenance ingredient record must be an object.")
        name = record.get("name")
        if not isinstance(name, str) or not name.strip() or name in records_by_name:
            raise ResearchDemoError("Provenance ingredient names must be non-empty and unique.")
        records_by_name[name] = record

    seen = set()
    for item in ingredients:
        if not isinstance(item, Mapping):
            raise ResearchDemoError("Each demo ingredient must be an object.")
        name = item.get("name")
        if not isinstance(name, str) or name in seen or name not in records_by_name:
            raise ResearchDemoError("Ingredient names must exactly match unique provenance records.")
        seen.add(name)
        record = records_by_name[name]
        derived = record.get("derived_optimizer_value")
        bounds = record.get("inclusion_bounds_kg")
        if not isinstance(derived, Mapping) or not isinstance(bounds, Mapping):
            raise ResearchDemoError(f"{name} is missing derived value or bound provenance.")
        if (
            derived.get("nutrient") != "protein"
            or derived.get("unit") != "fraction"
            or derived.get("basis") != "as_fed"
            or derived.get("result_type") != "calculated"
            or item.get("nutrients", {}).get("protein") != derived.get("value")
            or item.get("nutrient_units", {}).get("protein") != "fraction"
            or item.get("nutrient_basis") != "as_fed"
        ):
            raise ResearchDemoError(f"{name} optimizer nutrient value does not match calculated provenance.")
        if (
            item.get("price_per_kg") != record.get("price_per_kg")
            or record.get("price_currency") != "XTS"
            or record.get("price_is_fictional") is not True
            or item.get("min_kg") != bounds.get("min")
            or item.get("max_kg") != bounds.get("max")
        ):
            raise ResearchDemoError(f"{name} price or inclusion bounds do not match demo provenance.")
        source = record.get("source")
        if not isinstance(source, Mapping) or not str(source.get("url", "")).startswith("https://"):
            raise ResearchDemoError(f"{name} must have an HTTPS literature source.")

    try:
        result = optimize_feed(ingredients, dict(formulation))
        qc = validate_formulation(ingredients, dict(formulation), result.quantities)
    except (InvalidInputError, OptimizationError, QualityControlError) as exc:
        raise ResearchDemoError(str(exc)) from exc

    return {
        "status": "success",
        "mode": "research_demo_only",
        "optimizer": {
            "quantities_kg": result.quantities,
            "batch_weight_kg": result.batch_weight_kg,
            "objective_cost_test_credits": result.total_cost,
            "test_credit_code": "XTS",
            "nutrient_values": result.nutrient_values,
            "solver_message": result.solver_message,
        },
        "quality_control": qc,
        "ingredient_provenance": [dict(record) for record in records],
        "notices": [
            provenance["notice"],
            "A successful result validates only this toy mathematical example; it is not a complete poultry diet.",
            "All nutrient values are calculated reference values, not measured laboratory results from Iranian supplier lots.",
            "XTS prices are fictional test credits and are not market prices or monetary quotations.",
            "Do not use this output to manufacture feed or feed birds.",
        ],
        "global_limitations": list(provenance.get("global_limitations", [])),
    }


def _read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ResearchDemoError(f"Could not read '{path}': {exc}") from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run the isolated reference-based research/demo optimizer example."
    )
    parser.add_argument(
        "--directory",
        type=Path,
        default=Path("examples/research-demo"),
        help="Directory containing ingredients.json, formulation.json and provenance.json.",
    )
    parser.add_argument("--output", type=Path, help="Optional JSON report path.")
    args = parser.parse_args(argv)
    try:
        report = evaluate_research_demo(
            _read_json(args.directory / "ingredients.json"),
            _read_json(args.directory / "formulation.json"),
            _read_json(args.directory / "provenance.json"),
        )
        rendered = json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(rendered + chr(10), encoding="utf-8")
        else:
            print(rendered)
        return 0
    except (ResearchDemoError, OSError, TypeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
