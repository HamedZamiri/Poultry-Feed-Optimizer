"""Versioned ingredient catalogue with explicit analytical sample selection."""
from __future__ import annotations

from datetime import date, datetime
import math
import numbers
from typing import Any, Mapping

from src.ingredient_matrix import IngredientMatrixError, validate_ingredient_matrix
from src.ingredient_quality import IngredientQualityError, validate_quality_indicators


class IngredientCatalogError(ValueError):
    """Raised when catalogue structure or selected analytical samples are invalid."""


def _finite(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise IngredientCatalogError(f"{label} must be a finite number.")
    result = float(value)
    if not math.isfinite(result):
        raise IngredientCatalogError(f"{label} must be a finite number.")
    return result


def _validate_report_integrity(value: Any, label: str) -> dict[str, Any] | None:
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise IngredientCatalogError(f"{label}.document_integrity must be an object.")
    digest = value.get("sha256")
    if not isinstance(digest, str) or len(digest) != 64 or any(
        char not in "0123456789abcdefABCDEF" for char in digest
    ):
        raise IngredientCatalogError(f"{label}.document_integrity.sha256 must be a 64-character hexadecimal SHA-256 digest.")
    byte_size = value.get("byte_size")
    if isinstance(byte_size, bool) or not isinstance(byte_size, int) or byte_size <= 0:
        raise IngredientCatalogError(f"{label}.document_integrity.byte_size must be a positive integer.")
    captured_at = value.get("captured_at")
    if not isinstance(captured_at, str):
        raise IngredientCatalogError(f"{label}.document_integrity.captured_at must be a timezone-aware ISO-8601 timestamp.")
    try:
        parsed = datetime.fromisoformat(captured_at.replace("Z", "+00:00"))
    except ValueError as exc:
        raise IngredientCatalogError(f"{label}.document_integrity.captured_at must be a timezone-aware ISO-8601 timestamp.") from exc
    if parsed.tzinfo is None:
        raise IngredientCatalogError(f"{label}.document_integrity.captured_at must include a timezone.")
    for field in ("original_filename", "captured_by"):
        if not isinstance(value.get(field), str) or not value[field].strip():
            raise IngredientCatalogError(f"{label}.document_integrity.{field} is required.")
    return {
        "sha256": digest.lower(),
        "byte_size": byte_size,
        "original_filename": value["original_filename"].strip(),
        "captured_at": parsed.isoformat(),
        "captured_by": value["captured_by"].strip(),
    }


def validate_catalog(catalog: Any) -> dict[str, Any]:
    """Validate catalogue identity, ingredient records, prices and sample metadata."""
    if not isinstance(catalog, Mapping) or catalog.get("schema_version") != 1:
        raise IngredientCatalogError("catalog must be an object with schema_version 1.")
    ingredients = catalog.get("ingredients")
    if not isinstance(ingredients, list) or not ingredients:
        raise IngredientCatalogError("catalog.ingredients must be a non-empty list.")
    clean = []
    ids: set[str] = set()
    for index, item in enumerate(ingredients):
        if not isinstance(item, Mapping):
            raise IngredientCatalogError(f"Ingredient {index} must be an object.")
        ingredient_id, name = item.get("ingredient_id"), item.get("name")
        ingredient_class = item.get("ingredient_class")
        if ingredient_class is not None and (
            not isinstance(ingredient_class, str) or not ingredient_class.strip()
        ):
            raise IngredientCatalogError(f"{ingredient_id or index}.ingredient_class must be a non-empty string when supplied.")
        if not isinstance(ingredient_id, str) or not ingredient_id.strip() or ingredient_id in ids:
            raise IngredientCatalogError(f"Ingredient {index} has an invalid or duplicate ingredient_id.")
        if not isinstance(name, str) or not name.strip():
            raise IngredientCatalogError(f"{ingredient_id}.name is required.")
        ids.add(ingredient_id)
        price = _finite(item.get("price_per_kg"), f"{ingredient_id}.price_per_kg")
        if price < 0:
            raise IngredientCatalogError(f"{ingredient_id}.price_per_kg cannot be negative.")
        currency = item.get("price_currency")
        if (
            not isinstance(currency, str)
            or len(currency) != 3
            or not currency.isalpha()
        ):
            raise IngredientCatalogError(f"{ingredient_id}.price_currency must be a 3-letter alphabetic currency code.")
        bounds = item.get("inclusion_bounds_kg")
        if not isinstance(bounds, Mapping):
            raise IngredientCatalogError(f"{ingredient_id}.inclusion_bounds_kg is required.")
        lower = _finite(bounds.get("min", 0), f"{ingredient_id}.inclusion_bounds_kg.min")
        upper_raw = bounds.get("max")
        upper = None if upper_raw is None else _finite(upper_raw, f"{ingredient_id}.inclusion_bounds_kg.max")
        if lower < 0 or (upper is not None and upper < lower):
            raise IngredientCatalogError(f"{ingredient_id} has invalid inclusion bounds.")
        samples = item.get("samples")
        if not isinstance(samples, list) or not samples:
            raise IngredientCatalogError(f"{ingredient_id}.samples must be a non-empty list.")
        sample_ids: set[str] = set()
        clean_samples = []
        for sample_index, sample in enumerate(samples):
            if not isinstance(sample, Mapping):
                raise IngredientCatalogError(f"{ingredient_id}.samples[{sample_index}] must be an object.")
            sample_id = sample.get("sample_id")
            if not isinstance(sample_id, str) or not sample_id.strip() or sample_id in sample_ids:
                raise IngredientCatalogError(f"{ingredient_id} has an invalid or duplicate sample_id.")
            sample_ids.add(sample_id)
            sampled_at = sample.get("sampled_at")
            if not isinstance(sampled_at, str):
                raise IngredientCatalogError(f"{ingredient_id}.{sample_id}.sampled_at must be ISO date.")
            try:
                date.fromisoformat(sampled_at)
            except ValueError as exc:
                raise IngredientCatalogError(f"{ingredient_id}.{sample_id}.sampled_at must be ISO date.") from exc
            moisture = _finite(sample.get("moisture_fraction"), f"{ingredient_id}.{sample_id}.moisture_fraction")
            if not 0 <= moisture < 1:
                raise IngredientCatalogError(f"{ingredient_id}.{sample_id}.moisture_fraction must be in [0, 1).")
            lab = sample.get("laboratory")
            if not isinstance(lab, str) or not lab.strip():
                raise IngredientCatalogError(f"{ingredient_id}.{sample_id}.laboratory is required.")
            analysis_report = sample.get("analysis_report")
            if not isinstance(analysis_report, Mapping):
                raise IngredientCatalogError(f"{ingredient_id}.{sample_id}.analysis_report is required.")
            report_id = analysis_report.get("report_id")
            if not isinstance(report_id, str) or not report_id.strip():
                raise IngredientCatalogError(f"{ingredient_id}.{sample_id}.analysis_report.report_id is required.")
            report_date = analysis_report.get("analysis_date")
            if not isinstance(report_date, str):
                raise IngredientCatalogError(f"{ingredient_id}.{sample_id}.analysis_report.analysis_date must be ISO date.")
            try:
                date.fromisoformat(report_date)
            except ValueError as exc:
                raise IngredientCatalogError(f"{ingredient_id}.{sample_id}.analysis_report.analysis_date must be ISO date.") from exc
            report_reference = analysis_report.get("report_reference")
            if not isinstance(report_reference, str) or not report_reference.strip():
                raise IngredientCatalogError(f"{ingredient_id}.{sample_id}.analysis_report.report_reference is required.")
            report_integrity = _validate_report_integrity(
                analysis_report.get("document_integrity"),
                f"{ingredient_id}.{sample_id}.analysis_report",
            )
            analyses = sample.get("nutrient_analyses")
            if not isinstance(analyses, Mapping) or not analyses:
                raise IngredientCatalogError(f"{ingredient_id}.{sample_id}.nutrient_analyses is required.")
            for nutrient_id, analysis in analyses.items():
                if isinstance(analysis, Mapping) and analysis.get("result_type") == "measured":
                    if analysis.get("laboratory_report_id") != report_id:
                        raise IngredientCatalogError(
                            f"{ingredient_id}.{sample_id}.nutrient_analyses.{nutrient_id}.laboratory_report_id "
                            f"must match analysis_report.report_id '{report_id}' for measured results."
                        )
            try:
                quality = validate_quality_indicators(
                    sample.get("quality_indicators", []),
                    ingredient_class=ingredient_class,
                    report_id=report_id,
                )
            except IngredientQualityError as exc:
                raise IngredientCatalogError(f"{ingredient_id}.{sample_id}: {exc}") from exc
            clean_samples.append({
                "sample_id": sample_id,
                "sampled_at": sampled_at,
                "moisture_fraction": moisture,
                "laboratory": lab,
                "analysis_report": {
                    "report_id": report_id,
                    "analysis_date": report_date,
                    "report_reference": report_reference,
                    "report_uri": analysis_report.get("report_uri"),
                    **({"document_integrity": report_integrity} if report_integrity is not None else {}),
                },
                "supplier": sample.get("supplier"),
                "lot_id": sample.get("lot_id"),
                "nutrient_analyses": dict(analyses),
                "quality_indicators": quality["indicators"],
                "quality_indicator_warnings": quality["warnings"],
            })
        price_as_of = item.get("price_as_of")
        if not isinstance(price_as_of, str):
            raise IngredientCatalogError(f"{ingredient_id}.price_as_of must be an ISO date.")
        try:
            date.fromisoformat(price_as_of)
        except ValueError as exc:
            raise IngredientCatalogError(f"{ingredient_id}.price_as_of must be an ISO date.") from exc
        price_source = item.get("price_source")
        if not isinstance(price_source, Mapping):
            raise IngredientCatalogError(f"{ingredient_id}.price_source must identify the price source.")
        for field in ("provider", "reference", "retrieved_at"):
            if not isinstance(price_source.get(field), str) or not price_source[field].strip():
                raise IngredientCatalogError(f"{ingredient_id}.price_source.{field} is required.")
        price_history = item.get("price_history")
        selected_price_id = item.get("selected_price_id")
        clean_price_history = []
        if price_history is not None:
            if not isinstance(price_history, list) or not price_history:
                raise IngredientCatalogError(f"{ingredient_id}.price_history must be a non-empty list when supplied.")
            if not isinstance(selected_price_id, str) or not selected_price_id.strip():
                raise IngredientCatalogError(f"{ingredient_id}.selected_price_id is required when price_history is supplied.")
            quote_ids: set[str] = set()
            selected_quote = None
            for quote_index, quote in enumerate(price_history):
                label = f"{ingredient_id}.price_history[{quote_index}]"
                if not isinstance(quote, Mapping):
                    raise IngredientCatalogError(f"{label} must be an object.")
                quote_id = quote.get("quote_id")
                if not isinstance(quote_id, str) or not quote_id.strip() or quote_id in quote_ids:
                    raise IngredientCatalogError(f"{label}.quote_id must be non-empty and unique.")
                quote_ids.add(quote_id)
                quote_price = _finite(quote.get("price_per_kg"), f"{label}.price_per_kg")
                if quote_price < 0:
                    raise IngredientCatalogError(f"{label}.price_per_kg cannot be negative.")
                quote_currency = quote.get("price_currency")
                if not isinstance(quote_currency, str) or len(quote_currency) != 3 or not quote_currency.isalpha():
                    raise IngredientCatalogError(f"{label}.price_currency must be a 3-letter currency code.")
                quote_date = quote.get("price_as_of")
                if not isinstance(quote_date, str):
                    raise IngredientCatalogError(f"{label}.price_as_of must be an ISO date.")
                try:
                    date.fromisoformat(quote_date)
                except ValueError as exc:
                    raise IngredientCatalogError(f"{label}.price_as_of must be an ISO date.") from exc
                quote_source = quote.get("price_source")
                if not isinstance(quote_source, Mapping):
                    raise IngredientCatalogError(f"{label}.price_source must identify the price source.")
                for field in ("provider", "reference", "retrieved_at"):
                    if not isinstance(quote_source.get(field), str) or not quote_source[field].strip():
                        raise IngredientCatalogError(f"{label}.price_source.{field} is required.")
                clean_quote = {
                    "quote_id": quote_id,
                    "price_per_kg": quote_price,
                    "price_currency": quote_currency.upper(),
                    "price_as_of": quote_date,
                    "price_source": dict(quote_source),
                }
                clean_price_history.append(clean_quote)
                if quote_id == selected_price_id:
                    selected_quote = clean_quote
            if selected_quote is None:
                raise IngredientCatalogError(f"{ingredient_id}.selected_price_id does not match any price_history quote_id.")
            if (
                selected_quote["price_per_kg"] != price
                or selected_quote["price_currency"] != currency.upper()
                or selected_quote["price_as_of"] != price_as_of
                or selected_quote["price_source"] != dict(price_source)
            ):
                raise IngredientCatalogError(
                    f"{ingredient_id} active price fields must exactly match selected_price_id '{selected_price_id}'."
                )
        elif selected_price_id is not None:
            raise IngredientCatalogError(f"{ingredient_id}.selected_price_id requires price_history.")
        clean_ingredient = {
            "ingredient_id": ingredient_id,
            "name": name,
            "ingredient_class": ingredient_class,
            "price_per_kg": price,
            "price_currency": currency.upper(),
            "price_as_of": price_as_of,
            "price_source": dict(price_source),
            "min_kg": lower,
            "max_kg": upper,
            "samples": clean_samples,
        }
        if price_history is not None:
            clean_ingredient["selected_price_id"] = selected_price_id
            clean_ingredient["price_history"] = clean_price_history
        clean.append(clean_ingredient)
    return {"schema_version": 1, "ingredients": clean}


def build_selected_ingredient_matrix(
    catalog: Any,
    sample_selection: Mapping[str, str],
    requirements: Mapping[str, Mapping[str, Any]],
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """Build a validated LP-ready matrix using explicit sample IDs per ingredient.

    The caller must choose one analytical sample for every ingredient. No
    implicit latest-sample choice, nutrient imputation, or moisture conversion
    is performed.
    """
    clean_catalog = validate_catalog(catalog)
    if not isinstance(sample_selection, Mapping):
        raise IngredientCatalogError("sample_selection must map ingredient_id to sample_id.")
    records = {item["ingredient_id"]: item for item in clean_catalog["ingredients"]}
    if set(sample_selection) != set(records):
        missing = sorted(set(records) - set(sample_selection))
        extra = sorted(set(sample_selection) - set(records))
        raise IngredientCatalogError(
            f"sample_selection must select exactly one sample per ingredient (missing={missing}, extra={extra})."
        )
    currencies = {item["price_currency"] for item in records.values()}
    if len(currencies) != 1:
        raise IngredientCatalogError("All ingredient prices must use the same currency before optimization.")
    selected_rows = []
    sample_metadata = {}
    for ingredient_id, item in records.items():
        sample_id = sample_selection[ingredient_id]
        if not isinstance(sample_id, str):
            raise IngredientCatalogError(f"{ingredient_id} sample_id selection must be a string.")
        samples = {sample["sample_id"]: sample for sample in item["samples"]}
        if sample_id not in samples:
            raise IngredientCatalogError(f"Unknown sample_id '{sample_id}' for ingredient '{ingredient_id}'.")
        sample = samples[sample_id]
        selected_rows.append({
            "name": item["name"],
            "price_per_kg": item["price_per_kg"],
            "min_kg": item["min_kg"],
            "max_kg": item["max_kg"],
            "nutrient_analyses": sample["nutrient_analyses"],
        })
        sample_metadata[ingredient_id] = {
            "sample_id": sample_id,
            "ingredient_class": item["ingredient_class"],
            "sampled_at": sample["sampled_at"],
            "moisture_fraction": sample["moisture_fraction"],
            "laboratory": sample["laboratory"],
            "analysis_report": sample["analysis_report"],
            "quality_indicators": sample["quality_indicators"],
            "quality_indicator_warnings": sample["quality_indicator_warnings"],
            "supplier": sample["supplier"],
            "lot_id": sample["lot_id"],
            "price_currency": item["price_currency"],
            "price_as_of": item["price_as_of"],
            "price_source": item["price_source"],
        }
        if item.get("price_history"):
            sample_metadata[ingredient_id]["selected_price_id"] = item["selected_price_id"]
            sample_metadata[ingredient_id]["price_history"] = item["price_history"]
    try:
        matrix = validate_ingredient_matrix(selected_rows, requirements)
    except IngredientMatrixError as exc:
        raise IngredientCatalogError(f"Selected ingredient analyses are incompatible: {exc}") from exc
    return matrix, sample_metadata
