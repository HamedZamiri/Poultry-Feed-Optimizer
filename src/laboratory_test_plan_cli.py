"""CLI for profile-aware laboratory nutrient test request plans."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

from src.laboratory_test_plan import (
    LaboratoryTestPlanError,
    build_laboratory_test_plan,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Build a source-backed laboratory nutrient test checklist for a poultry profile phase."
    )
    parser.add_argument("request", type=Path, help="JSON request with profile, phase and ingredient identities.")
    parser.add_argument("--output", type=Path, required=True, help="New report path; existing files are never overwritten.")
    args = parser.parse_args(argv)
    try:
        raw: Any = json.loads(args.request.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise LaboratoryTestPlanError("Request root must be a JSON object.")
        report = build_laboratory_test_plan(**raw)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
        print(f"Laboratory test plan written: {args.output}")
        print(f"Status: {report['status']}")
        print(
            f"Tests requested: {report['summary']['total_ingredient_nutrient_tests']} "
            f"({report['summary']['ingredient_count']} ingredients × "
            f"{report['summary']['required_nutrient_count_per_ingredient']} nutrients)."
        )
        print("No ingredient values or laboratory results were generated.")
        return 0
    except (OSError, json.JSONDecodeError, LaboratoryTestPlanError, TypeError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
