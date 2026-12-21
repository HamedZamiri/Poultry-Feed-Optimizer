"""CLI for operator-confirmed production execution reconciliation."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

from src.production_execution import ProductionExecutionError, build_production_execution_report


def _load(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not read JSON file '{path}': {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"JSON root in '{path}' must be an object.")
    return value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Reconcile actual production weighments against an order plan and inventory reservations.")
    parser.add_argument("execution", type=Path, help="Operator-entered production execution JSON.")
    parser.add_argument("order_plan", type=Path, help="Ready production-order plan JSON.")
    parser.add_argument("inventory_ledger", type=Path, help="Ledger including the order's persisted reservation events.")
    parser.add_argument("--output", type=Path, help="Optional output report JSON path.")
    args = parser.parse_args(argv)
    try:
        report = build_production_execution_report(_load(args.execution), _load(args.order_plan), _load(args.inventory_ledger))
        rendered = json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(rendered + chr(10), encoding="utf-8")
        else:
            print(rendered)
        return 0
    except (ValueError, OSError, TypeError, ProductionExecutionError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
