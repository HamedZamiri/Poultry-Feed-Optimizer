"""Traceable ingredient quality and safety indicators, separate from nutrient inputs."""
from __future__ import annotations

from datetime import date
import json
import math
import numbers
from pathlib import Path
from typing import Any, Mapping

_REGISTRY_PATH = Path(__file__).resolve().parents[1] / "data" / "quality_indicator_definitions.json"


class IngredientQualityError(ValueError):
    """Raised when a sample quality-indicator record is malformed or inapplicable."""


def load_quality_indicator_registry() -> dict[str, Any]:
    try:
        return json.loads(_REGISTRY_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise IngredientQualityError(f"Could not load quality indicator registry: {exc}") from exc


def validate_quality_indicators(
    records: Any,
    *,
    ingredient_class: str | None,
    report_id: str,
) -> dict[str, Any]:
    """Validate indicator results and return review warnings without safety certification."""
    if records is None:
        records = []
    if not isinstance(records, list):
        raise IngredientQualityError("quality_indicators must be a list.")
    registry = load_quality_indicator_registry()
    definitions = {item["metric_id"]: item for item in registry["indicators"]}
    clean: list[dict[str, Any]] = []
    warnings: list[str] = []
    seen: set[str] = set()
    for index, record in enumerate(records):
        label = f"quality_indicators[{index}]"
        if not isinstance(record, Mapping):
            raise IngredientQualityError(f"{label} must be an object.")
        metric_id = record.get("metric_id")
        if not isinstance(metric_id, str) or metric_id not in definitions:
            raise IngredientQualityError(f"{label}.metric_id is not registered.")
        if metric_id in seen:
            raise IngredientQualityError(f"Duplicate quality indicator '{metric_id}'.")
        seen.add(metric_id)
        definition = definitions[metric_id]
        value = record.get("value")
        if isinstance(value, bool) or not isinstance(value, numbers.Real) or not math.isfinite(float(value)) or value < 0:
            raise IngredientQualityError(f"{label}.value must be a finite non-negative number.")
        if record.get("unit") != definition["unit"]:
            raise IngredientQualityError(
                f"{label}.unit must be exactly '{definition['unit']}' for {metric_id}; no implicit conversion is performed."
            )
        method = record.get("analysis_method")
        if not isinstance(method, str) or not method.strip():
            raise IngredientQualityError(f"{label}.analysis_method is required.")
        result_type = record.get("result_type")
        if result_type not in {"measured", "predicted", "calculated"}:
            raise IngredientQualityError(f"{label}.result_type must be measured, predicted, or calculated.")
        tested_at = record.get("tested_at")
        if not isinstance(tested_at, str):
            raise IngredientQualityError(f"{label}.tested_at must be an ISO date.")
        try:
            date.fromisoformat(tested_at)
        except ValueError as exc:
            raise IngredientQualityError(f"{label}.tested_at must be an ISO date.") from exc
        linked_report_id = record.get("report_id")
        if not isinstance(linked_report_id, str) or linked_report_id != report_id:
            raise IngredientQualityError(f"{label}.report_id must match the sample analysis_report.report_id.")
        if ingredient_class:
            if ingredient_class not in definition["applicable_ingredient_classes"]:
                raise IngredientQualityError(
                    f"{metric_id} is not registered for ingredient_class '{ingredient_class}'."
                )
        else:
            warnings.append(
                f"Ingredient class is unspecified; applicability of {metric_id} was not checked."
            )
        clean.append({
            "metric_id": metric_id,
            "value": float(value),
            "unit": definition["unit"],
            "analysis_method": method,
            "result_type": result_type,
            "tested_at": tested_at,
            "report_id": linked_report_id,
        })
    if not clean:
        warnings.append(
            "No quality-indicator results are recorded for this sample; this is not evidence that the lot is safe."
        )
    return {"indicators": clean, "warnings": warnings}


def list_quality_indicator_definitions() -> list[dict[str, Any]]:
    """Return registered indicator definitions for user interfaces and documentation."""
    return load_quality_indicator_registry()["indicators"]
