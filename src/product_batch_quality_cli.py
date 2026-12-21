"""CLI for finished-product batch quality evidence and human disposition."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

from src.product_batch_quality import (
    ProductBatchQualityError,
    build_product_batch_disposition,
    build_product_batch_quality_report,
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
    parser = argparse.ArgumentParser(description="Validate finished-feed batch sampling and laboratory evidence; optionally record a human disposition.")
    parser.add_argument("sample_record", type=Path)
    parser.add_argument("production_execution_report", type=Path)
    parser.add_argument("production_order_plan", type=Path)
    parser.add_argument("--disposition", type=Path, help="Optional human batch disposition JSON.")
    parser.add_argument("--output", type=Path, help="Optional output report JSON path.")
    args = parser.parse_args(argv)
    try:
        report = build_product_batch_quality_report(
            _load(args.sample_record),
            _load(args.production_execution_report),
            _load(args.production_order_plan),
        )
        if args.disposition:
            decision = build_product_batch_disposition(report, _load(args.disposition))
            report["human_disposition"] = decision
        rendered = json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(rendered + chr(10), encoding="utf-8")
        else:
            print(rendered)
        return 0
    except (ValueError, OSError, TypeError, ProductBatchQualityError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
