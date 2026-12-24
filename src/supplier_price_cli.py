"""Append a supplier quotation to an ingredient catalogue without overwriting history."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

from src.supplier_price_history import (
    SupplierPriceHistoryError,
    append_supplier_price_quote,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Append a documented supplier quote to a catalogue and optionally activate it."
    )
    parser.add_argument("catalog", type=Path, help="Existing ingredient catalogue JSON.")
    parser.add_argument("quote", type=Path, help="JSON file containing one supplier quote.")
    parser.add_argument("--output", type=Path, required=True, help="New catalogue output path; existing files are never overwritten.")
    parser.add_argument("--ingredient-id", required=True, help="Exact ingredient_id in the catalogue.")
    parser.add_argument("--legacy-quote-id", help="Operator-assigned ID for the current active price when initializing history.")
    parser.add_argument("--activate", action="store_true", help="Make the newly appended quote the active optimizer price.")
    args = parser.parse_args(argv)
    try:
        if args.output.exists():
            raise SupplierPriceHistoryError(
                f"Output already exists and will not be overwritten: {args.output}"
            )
        raw_catalog: Any = json.loads(args.catalog.read_text(encoding="utf-8"))
        quote: Any = json.loads(args.quote.read_text(encoding="utf-8"))
        if isinstance(quote, dict):
            quote = {key: value for key, value in quote.items() if key != "_template_notice"}
        updated = append_supplier_price_quote(
            raw_catalog,
            args.ingredient_id,
            quote,
            activate=args.activate,
            legacy_quote_id=args.legacy_quote_id,
        )
        rendered = json.dumps(updated, indent=2, ensure_ascii=False, allow_nan=False)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + chr(10), encoding="utf-8")
        state = "activated" if args.activate else "retained as historical (active price unchanged)"
        print(
            f"Supplier quote {quote.get('quote_id') if isinstance(quote, dict) else '[unknown]'} "
            f"appended for {args.ingredient_id}; {state}. "
            f"New catalogue: {args.output}"
        )
        return 0
    except (OSError, json.JSONDecodeError, SupplierPriceHistoryError, ValueError, TypeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
