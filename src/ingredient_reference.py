"""Literature-derived ingredient reference statistics for screening only.

These profiles are not lot analyses and are never passed to the optimizer.
"""
from __future__ import annotations

import json
import math
import numbers
from pathlib import Path
from typing import Any, Mapping


class IngredientReferenceError(ValueError):
    """Raised when the ingredient reference catalogue is malformed."""


_ALLOWED_BASES = {"as_fed", "dry_matter", "nitrogen_basis"}


def _number(value: Any, label: str, *, nullable: bool = False) -> float | None:
    if value is None and nullable:
        return None
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise IngredientReferenceError(f"{label} must be a finite number.")
    result = float(value)
    if not math.isfinite(result):
        raise IngredientReferenceError(f"{label} must be a finite number.")
    return result


def validate_reference_catalog(catalog: Any) -> dict[str, Any]:
    """Validate statistical ranges and source provenance without converting units."""
    if not isinstance(catalog, Mapping) or catalog.get("schema_version") != 1:
        raise IngredientReferenceError("Reference catalog must be an object with schema_version 1.")
    profiles = catalog.get("profiles")
    if not isinstance(profiles, list) or not profiles:
        raise IngredientReferenceError("Reference catalog profiles must be a non-empty list.")
    seen: set[str] = set()
    clean_profiles = []
    for index, profile in enumerate(profiles):
        if not isinstance(profile, Mapping):
            raise IngredientReferenceError(f"Profile {index} must be an object.")
        profile_id = profile.get("profile_id")
        if not isinstance(profile_id, str) or not profile_id.strip() or profile_id in seen:
            raise IngredientReferenceError(f"Profile {index} has an invalid or duplicate profile_id.")
        seen.add(profile_id)
        source = profile.get("source")
        if not isinstance(source, Mapping):
            raise IngredientReferenceError(f"{profile_id}.source is required.")
        for field in ("publisher", "document_title", "edition", "page_or_table", "url", "retrieved_date"):
            if not isinstance(source.get(field), str) or not source[field].strip():
                raise IngredientReferenceError(f"{profile_id}.source.{field} is required.")
        values = profile.get("reference_values")
        if not isinstance(values, Mapping) or not values:
            raise IngredientReferenceError(f"{profile_id}.reference_values must be a non-empty object.")
        clean_values = {}
        for metric, raw in values.items():
            if not isinstance(metric, str) or not metric.strip() or not isinstance(raw, Mapping):
                raise IngredientReferenceError(f"{profile_id} has an invalid reference metric.")
            mean = _number(raw.get("mean"), f"{profile_id}.{metric}.mean")
            low = _number(raw.get("min"), f"{profile_id}.{metric}.min")
            high = _number(raw.get("max"), f"{profile_id}.{metric}.max")
            sd = _number(raw.get("sd"), f"{profile_id}.{metric}.sd", nullable=True)
            count = raw.get("sample_count")
            if isinstance(count, bool) or not isinstance(count, int) or count < 1:
                raise IngredientReferenceError(f"{profile_id}.{metric}.sample_count must be a positive integer.")
            unit, basis = raw.get("unit"), raw.get("basis")
            if not isinstance(unit, str) or not unit.strip():
                raise IngredientReferenceError(f"{profile_id}.{metric}.unit is required.")
            if basis not in _ALLOWED_BASES:
                raise IngredientReferenceError(f"{profile_id}.{metric}.basis is unsupported.")
            if low < 0 or high < low or not low <= mean <= high or (sd is not None and sd < 0):
                raise IngredientReferenceError(f"{profile_id}.{metric} has invalid statistical bounds.")
            estimate = raw.get("estimate")
            if not isinstance(estimate, bool):
                raise IngredientReferenceError(f"{profile_id}.{metric}.estimate must be boolean.")
            clean_values[metric] = {
                "mean": mean, "sd": sd, "min": low, "max": high,
                "sample_count": count, "unit": unit, "basis": basis, "estimate": estimate,
            }
        clean_profiles.append({
            "profile_id": profile_id,
            "ingredient_class": profile.get("ingredient_class"),
            "product_specification": profile.get("product_specification"),
            "geography": profile.get("geography"),
            "source": dict(source),
            "reference_values": clean_values,
            "notes": list(profile.get("notes", [])),
        })
    return {
        "schema_version": 1,
        "description": catalog.get("description", ""),
        "profiles": clean_profiles,
    }


def load_reference_catalog(path: str | Path | None = None) -> dict[str, Any]:
    """Load the committed literature reference catalogue."""
    source_path = Path(path) if path is not None else (
        Path(__file__).resolve().parent.parent / "data" / "ingredient_reference_composition.json"
    )
    try:
        catalog = json.loads(source_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise IngredientReferenceError(f"Could not load ingredient reference catalogue: {exc}") from exc
    return validate_reference_catalog(catalog)


def list_reference_profiles() -> list[dict[str, Any]]:
    """Return profile IDs and human-readable applicability labels."""
    catalog = load_reference_catalog()
    return [
        {
            "profile_id": item["profile_id"],
            "ingredient_class": item["ingredient_class"],
            "product_specification": item["product_specification"],
            "geography": item["geography"],
        }
        for item in catalog["profiles"]
    ]


def get_reference_profile(profile_id: str) -> dict[str, Any]:
    """Return one exact product/geography reference profile."""
    for profile in load_reference_catalog()["profiles"]:
        if profile["profile_id"] == profile_id:
            return profile
    raise IngredientReferenceError(f"Unknown ingredient reference profile '{profile_id}'.")


def compare_sample_to_reference(
    profile_id: str,
    analyses: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    """Compare supplied sample metrics with literature ranges; never reject or convert.

    A result outside a literature range is a review warning, not proof of a bad
    sample. Different units or analytical bases are reported as not comparable.
    """
    if not isinstance(analyses, Mapping):
        raise IngredientReferenceError("analyses must map metric IDs to analytical result objects.")
    profile = get_reference_profile(profile_id)
    comparisons = []
    for metric, reference in profile["reference_values"].items():
        sample = analyses.get(metric)
        if sample is None:
            comparisons.append({"metric": metric, "status": "not_provided"})
            continue
        if not isinstance(sample, Mapping):
            raise IngredientReferenceError(f"Sample analysis '{metric}' must be an object.")
        value = _number(sample.get("value"), f"analyses.{metric}.value")
        if sample.get("unit") != reference["unit"] or sample.get("basis") != reference["basis"]:
            comparisons.append({
                "metric": metric,
                "status": "not_comparable",
                "expected_unit": reference["unit"],
                "expected_basis": reference["basis"],
                "received_unit": sample.get("unit"),
                "received_basis": sample.get("basis"),
            })
            continue
        inside = reference["min"] <= value <= reference["max"]
        comparisons.append({
            "metric": metric,
            "status": "within_reference_range" if inside else "outside_reference_range",
            "value": value,
            "unit": reference["unit"],
            "basis": reference["basis"],
            "reference_min": reference["min"],
            "reference_max": reference["max"],
            "reference_mean": reference["mean"],
            "reference_sample_count": reference["sample_count"],
            "reference_estimate": reference["estimate"],
        })
    warnings = [
        item for item in comparisons
        if item["status"] in {"outside_reference_range", "not_comparable"}
    ]
    return {
        "reference_profile_id": profile_id,
        "source": profile["source"],
        "comparisons": comparisons,
        "warnings": warnings,
        "optimizer_eligible": False,
        "notice": "Literature ranges are screening references only; this result does not create or validate a lot analysis.",
    }
