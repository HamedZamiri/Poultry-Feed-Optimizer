"""CLI for finished-feed warehouse stock and dispatch ledger evaluation."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

from src.finished_goods import FinishedGoodsError, evaluate_finished_goods_ledger


def _load(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not read JSON file '{path}': {exc}") from exc
    if not isinstance(value, dict):
        raise ValueError(f"JSON root in '{path}' must be an object.")
    return value


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Evaluate finished-feed batch stock, human holds and customer dispatch history.")
    parser.add_argument("ledger", type=Path, help="Append-ordered finished-goods ledger JSON.")
    parser.add_argument("--as-of-date", required=True, help="Evaluation date (YYYY-MM-DD).")
    parser.add_argument("--output", type=Path, help="Optional output report JSON path.")
    args = parser.parse_args(argv)
    try:
        report = evaluate_finished_goods_ledger(_load(args.ledger), as_of_date=args.as_of_date)
        rendered = json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False)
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
