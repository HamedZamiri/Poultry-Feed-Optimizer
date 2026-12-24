"""Append-only transcription of measured laboratory nutrient results.

This tool records operator-transcribed values against an existing exact sample
and report. It does not read/OCR PDFs, authenticate issuers, or interpret units.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import datetime
import hashlib
import json
import math
import numbers
from typing import Any, Mapping

from src.ingredient_catalog import IngredientCatalogError, validate_catalog
from src.ingredient_matrix import IngredientMatrixError, validate_ingredient_matrix
from src.nutrient_requirements import NUTRIENT_DEFINITIONS, NutrientRequirementError, validate_requirement


class LaboratoryTranscriptionError(ValueError):
    """Raised when a laboratory transcription cannot be safely appended."""


_REQUIRED_SOURCE_FIELDS = (
    "publisher", "document_title", "edition", "page_or_table", "url", "retrieved_date",
)
_REQUIRED_TRANSCRIPTION_FIELDS = ("transcription_id", "transcribed_by", "transcribed_at")
_ALLOWED_TRANSCRIPTION_FIELDS = set(_REQUIRED_TRANSCRIPTION_FIELDS) | {
    "ingredient_id", "sample_id", "report_id", "results",
}
_ALLOWED_RESULT_FIELDS = {
    "value", "analysis_method", "result_type", "laboratory_report_id",
    "unit", "basis", "analytical_form", "digestibility_method",
    "energy_system", "source",
}
_ALLOWED_SOURCE_FIELDS = set(_REQUIRED_SOURCE_FIELDS)


def _canonical_sha256(value: Any) -> str:
    """Hash deterministic UTF-8 JSON; this is integrity metadata, not authentication."""
    encoded = json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _validate_timestamp(value: Any, label: str) -> str:
    if not _nonempty(value):
        raise LaboratoryTranscriptionError(f"{label} must be a timezone-aware ISO-8601 timestamp.")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise LaboratoryTranscriptionError(f"{label} must be a timezone-aware ISO-8601 timestamp.") from exc
    if parsed.tzinfo is None:
        raise LaboratoryTranscriptionError(f"{label} must include a timezone.")
    return parsed.isoformat()


def _validate_result(nutrient_id: Any, raw: Any, report_id: str) -> dict[str, Any]:
    if not isinstance(nutrient_id, str) or nutrient_id not in NUTRIENT_DEFINITIONS:
        raise LaboratoryTranscriptionError(f"Unknown nutrient_id: {nutrient_id!r}.")
    if not isinstance(raw, Mapping):
        raise LaboratoryTranscriptionError(f"{nutrient_id} result must be an object.")
    unexpected = set(raw) - _ALLOWED_RESULT_FIELDS
    missing = _ALLOWED_RESULT_FIELDS - set(raw)
    if unexpected or missing:
        raise LaboratoryTranscriptionError(
            f"{nutrient_id} result fields mismatch (missing={sorted(missing)}, unexpected={sorted(unexpected)})."
        )
    result = deepcopy(dict(raw))
    if result.get("result_type") != "measured":
        raise LaboratoryTranscriptionError(
            f"{nutrient_id} must be transcribed as result_type='measured'; predicted/calculated values belong in a separate workflow."
        )
    if result.get("laboratory_report_id") != report_id:
        raise LaboratoryTranscriptionError(
            f"{nutrient_id}.laboratory_report_id must exactly match transcription report_id {report_id!r}."
        )
    value = result.get("value")
    if isinstance(value, bool) or not isinstance(value, numbers.Real) or not math.isfinite(float(value)) or float(value) < 0:
        raise LaboratoryTranscriptionError(f"{nutrient_id}.value must be a finite non-negative number.")
    if not _nonempty(result.get("analysis_method")):
        raise LaboratoryTranscriptionError(f"{nutrient_id}.analysis_method is required.")
    source = result.get("source")
    if not isinstance(source, Mapping) or any(not _nonempty(source.get(field)) for field in _REQUIRED_SOURCE_FIELDS):
        raise LaboratoryTranscriptionError(f"{nutrient_id}.source must contain complete source provenance.")
    unexpected_source_fields = set(source) - _ALLOWED_SOURCE_FIELDS
    if unexpected_source_fields:
        raise LaboratoryTranscriptionError(
            f"{nutrient_id}.source contains unsupported fields: {sorted(unexpected_source_fields)}."
        )
    for field in ("unit", "basis", "analytical_form"):
        if not _nonempty(result.get(field)):
            raise LaboratoryTranscriptionError(f"{nutrient_id}.{field} is required.")
    if "digestibility_method" not in result or "energy_system" not in result:
        raise LaboratoryTranscriptionError(
            f"{nutrient_id} must explicitly provide nullable digestibility_method and energy_system fields."
        )
    # Reuse the canonical requirement validator to check nutrient-specific
    # units/forms and provenance before the matrix validator checks the record.
    try:
        validate_requirement({
            "nutrient_id": nutrient_id,
            "measurement_basis": "diet_concentration",
            "unit": result["unit"],
            "basis": result["basis"],
            "analytical_form": result["analytical_form"],
            "digestibility_method": result["digestibility_method"],
            "energy_system": result["energy_system"],
            "min": 0,
            "max": None,
            "source": result["source"],
        })
        validate_ingredient_matrix(
            [{
                "name": f"transcription:{nutrient_id}",
                "price_per_kg": 0,
                "min_kg": 0,
                "max_kg": None,
                "nutrient_analyses": {nutrient_id: result},
            }],
            {nutrient_id: {
                "unit": result["unit"],
                "basis": result["basis"],
                "analytical_form": result["analytical_form"],
                "digestibility_method": result["digestibility_method"],
                "energy_system": result["energy_system"],
                "min": None,
                "max": None,
            }},
        )
    except (IngredientMatrixError, NutrientRequirementError) as exc:
        raise LaboratoryTranscriptionError(f"{nutrient_id} semantic validation failed: {exc}") from exc
    return result


def append_laboratory_transcription(
    *,
    catalogue: Mapping[str, Any],
    transcription: Mapping[str, Any],
) -> dict[str, Any]:
    """Append measured results to one exact existing sample; never overwrite."""
    if not isinstance(catalogue, Mapping):
        raise LaboratoryTranscriptionError("catalogue must be an object.")
    if not isinstance(transcription, Mapping):
        raise LaboratoryTranscriptionError("transcription must be an object.")
    unexpected_fields = set(transcription) - _ALLOWED_TRANSCRIPTION_FIELDS
    missing_fields = _ALLOWED_TRANSCRIPTION_FIELDS - set(transcription)
    if unexpected_fields or missing_fields:
        raise LaboratoryTranscriptionError(
            f"transcription fields mismatch (missing={sorted(missing_fields)}, unexpected={sorted(unexpected_fields)})."
        )
    try:
        validate_catalog(catalogue)
    except IngredientCatalogError as exc:
        raise LaboratoryTranscriptionError(f"Input catalogue is not valid: {exc}") from exc

    for field in _REQUIRED_TRANSCRIPTION_FIELDS:
        if not _nonempty(transcription.get(field)):
            raise LaboratoryTranscriptionError(f"transcription.{field} is required.")
    transcribed_at = _validate_timestamp(transcription["transcribed_at"], "transcription.transcribed_at")
    ingredient_id = transcription.get("ingredient_id")
    sample_id = transcription.get("sample_id")
    report_id = transcription.get("report_id")
    if not all(_nonempty(x) for x in (ingredient_id, sample_id, report_id)):
        raise LaboratoryTranscriptionError("ingredient_id, sample_id, and report_id are required.")
    results = transcription.get("results")
    if not isinstance(results, Mapping) or not results:
        raise LaboratoryTranscriptionError("transcription.results must be a non-empty nutrient_id-to-result object.")

    output_catalogue = deepcopy(dict(catalogue))
    ingredients = output_catalogue["ingredients"]
    ingredient = next((x for x in ingredients if x["ingredient_id"] == ingredient_id), None)
    if ingredient is None:
        raise LaboratoryTranscriptionError(f"Unknown ingredient_id {ingredient_id!r}.")
    sample = next((x for x in ingredient["samples"] if x["sample_id"] == sample_id), None)
    if sample is None:
        raise LaboratoryTranscriptionError(f"Unknown sample_id {sample_id!r} for ingredient {ingredient_id!r}.")
    actual_report_id = sample["analysis_report"]["report_id"]
    if report_id != actual_report_id:
        raise LaboratoryTranscriptionError(
            f"Transcription report_id {report_id!r} does not match sample report_id {actual_report_id!r}."
        )

    existing = sample["nutrient_analyses"]
    duplicates = sorted(set(results) & set(existing))
    if duplicates:
        raise LaboratoryTranscriptionError(
            f"Refusing to overwrite existing nutrient analyses: {duplicates}. Correct the source record through a separately reviewed amendment process."
        )
    if len(results) != len(set(results)):
        raise LaboratoryTranscriptionError("Duplicate nutrient IDs are not allowed.")

    appended = {}
    for nutrient_id, raw_result in results.items():
        appended[nutrient_id] = _validate_result(nutrient_id, raw_result, report_id)
    sample["nutrient_analyses"].update(appended)
    try:
        validate_catalog(output_catalogue)
    except IngredientCatalogError as exc:
        raise LaboratoryTranscriptionError(f"Updated catalogue failed canonical validation: {exc}") from exc

    integrity = {
        "algorithm": "sha256",
        "canonicalization": "UTF-8 JSON; sorted object keys; compact separators; non-ASCII preserved",
        "input_catalogue_sha256": _canonical_sha256(catalogue),
        "transcription_sha256": _canonical_sha256(transcription),
        "updated_catalogue_sha256": _canonical_sha256(output_catalogue),
        "meaning": "Deterministic content fingerprints only; they do not authenticate authorship, source documents, or scientific truth.",
    }
    return {
        "schema_version": 1,
        "report_type": "laboratory_transcription_append_receipt",
        "integrity": integrity,
        "transcription_id": transcription["transcription_id"],
        "transcribed_by": transcription["transcribed_by"],
        "transcribed_at": transcribed_at,
        "target": {
            "ingredient_id": ingredient_id,
            "sample_id": sample_id,
            "report_id": report_id,
        },
        "appended_nutrient_ids": list(appended),
        "appended_result_count": len(appended),
        "updated_catalogue": output_catalogue,
        "notice": (
            "This receipt records operator transcription only. It does not authenticate the laboratory, "
            "report, signer, accreditation, sample identity, or result accuracy; validate analytical method "
            "suitability; establish ingredient acceptance, nutritional adequacy, safety, Iranian legal "
            "conformity, manufacturing approval, or authorization to feed. No OCR, semantic inference, "
            "unit conversion, basis conversion, digestibility conversion, or energy-system conversion occurs. "
            "The original input catalogue is not modified and existing nutrient records are never overwritten."
        ),
    }
