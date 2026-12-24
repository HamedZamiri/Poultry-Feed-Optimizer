"""CLI for profile-aware measured nutrient coverage preflight reports."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

from src.nutrient_coverage import NutrientCoverageError, build_nutrient_coverage_report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Audit selected ingredient samples for measured nutrient coverage in a profile phase."
    )
    parser.add_argument("config", type=Path, help="JSON request with profile, phase, catalogue and sample selection.")
    parser.add_argument("--output", type=Path, required=True, help="New report path; existing files are never overwritten.")
    args = parser.parse_args(argv)
    try:
        with args.config.open("r", encoding="utf-8") as handle:
            config: Any = json.load(handle)
        if not isinstance(config, dict):
            raise NutrientCoverageError("Configuration root must be a JSON object.")
        report = build_nutrient_coverage_report(**config)
        if args.output.exists():
            raise NutrientCoverageError(f"Output already exists; refusing to overwrite: {args.output}")
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(
            json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + chr(10),
            encoding="utf-8",
        )
        print(f"Coverage report written: {args.output}")
        print(f"Status: {report['status']}")
        print(
            "Measured evidence: "
            f"{report['summary']['measured_evidence_slots_covered']}/"
            f"{report['summary']['total_required_evidence_slots']}"
        )
        return 0
    except (OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
