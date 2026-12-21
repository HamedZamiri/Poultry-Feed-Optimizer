"""Evaluate a lot-level inventory event ledger."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

from src.ingredient_inventory import evaluate_inventory_ledger, plan_fefo_allocations


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Derive ingredient lot stock balances from a receipt/disposition/issue event ledger."
    )
    parser.add_argument("ledger", type=Path, help="Inventory event ledger JSON.")
    parser.add_argument("--as-of", required=True, help="Evaluation date (YYYY-MM-DD).")
    parser.add_argument("--output", type=Path, help="Optional output report JSON path.")
    parser.add_argument("--fefo-ingredient", help="Optional ingredient ID for a FEFO allocation plan.")
    parser.add_argument("--fefo-quantity-kg", type=float, help="Required quantity for the optional FEFO plan.")
    args = parser.parse_args(argv)
    if (args.fefo_ingredient is None) != (args.fefo_quantity_kg is None):
        parser.error("--fefo-ingredient and --fefo-quantity-kg must be supplied together.")
    try:
        ledger: Any = json.loads(args.ledger.read_text(encoding="utf-8"))
        report = evaluate_inventory_ledger(ledger, as_of_date=args.as_of)
        if args.fefo_ingredient is not None:
            output = {
                "inventory_report": report,
                "fefo_plan": plan_fefo_allocations(
                    report,
                    ingredient_id=args.fefo_ingredient,
                    required_kg=args.fefo_quantity_kg,
                ),
            }
        else:
            output = report
        rendered = json.dumps(output, indent=2, ensure_ascii=False, allow_nan=False)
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
