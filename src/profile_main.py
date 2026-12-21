"""JSON-configured command-line entry point for species-aware formulations."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

from src.formulation_pipeline import FormulationPipelineError, run_formulation_pipeline


def _load_config(path: Path) -> dict[str, Any]:
    try:
        with path.open("r", encoding="utf-8") as handle:
            config = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not read configuration file '{path}': {exc}") from exc
    if not isinstance(config, dict):
        raise ValueError("Configuration root must be a JSON object.")
    return config


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Run a profile-aware poultry feed formulation from a JSON request."
    )
    parser.add_argument("config", type=Path, help="Path to the formulation request JSON file.")
    parser.add_argument("--output", type=Path, help="Optional path for the JSON result report.")
    args = parser.parse_args(argv)

    try:
        config = _load_config(args.config)
        report = run_formulation_pipeline(**config)
        rendered = json.dumps(report, indent=2, ensure_ascii=False, allow_nan=False)
        if args.output is not None:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(rendered + chr(10), encoding="utf-8")
        else:
            print(rendered)
        return 0
    except (ValueError, OSError, TypeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
