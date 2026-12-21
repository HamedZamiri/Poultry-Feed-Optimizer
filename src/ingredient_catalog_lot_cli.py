"""Cross-check an ingredient catalogue against one or more lot dossiers."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

from src.ingredient_catalog_lot import validate_catalog_lot_links


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Match catalogue samples to exact received-lot and laboratory dossiers."
    )
    parser.add_argument("catalog", type=Path, help="Ingredient catalogue JSON.")
    parser.add_argument("dossiers", type=Path, help="JSON file containing a non-empty array of lot dossiers.")
    parser.add_argument("--output", type=Path, help="Optional output report JSON path.")
    args = parser.parse_args(argv)
    try:
        catalog: Any = json.loads(args.catalog.read_text(encoding="utf-8"))
        dossiers: Any = json.loads(args.dossiers.read_text(encoding="utf-8"))
        report = validate_catalog_lot_links(catalog, dossiers)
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
