"""CLI for profile-aware lab evidence gaps in an ingredient intake worksheet."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

from src.profiled_intake_readiness import (
    ProfiledIntakeReadinessError,
    build_profiled_intake_readiness_report,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Compare intake worksheet samples with the exact laboratory panel for a poultry profile phase."
    )
    parser.add_argument("request", type=Path, help="JSON with intake_worksheet and profile_request.")
    parser.add_argument("--output", type=Path, required=True, help="New report path; existing files are never overwritten.")
    args = parser.parse_args(argv)
    try:
        raw: Any = json.loads(args.request.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ProfiledIntakeReadinessError("Request root must be an object.")
        report = build_profiled_intake_readiness_report(**raw)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
        summary = report["summary"]
        print(f"Profiled intake report written: {args.output}")
        print(f"Status: {report['status']}")
        print(f"Measured evidence: {summary['measured_covered']}/{summary['required_slots']}")
        print("Input worksheet was not modified; no values or conversions were inferred.")
        return 0
    except (OSError, json.JSONDecodeError, ProfiledIntakeReadinessError, TypeError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
