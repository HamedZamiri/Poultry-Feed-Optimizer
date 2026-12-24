"""CLI for append-only measured laboratory result transcription."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any

from src.laboratory_transcription import (
    LaboratoryTranscriptionError,
    append_laboratory_transcription,
)

def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """Reject duplicate JSON object keys instead of silently keeping the last value."""
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate JSON object key: {key!r}.")
        result[key] = value
    return result


def _reject_nonstandard_constant(value: str) -> None:
    raise ValueError(f"Non-standard JSON numeric constant is not allowed: {value}.")


def _load_strict_json(path: Path) -> Any:
    return json.loads(
        path.read_text(encoding="utf-8"),
        object_pairs_hook=_reject_duplicate_keys,
        parse_constant=_reject_nonstandard_constant,
    )



def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Append operator-transcribed measured laboratory results to an exact sample without overwriting existing data."
    )
    parser.add_argument("catalogue", type=Path, help="Validated ingredient catalogue JSON.")
    parser.add_argument("transcription", type=Path, help="Measured laboratory transcription JSON.")
    parser.add_argument("--output", type=Path, required=True, help="New receipt JSON path containing updated_catalogue.")
    args = parser.parse_args(argv)
    try:
        catalogue: Any = _load_strict_json(args.catalogue)
        transcription: Any = _load_strict_json(args.transcription)
        receipt = append_laboratory_transcription(catalogue=catalogue, transcription=transcription)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(receipt, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
        print(f"Transcription receipt written: {args.output}")
        print(f"Appended measured nutrient records: {receipt['appended_result_count']}")
        print("Input catalogue and transcription files were not modified.")
        return 0
    except (OSError, json.JSONDecodeError, LaboratoryTranscriptionError, ValueError, TypeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
