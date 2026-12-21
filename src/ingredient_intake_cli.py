"""Generate an operator-configured ingredient lot intake review."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

from src.ingredient_intake import build_lot_intake_review


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Review receipt documents, configured lab tests and physical inspection evidence."
    )
    parser.add_argument("dossier", type=Path, help="Validated ingredient lot dossier JSON.")
    parser.add_argument("intake_review", type=Path, help="Operator-configured receipt checklist JSON.")
    parser.add_argument("--output", type=Path, help="Optional output report JSON path.")
    args = parser.parse_args(argv)
    try:
        dossier: Any = json.loads(args.dossier.read_text(encoding="utf-8"))
        intake: Any = json.loads(args.intake_review.read_text(encoding="utf-8"))
        report = build_lot_intake_review(dossier, intake)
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
