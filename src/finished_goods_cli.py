"""CLI for finished-feed warehouse stock, customer reservations and dispatch proposals."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

from src.finished_goods import (
    FinishedGoodsError,
    evaluate_finished_goods_ledger,
    propose_batch_dispatch,
    propose_sales_order_reservation,
)


def _load(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not read JSON file '{path}': {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"JSON root in '{path}' must be an object.")
    return value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate finished-feed stock or create a proposed customer-order reservation / dispatch event.")
    parser.add_argument("ledger", type=Path, help="Append-ordered finished-goods ledger JSON.")
    parser.add_argument("--as-of-date", required=True, help="Evaluation date (YYYY-MM-DD).")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--propose-reservation", action="store_true", help="Create a non-persisted customer-order allocation event.")
    mode.add_argument("--propose-dispatch", action="store_true", help="Create a non-persisted dispatch event against an existing reservation.")
    parser.add_argument("--batch-id")
    parser.add_argument("--customer-id")
    parser.add_argument("--customer-order-id")
    parser.add_argument("--reservation-id")
    parser.add_argument("--quantity-kg", type=float)
    parser.add_argument("--occurred-at", help="Timezone-aware ISO-8601 timestamp.")
    parser.add_argument("--actor")
    parser.add_argument("--location")
    parser.add_argument("--dispatch-reference")
    parser.add_argument("--reference")
    parser.add_argument("--output", type=Path, help="Optional output report / proposal JSON path.")
    args = parser.parse_args(argv)
    try:
        ledger = _load(args.ledger)
        report = evaluate_finished_goods_ledger(ledger, as_of_date=args.as_of_date)
        if args.propose_reservation or args.propose_dispatch:
            required = {
                "batch_id": args.batch_id, "customer_id": args.customer_id,
                "customer_order_id": args.customer_order_id, "reservation_id": args.reservation_id,
                "quantity_kg": args.quantity_kg, "occurred_at": args.occurred_at,
                "actor": args.actor, "location": args.location,
            }
            if args.propose_dispatch:
                required.update({"dispatch_reference": args.dispatch_reference, "reference": args.reference})
            missing = [key for key, value in required.items() if value is None or (isinstance(value, str) and not value.strip())]
            if missing:
                raise ValueError("Missing required proposal arguments: " + ", ".join(missing))
            common = {
                "inventory_report": report, "batch_id": args.batch_id,
                "customer_id": args.customer_id, "customer_order_id": args.customer_order_id,
                "quantity_kg": args.quantity_kg, "reservation_id": args.reservation_id,
                "occurred_at": args.occurred_at, "actor": args.actor, "location": args.location,
            }
            if args.propose_reservation:
                result = propose_sales_order_reservation(**common)
            else:
                result = propose_batch_dispatch(
                    **common, dispatch_reference=args.dispatch_reference, reference=args.reference,
                )
        else:
            result = report
        rendered = json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(rendered + chr(10), encoding="utf-8")
        else:
            print(rendered)
        return 0
    except (ValueError, OSError, TypeError, FinishedGoodsError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
