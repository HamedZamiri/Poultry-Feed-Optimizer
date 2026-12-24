"""Validate one ingredient-lot traceability dossier JSON file."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

from src.ingredient_lot import validate_ingredient_lot_dossier, verify_laboratory_report_file


def build_lot_dossier_report(raw: Any) -> dict[str, Any]:
    """Return a validated, review-only lot dossier."""
    return validate_ingredient_lot_dossier(raw)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate ingredient lot identity, laboratory provenance and chain of custody."
    )
    parser.add_argument("dossier", type=Path, help="Path to ingredient lot dossier JSON.")
    parser.add_argument("--output", type=Path, help="Optional path for the validated report JSON.")
    parser.add_argument("--report-file", type=Path, help="Optional local PDF/image/report file to verify against recorded SHA-256 and byte size.")
    args = parser.parse_args(argv)
    try:
        raw = json.loads(args.dossier.read_text(encoding="utf-8"))
        report = (
            verify_laboratory_report_file(raw, args.report_file)
            if args.report_file is not None
            else build_lot_dossier_report(raw)
        )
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
