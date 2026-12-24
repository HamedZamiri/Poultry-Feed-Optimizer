"""Cross-check ingredient catalogue samples against received-lot dossiers.

This is an opt-in traceability gate. It does not certify safety, activate legal
limits, approve receipt/release, or change the formulation nutrient matrix.
"""
from __future__ import annotations

from typing import Any, Mapping

from src.ingredient_catalog import IngredientCatalogError, validate_catalog
from src.ingredient_lot import IngredientLotError, validate_ingredient_lot_dossier


class CatalogLotLinkError(ValueError):
    """Raised when a catalogue sample cannot be linked to its exact lot dossier."""


def _supplier_identity(value: Any, label: str) -> tuple[str | None, str]:
    if isinstance(value, str) and value.strip():
        return None, value.strip()
    if isinstance(value, Mapping):
        supplier_id = value.get("supplier_id")
        name = value.get("name")
        if supplier_id is not None and (not isinstance(supplier_id, str) or not supplier_id.strip()):
            raise CatalogLotLinkError(f"{label}.supplier_id must be a non-empty string when supplied.")
        if not isinstance(name, str) or not name.strip():
            raise CatalogLotLinkError(f"{label}.name is required.")
        return supplier_id.strip() if supplier_id else None, name.strip()
    raise CatalogLotLinkError(f"{label} must identify the supplier by name or supplier_id and name.")


def validate_catalog_lot_links(catalog: Any, dossiers: Any) -> dict[str, Any]:
    """Validate all supplied dossiers and link each to one exact catalogue sample.

    Dossiers are required to identify the same ingredient, class, lot, supplier,
    sample and laboratory report as the catalogue sample. Dossiers may not be
    duplicated or point to the same catalogue sample. Every supplied dossier
    must resolve to a catalogue sample; unrelated/orphan dossiers are rejected.
    """
    try:
        clean_catalog = validate_catalog(catalog)
    except IngredientCatalogError as exc:
        raise CatalogLotLinkError(f"Invalid ingredient catalogue: {exc}") from exc
    if not isinstance(dossiers, list) or not dossiers:
        raise CatalogLotLinkError("dossiers must be a non-empty list.")

    ingredients = {item["ingredient_id"]: item for item in clean_catalog["ingredients"]}
    linked_samples: set[tuple[str, str]] = set()
    linked_lots: set[tuple[str, str]] = set()
    reports = []

    for index, raw_dossier in enumerate(dossiers):
        try:
            dossier = validate_ingredient_lot_dossier(raw_dossier)
        except IngredientLotError as exc:
            raise CatalogLotLinkError(f"dossiers[{index}] is invalid: {exc}") from exc

        ingredient_id = dossier["ingredient_id"]
        ingredient = ingredients.get(ingredient_id)
        if ingredient is None:
            raise CatalogLotLinkError(
                f"dossiers[{index}] references unknown ingredient_id '{ingredient_id}'."
            )
        if dossier["ingredient_class"] != ingredient["ingredient_class"]:
            raise CatalogLotLinkError(
                f"{ingredient_id}: dossier ingredient_class does not match catalogue."
            )
        samples = {sample["sample_id"]: sample for sample in ingredient["samples"]}
        sample_id = dossier["sample"]["sample_id"]
        sample = samples.get(sample_id)
        if sample is None:
            raise CatalogLotLinkError(
                f"{ingredient_id}: dossier sample_id '{sample_id}' is not present in the catalogue."
            )

        if sample["sampled_at"] != dossier["sample"]["sampled_at"]:
            raise CatalogLotLinkError(f"{ingredient_id}/{sample_id}: sampled_at does not match dossier.")
        if not isinstance(sample.get("lot_id"), str) or not sample["lot_id"].strip():
            raise CatalogLotLinkError(f"{ingredient_id}/{sample_id}: catalogue sample lot_id is required.")
        if sample["lot_id"] != dossier["lot_id"]:
            raise CatalogLotLinkError(f"{ingredient_id}/{sample_id}: lot_id does not match dossier.")

        catalog_supplier_id, catalog_supplier_name = _supplier_identity(
            sample.get("supplier"), f"{ingredient_id}/{sample_id}"
        )
        dossier_supplier = dossier["supplier"]
        if catalog_supplier_id is not None and catalog_supplier_id != dossier_supplier["supplier_id"]:
            raise CatalogLotLinkError(f"{ingredient_id}/{sample_id}: supplier_id does not match dossier.")
        if catalog_supplier_name.casefold() != dossier_supplier["name"].casefold():
            raise CatalogLotLinkError(f"{ingredient_id}/{sample_id}: supplier name does not match dossier.")

        catalog_report = sample["analysis_report"]
        lot_report = dossier["laboratory_report"]
        for field in ("report_id", "analysis_date", "report_reference"):
            dossier_field = "report_date" if field == "analysis_date" else field
            if catalog_report[field] != lot_report[dossier_field]:
                raise CatalogLotLinkError(
                    f"{ingredient_id}/{sample_id}: laboratory report {field} does not match dossier."
                )
        if sample["laboratory"].casefold() != lot_report["lab_name"].casefold():
            raise CatalogLotLinkError(f"{ingredient_id}/{sample_id}: laboratory name does not match dossier.")
        if catalog_report.get("report_uri") and lot_report.get("report_uri"):
            if catalog_report["report_uri"] != lot_report["report_uri"]:
                raise CatalogLotLinkError(f"{ingredient_id}/{sample_id}: report URI does not match dossier.")

        catalog_integrity = catalog_report.get("document_integrity")
        dossier_integrity = lot_report.get("document_integrity")
        if catalog_integrity is not None and dossier_integrity is not None:
            if (
                catalog_integrity["sha256"] != dossier_integrity["sha256"]
                or catalog_integrity["byte_size"] != dossier_integrity["byte_size"]
            ):
                raise CatalogLotLinkError(
                    f"{ingredient_id}/{sample_id}: laboratory report file fingerprint does not match dossier."
                )
            fingerprint_status = "both_recorded_and_match"
        elif catalog_integrity is not None:
            fingerprint_status = "catalogue_only"
        elif dossier_integrity is not None:
            fingerprint_status = "dossier_only"
        else:
            fingerprint_status = "not_recorded"

        catalog_indicators = {
            item["metric_id"]: item for item in sample.get("quality_indicators", [])
        }
        dossier_indicators = {
            item["metric_id"]: item for item in dossier["results"]
        }
        comparable_fields = (
            "value", "unit", "analysis_method", "result_type", "tested_at", "report_id"
        )
        for metric_id in sorted(catalog_indicators.keys() & dossier_indicators.keys()):
            catalog_indicator = catalog_indicators[metric_id]
            dossier_indicator = dossier_indicators[metric_id]
            mismatched_fields = [
                field for field in comparable_fields
                if catalog_indicator.get(field) != dossier_indicator.get(field)
            ]
            if mismatched_fields:
                raise CatalogLotLinkError(
                    f"{ingredient_id}/{sample_id}: quality indicator '{metric_id}' differs between "
                    f"catalogue and lot dossier ({', '.join(mismatched_fields)})."
                )
        matched_indicator_ids = sorted(catalog_indicators.keys() & dossier_indicators.keys())
        dossier_only_indicator_ids = sorted(dossier_indicators.keys() - catalog_indicators.keys())
        catalogue_only_indicator_ids = sorted(catalog_indicators.keys() - dossier_indicators.keys())

        sample_key = (ingredient_id, sample_id)
        lot_key = (ingredient_id, dossier["lot_id"])
        if sample_key in linked_samples:
            raise CatalogLotLinkError(f"Duplicate dossier for catalogue sample '{ingredient_id}/{sample_id}'.")
        if lot_key in linked_lots:
            raise CatalogLotLinkError(f"Duplicate dossier for ingredient lot '{ingredient_id}/{dossier['lot_id']}'.")
        linked_samples.add(sample_key)
        linked_lots.add(lot_key)
        reports.append({
            "ingredient_id": ingredient_id,
            "ingredient_name": ingredient["name"],
            "ingredient_class": ingredient["ingredient_class"],
            "sample_id": sample_id,
            "lot_id": dossier["lot_id"],
            "supplier_id": dossier_supplier["supplier_id"],
            "supplier_name": dossier_supplier["name"],
            "report_id": lot_report["report_id"],
            "report_date": lot_report["report_date"],
            "document_fingerprint_cross_record_status": fingerprint_status,
            "quality_indicator_alignment": {
                "matched_metric_ids": matched_indicator_ids,
                "dossier_only_metric_ids": dossier_only_indicator_ids,
                "catalogue_only_metric_ids": catalogue_only_indicator_ids,
                "overlapping_values_match": True,
            },
            "link_status": "identity_and_provenance_matched",
            "dossier_review_status": dossier["review_status"],
            "safety_status": "not_assessed",
        })

    return {
        "schema_version": 1,
        "review_status": "all_supplied_dossiers_linked",
        "linked_dossier_count": len(reports),
        "links": reports,
        "unlinked_catalog_samples": [
            {"ingredient_id": ingredient["ingredient_id"], "sample_id": sample["sample_id"]}
            for ingredient in clean_catalog["ingredients"]
            for sample in ingredient["samples"]
            if (ingredient["ingredient_id"], sample["sample_id"]) not in linked_samples
        ],
        "notice": (
            "Identity and provenance matching only. Unlinked catalogue samples are not thereby invalid, "
            "safe, compliant, or approved. This report does not modify optimizer inputs or release a lot."
        ),
    }
