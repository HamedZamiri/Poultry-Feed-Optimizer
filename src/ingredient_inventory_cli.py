"""Evaluate a lot-level inventory event ledger."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

from src.ingredient_inventory import evaluate_inventory_ledger


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Derive ingredient lot stock balances from a receipt/disposition/issue event ledger."
    )
    parser.add_argument("ledger", type=Path, help="Inventory event ledger JSON.")
    parser.add_argument("--as-of", required=True, help="Evaluation date (YYYY-MM-DD).")
    parser.add_argument("--output", type=Path, help="Optional output report JSON path.")
    args = parser.parse_args(argv)
    try:
        ledger: Any = json.loads(args.ledger.read_text(encoding="utf-8"))
        report = evaluate_inventory_ledger(ledger, as_of_date=args.as_of)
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
