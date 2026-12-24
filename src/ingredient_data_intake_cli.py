"""Convert a completed ingredient-data intake worksheet into a validated catalogue."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any, Mapping

from src.ingredient_catalog import validate_catalog


class IngredientDataIntakeError(ValueError):
    """Raised when an intake worksheet cannot become a validated catalogue."""


def build_catalogue_from_intake(raw: Any) -> dict[str, Any]:
    """Strip worksheet-only metadata and validate without filling or converting data."""
    if not isinstance(raw, Mapping):
        raise IngredientDataIntakeError("Intake worksheet root must be a JSON object.")
    if raw.get("schema_version_target") != 1:
        raise IngredientDataIntakeError("Intake worksheet schema_version_target must be 1.")
    ingredients = raw.get("ingredients")
    if not isinstance(ingredients, list) or not ingredients:
        raise IngredientDataIntakeError("Intake worksheet must contain a non-empty ingredients list.")
    candidate = {"schema_version": 1, "ingredients": ingredients}
    try:
        return validate_catalog(candidate)
    except ValueError as exc:
        raise IngredientDataIntakeError(
            "Intake worksheet is incomplete or invalid; no values were inferred or generated. "
            + str(exc)
        ) from exc


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Convert a completed ingredient-data intake worksheet into a validated catalogue."
    )
    parser.add_argument("intake", type=Path, help="Completed ingredient-data intake JSON worksheet.")
    parser.add_argument("--output", type=Path, required=True, help="Destination catalogue JSON path.")
    args = parser.parse_args(argv)
    try:
        raw = json.loads(args.intake.read_text(encoding="utf-8"))
        catalogue = build_catalogue_from_intake(raw)
        rendered = json.dumps(catalogue, indent=2, ensure_ascii=False, allow_nan=False)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + chr(10), encoding="utf-8")
        print(
            f"Validated catalogue written: {args.output} "
            f"({len(catalogue['ingredients'])} ingredients)."
        )
        print(
            "No nutrient values, laboratory evidence, prices, units, or analytical conversions "
            "were inferred or generated."
        )
        return 0
    except (OSError, json.JSONDecodeError, IngredientDataIntakeError, ValueError, TypeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
