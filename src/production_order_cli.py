"""CLI for scaling a QC-passed formulation into a production order plan."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

from src.production_orders import ProductionOrderError, build_production_order_plan


def _load(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not read JSON file '{path}': {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"JSON root in '{path}' must be an object.")
    return value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Plan production-order material demand and FEFO stock reservations.")
    parser.add_argument("order", type=Path, help="Production order request JSON.")
    parser.add_argument("formulation_report", type=Path, help="Successful QC-passed formulation report JSON.")
    parser.add_argument("ingredient_catalog", type=Path, help="Ingredient catalogue JSON.")
    parser.add_argument("inventory_ledger", type=Path, help="Current inventory event ledger JSON.")
    parser.add_argument("--output", type=Path, help="Optional output report JSON path.")
    args = parser.parse_args(argv)
    try:
        report = build_production_order_plan(
            _load(args.order), _load(args.formulation_report),
            _load(args.ingredient_catalog), _load(args.inventory_ledger),
        )
        rendered = json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(rendered + chr(10), encoding="utf-8")
        else:
            print(rendered)
        return 0 if report["status"] == "ready_for_reservation" else 2
    except (ValueError, OSError, TypeError, ProductionOrderError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
