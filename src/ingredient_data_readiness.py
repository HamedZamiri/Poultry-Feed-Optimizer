"""Non-invasive readiness assessment for ingredient-data intake worksheets.

This report identifies missing evidence without generating or inferring any values.
It is a data-collection aid, not an operational approval or feed-safety assessment.
"""
from __future__ import annotations

from datetime import date
import math
import numbers
from typing import Any, Mapping

from src.ingredient_catalog import validate_catalog


class IngredientDataReadinessError(ValueError):
    """Raised when an intake worksheet cannot be assessed."""


def _present(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (Mapping, list, tuple, set)):
        return bool(value)
    return True


def _number(value: Any, *, minimum: float | None = None, maximum: float | None = None) -> bool:
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        return False
    result = float(value)
    return (
        math.isfinite(result)
        and (minimum is None or result >= minimum)
        and (maximum is None or result <= maximum)
    )


def _iso_date(value: Any) -> bool:
    if not isinstance(value, str):
        return False
    try:
        date.fromisoformat(value)
        return True
    except ValueError:
        return False


def _missing(record: Any, fields: tuple[str, ...], prefix: str) -> list[str]:
    if not isinstance(record, Mapping):
        return [f"{prefix} (object missing or invalid)"]
    return [f"{prefix}.{field}" for field in fields if not _present(record.get(field))]


def _assess_analysis(analysis: Any, path: str, sample_report_id: str | None = None) -> tuple[list[str], str | None]:
    required = (
        "value", "analysis_method", "result_type", "unit", "basis",
        "analytical_form", "digestibility_method", "energy_system", "source",
    )
    missing = _missing(
        analysis,
        ("value", "analysis_method", "result_type", "unit", "basis", "analytical_form", "source"),
        path,
    )
    if not isinstance(analysis, Mapping):
        return missing, None
    # These schema-required fields are explicitly nullable; null means
    # "not applicable/not supplied", while an omitted key is incomplete.
    for nullable_field in ("digestibility_method", "energy_system"):
        if nullable_field not in analysis:
            missing.append(f"{path}.{nullable_field}")
    if not _number(analysis.get("value"), minimum=0):
        missing.append(f"{path}.value (finite non-negative number required)")
    if analysis.get("result_type") not in {"measured", "predicted", "calculated"}:
        missing.append(f"{path}.result_type (measured, predicted, or calculated required)")
    if analysis.get("basis") not in {"as_fed", "dry_matter"}:
        missing.append(f"{path}.basis (as_fed or dry_matter required)")
    if not isinstance(analysis.get("source"), Mapping):
        missing.append(f"{path}.source (provenance object required)")
    else:
        missing.extend(_missing(
            analysis["source"],
            ("publisher", "document_title", "edition", "page_or_table", "url", "retrieved_date"),
            f"{path}.source",
        ))
    result_type = analysis.get("result_type")
    if result_type == "measured" and analysis.get("laboratory_report_id") != sample_report_id:
        missing.append(
            f"{path}.laboratory_report_id (must match sample analysis_report.report_id for measured results)"
        )
    return missing, result_type if result_type in {"measured", "predicted", "calculated"} else None


def _assess_sample(sample: Any, ingredient_index: int, sample_index: int) -> dict[str, Any]:
    prefix = f"ingredients[{ingredient_index}].samples[{sample_index}]"
    missing: list[str] = []
    if not isinstance(sample, Mapping):
        return {
            "sample_index": sample_index,
            "status": "incomplete",
            "missing_fields": [prefix + " (sample object missing or invalid)"],
            "nutrient_analysis_count": 0,
            "measured_nutrient_count": 0,
            "predicted_nutrient_count": 0,
            "calculated_nutrient_count": 0,
            "invalid_nutrient_count": 0,
            "quality_indicator_count": 0,
            "quality_indicator_status": "not_assessed",
        }

    for field in ("sample_id", "sampled_at", "moisture_fraction", "laboratory"):
        if not _present(sample.get(field)):
            missing.append(f"{prefix}.{field}")
    if _present(sample.get("sampled_at")) and not _iso_date(sample.get("sampled_at")):
        missing.append(f"{prefix}.sampled_at (ISO date required)")
    if not _number(sample.get("moisture_fraction"), minimum=0) or (
        _number(sample.get("moisture_fraction")) and sample["moisture_fraction"] >= 1
    ):
        missing.append(f"{prefix}.moisture_fraction (number in [0, 1) required)")

    report = sample.get("analysis_report")
    missing.extend(_missing(report, ("report_id", "analysis_date", "report_reference"), f"{prefix}.analysis_report"))
    if isinstance(report, Mapping) and _present(report.get("analysis_date")) and not _iso_date(report.get("analysis_date")):
        missing.append(f"{prefix}.analysis_report.analysis_date (ISO date required)")

    analyses = sample.get("nutrient_analyses")
    counts = {"measured": 0, "predicted": 0, "calculated": 0}
    invalid_count = 0
    if not isinstance(analyses, Mapping) or not analyses:
        missing.append(f"{prefix}.nutrient_analyses (at least one nutrient analysis required)")
    else:
        for nutrient_id, analysis in analyses.items():
            analysis_missing, result_type = _assess_analysis(
                analysis,
                f"{prefix}.nutrient_analyses.{nutrient_id}",
                report.get("report_id") if isinstance(report, Mapping) else None,
            )
            if analysis_missing:
                missing.extend(analysis_missing)
                invalid_count += 1
            elif result_type is not None:
                counts[result_type] += 1

    indicators = sample.get("quality_indicators", [])
    if indicators is None:
        indicators = []
    indicator_count = len(indicators) if isinstance(indicators, list) else 0
    if not isinstance(indicators, list):
        missing.append(f"{prefix}.quality_indicators (array required when supplied)")
    indicator_status = "recorded_for_review" if indicator_count else "not_assessed"
    fingerprint = report.get("document_integrity") if isinstance(report, Mapping) else None

    return {
        "sample_index": sample_index,
        "sample_id": sample.get("sample_id"),
        "lot_id": sample.get("lot_id"),
        "status": "incomplete" if missing else "structurally_populated",
        "missing_fields": missing,
        "nutrient_analysis_count": len(analyses) if isinstance(analyses, Mapping) else 0,
        "measured_nutrient_count": counts["measured"],
        "predicted_nutrient_count": counts["predicted"],
        "calculated_nutrient_count": counts["calculated"],
        "invalid_nutrient_count": invalid_count,
        "quality_indicator_count": indicator_count,
        "quality_indicator_status": indicator_status,
        "operational_traceability_missing": [
            field for field in ("supplier", "lot_id") if not _present(sample.get(field))
        ],
        "laboratory_report_fingerprint_status": (
            "recorded_pending_file_verification" if _present(fingerprint) else "not_recorded"
        ),
    }


def build_ingredient_data_readiness_report(raw: Any) -> dict[str, Any]:
    """Assess worksheet completeness and report missing evidence without mutation."""
    if not isinstance(raw, Mapping):
        raise IngredientDataReadinessError("Intake worksheet root must be a JSON object.")
    if raw.get("schema_version_target") != 1:
        raise IngredientDataReadinessError("Intake worksheet schema_version_target must be 1.")
    ingredients = raw.get("ingredients")
    if not isinstance(ingredients, list) or not ingredients:
        raise IngredientDataReadinessError("Intake worksheet must contain a non-empty ingredients array.")

    ingredient_reports: list[dict[str, Any]] = []
    all_required_complete = True
    for index, ingredient in enumerate(ingredients):
        prefix = f"ingredients[{index}]"
        missing: list[str] = []
        if not isinstance(ingredient, Mapping):
            ingredient_reports.append({
                "ingredient_index": index,
                "status": "incomplete",
                "missing_fields": [prefix + " (ingredient object missing or invalid)"],
                "samples": [],
                "operational_traceability_status": "not_assessable",
            })
            all_required_complete = False
            continue

        for field in ("ingredient_id", "name", "price_per_kg", "price_currency", "price_as_of"):
            if not _present(ingredient.get(field)):
                missing.append(f"{prefix}.{field}")
        if not _number(ingredient.get("price_per_kg"), minimum=0):
            missing.append(f"{prefix}.price_per_kg (finite non-negative number required)")
        currency = ingredient.get("price_currency")
        if not isinstance(currency, str) or len(currency) != 3 or not currency.isalpha():
            missing.append(f"{prefix}.price_currency (three-letter alphabetic code required)")
        if _present(ingredient.get("price_as_of")) and not _iso_date(ingredient.get("price_as_of")):
            missing.append(f"{prefix}.price_as_of (ISO date required)")
        missing.extend(_missing(
            ingredient.get("price_source"),
            ("provider", "reference", "retrieved_at"),
            f"{prefix}.price_source",
        ))

        bounds = ingredient.get("inclusion_bounds_kg")
        if not isinstance(bounds, Mapping):
            missing.append(f"{prefix}.inclusion_bounds_kg (object required)")
        else:
            for field in ("min", "max"):
                if field not in bounds:
                    missing.append(f"{prefix}.inclusion_bounds_kg.{field}")
            if not _number(bounds.get("min"), minimum=0):
                missing.append(f"{prefix}.inclusion_bounds_kg.min (finite non-negative number required)")
            upper = bounds.get("max")
            if upper is not None and not _number(upper, minimum=0):
                missing.append(f"{prefix}.inclusion_bounds_kg.max (non-negative number or explicit null required)")
            if _number(bounds.get("min"), minimum=0) and _number(upper, minimum=0) and upper < bounds["min"]:
                missing.append(f"{prefix}.inclusion_bounds_kg (max must be greater than or equal to min)")

        samples = ingredient.get("samples")
        sample_reports: list[dict[str, Any]] = []
        if not isinstance(samples, list) or not samples:
            missing.append(f"{prefix}.samples (at least one sample required)")
        else:
            for sample_index, sample in enumerate(samples):
                sample_report = _assess_sample(sample, index, sample_index)
                sample_reports.append(sample_report)
                missing.extend(sample_report["missing_fields"])

        # These fields are optional in the catalogue schema but are needed for
        # exact physical-lot traceability in the controlled operational workflow.
        traceability_missing = [
            {"sample_index": sample_report["sample_index"], "missing_fields": sample_report["operational_traceability_missing"]}
            for sample_report in sample_reports
            if sample_report.get("operational_traceability_missing")
        ]
        status = "incomplete" if missing else "complete_for_catalogue_validation"
        if missing:
            all_required_complete = False
        ingredient_reports.append({
            "ingredient_index": index,
            "ingredient_id": ingredient.get("ingredient_id"),
            "name": ingredient.get("name"),
            "status": status,
            "missing_fields": missing,
            "sample_count": len(samples) if isinstance(samples, list) else 0,
            "samples": sample_reports,
            "operational_traceability_status": (
                "missing_supplier_or_lot_identity" if traceability_missing else "supplier_and_lot_recorded"
            ),
            "operational_traceability_missing": traceability_missing,
            "notes": [
                "Supplier and lot identifiers are optional in the catalogue schema but required for exact operational lot traceability.",
                "A populated nutrient analysis is not automatically measured; inspect result_type and its original report.",
                "Quality-indicator panel adequacy is not determined here; it requires ingredient-specific QA review.",
            ],
        })

    candidate = {"schema_version": 1, "ingredients": ingredients}
    catalogue_validation = {"status": "not_attempted", "detail": None}
    if all_required_complete:
        try:
            validate_catalog(candidate)
            catalogue_validation = {
                "status": "passed",
                "detail": "The worksheet passed the current catalogue validator. This does not establish operational readiness or feed suitability.",
            }
        except (ValueError, TypeError, KeyError) as exc:
            catalogue_validation = {
                "status": "failed",
                "detail": str(exc),
            }

    complete_count = sum(item.get("status") == "complete_for_catalogue_validation" for item in ingredient_reports)
    incomplete_count = len(ingredient_reports) - complete_count
    return {
        "schema_version": 1,
        "report_type": "ingredient_data_intake_readiness",
        "assessment_scope": "worksheet_completeness_only",
        "overall_status": (
            "catalogue_validation_passed" if catalogue_validation["status"] == "passed"
            else "incomplete" if incomplete_count
            else "catalogue_validation_failed"
        ),
        "summary": {
            "ingredient_count": len(ingredient_reports),
            "complete_ingredient_count": complete_count,
            "incomplete_ingredient_count": incomplete_count,
            "catalogue_validation_status": catalogue_validation["status"],
        },
        "catalogue_validation": catalogue_validation,
        "ingredients": ingredient_reports,
        "not_assessed": [
            "Whether the laboratory, supplier, quotation or document is authentic.",
            "Whether the measured values are scientifically accurate or representative.",
            "Whether the selected nutrient panel covers the chosen broiler or layer phase requirements.",
            "Whether quality-indicator panels are adequate or results are acceptable.",
            "Current applicable Iranian standards, veterinary requirements, amendments and legal limits.",
            "Lot intake review, human disposition, physical inventory verification and production release.",
            "Nutritional adequacy, feed safety, manufacturability or suitability for feeding.",
        ],
        "required_external_operational_gates": [
            "Exact catalogue-sample-to-lot-dossier linkage and laboratory evidence review.",
            "Completed lot intake review and recorded human disposition.",
            "Available book inventory for the exact accepted lot and sample.",
            "Configured price and sample freshness evaluation dates and maximum ages.",
            "Verified current applicable Iranian regulatory requirements and qualified technical review.",
        ],
        "notice": (
            "This is a non-invasive data-collection report. It does not create, repair, normalize, infer or overwrite input data. "
            "Catalogue validation is a structural/semantic software check only; it is not operational approval, legal conformity, "
            "feed-safety certification or authorization to manufacture or feed."
        ),
    }
