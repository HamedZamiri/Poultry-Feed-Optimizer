"""Command-line report for ingredient intake worksheet completeness."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

from src.ingredient_data_readiness import (
    IngredientDataReadinessError,
    build_ingredient_data_readiness_report,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Assess ingredient-data worksheet completeness without changing or inferring input values."
    )
    parser.add_argument("intake", type=Path, help="Ingredient-data intake worksheet JSON.")
    parser.add_argument("--output", type=Path, required=True, help="New readiness report JSON path.")
    args = parser.parse_args(argv)
    try:
        raw: Any = json.loads(args.intake.read_text(encoding="utf-8"))
        report = build_ingredient_data_readiness_report(raw)
        rendered = json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8", newline="\n") as handle:
            handle.write(rendered + "\n")
        print(f"Readiness report written: {args.output}")
        print(f"Status: {report['overall_status']}")
        print(
            f"Ingredients: {report['summary']['complete_ingredient_count']} complete, "
            f"{report['summary']['incomplete_ingredient_count']} incomplete."
        )
        print("No values were inferred, generated, normalized or written back to the worksheet.")
        return 0
    except (OSError, json.JSONDecodeError, IngredientDataReadinessError, ValueError, TypeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
