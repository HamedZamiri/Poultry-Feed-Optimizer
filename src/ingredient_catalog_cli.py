"""Validate an ingredient catalogue JSON file before formulation use."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

from src.ingredient_catalog import validate_catalog
from src.ingredient_matrix import validate_ingredient_matrix


def build_catalogue_report(raw_catalog: Any) -> dict[str, Any]:
    """Validate all stored sample analyses and return a non-sensitive summary."""
    clean = validate_catalog(raw_catalog)
    ingredients_report = []
    total_samples = 0
    total_analyses = 0
    total_quality_indicators = 0
    total_quality_warnings = 0
    for ingredient in clean["ingredients"]:
        sample_reports = []
        for sample in ingredient["samples"]:
            analyses = sample["nutrient_analyses"]
            requirements = {
                nutrient_id: {
                    "min": None,
                    "max": None,
                    "unit": record.get("unit"),
                    "basis": record.get("basis"),
                    "analytical_form": record.get("analytical_form"),
                    "digestibility_method": record.get("digestibility_method"),
                    "energy_system": record.get("energy_system"),
                }
                for nutrient_id, record in analyses.items()
            }
            row = {
                "name": ingredient["name"],
                "price_per_kg": ingredient["price_per_kg"],
                "min_kg": ingredient["min_kg"],
                "max_kg": ingredient["max_kg"],
                "nutrient_analyses": analyses,
            }
            validate_ingredient_matrix([row], requirements)
            sample_reports.append({
                "sample_id": sample["sample_id"],
                "sampled_at": sample["sampled_at"],
                "laboratory": sample["laboratory"],
                "analysis_report_id": sample["analysis_report"]["report_id"],
                "analysis_date": sample["analysis_report"]["analysis_date"],
                "nutrient_count": len(analyses),
                "quality_indicator_count": len(sample["quality_indicators"]),
                "quality_indicators": sample["quality_indicators"],
                "quality_indicator_warnings": sample["quality_indicator_warnings"],
            })
            total_samples += 1
            total_analyses += len(analyses)
            total_quality_indicators += len(sample["quality_indicators"])
            total_quality_warnings += len(sample["quality_indicator_warnings"])
        ingredients_report.append({
            "ingredient_id": ingredient["ingredient_id"],
            "name": ingredient["name"],
            "price_currency": ingredient["price_currency"],
            "selected_price_id": ingredient.get("selected_price_id"),
            "active_price": {
                "price_per_kg": ingredient["price_per_kg"],
                "price_currency": ingredient["price_currency"],
                "price_as_of": ingredient["price_as_of"],
                "price_source": ingredient["price_source"],
                "selected_price_id": ingredient.get("selected_price_id"),
            },
            "price_history_count": len(ingredient.get("price_history", [])),
            "price_history": ingredient.get("price_history", []),
            "sample_count": len(sample_reports),
            "samples": sample_reports,
        })
    return {
        "status": "valid",
        "summary": {
            "ingredient_count": len(ingredients_report),
            "sample_count": total_samples,
            "nutrient_analysis_count": total_analyses,
            "quality_indicator_count": total_quality_indicators,
            "quality_review_warning_count": total_quality_warnings,
            "price_currencies": sorted({item["price_currency"] for item in clean["ingredients"]}),
            "supplier_price_quote_count": sum(len(item.get("price_history", [])) for item in clean["ingredients"]),
            "ingredients_with_versioned_price_history": sum(bool(item.get("price_history")) for item in clean["ingredients"]),
        },
        "ingredients": ingredients_report,
        "notice": "Structural and provenance validation only. Quality-indicator warnings require human review. This does not certify feed safety, nutrient accuracy, or formulation suitability.",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate an ingredient catalogue and its sample-analysis provenance."
    )
    parser.add_argument("catalog", type=Path, help="Path to ingredient catalogue JSON.")
    parser.add_argument("--output", type=Path, help="Optional path for the validation report JSON.")
    args = parser.parse_args(argv)
    try:
        raw = json.loads(args.catalog.read_text(encoding="utf-8"))
        report = build_catalogue_report(raw)
        rendered = json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False)
        if args.output is None:
            print(rendered)
        else:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(rendered + chr(10), encoding="utf-8")
        return 0
    except (OSError, json.JSONDecodeError, ValueError, TypeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
