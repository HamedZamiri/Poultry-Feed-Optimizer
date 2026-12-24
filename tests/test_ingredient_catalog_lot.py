"""Tests for exact ingredient catalogue to lot-dossier linking."""
import copy

import pytest

from src.ingredient_catalog_lot import CatalogLotLinkError, validate_catalog_lot_links
def dossier():
    return {
        "schema_version": 1,
        "jurisdiction": "IR",
        "ingredient_id": "corn",
        "ingredient_class": "cereal_grain",
        "lot_id": "CORN-LOT-2026-001",
        "supplier": {"supplier_id": "SUP-01", "name": "Example supplier", "country": "IR"},
        "receipt_date": "2026-10-01",
        "sample": {
            "sample_id": "SAMPLE-001", "sampled_at": "2026-10-02",
            "sampling_method": "Composite sampling per documented plan",
            "sampler": "Quality technician",
            "sampling_plan_reference": "SOP-SAMPLING-01",
        },
        "laboratory_report": {
            "report_id": "LAB-001", "lab_name": "Example laboratory",
            "report_date": "2026-10-06", "report_reference": "Report page 1",
            "report_uri": "https://example.org/report.pdf",
            "accreditation": {"status": "claimed", "body": "Example accreditation body"},
        },
        "results": [{
            "metric_id": "aflatoxin_b1", "value": 2.5, "unit": "ug/kg",
            "analysis_method": "Validated LC-MS/MS method", "result_type": "measured",
            "tested_at": "2026-10-05", "report_id": "LAB-001",
            "sample_id": "SAMPLE-001", "basis": "as_received",
        }],
        "chain_of_custody": [
            {"event_type": "sampled", "occurred_at": "2026-10-02T09:00:00+03:30",
             "actor": "Quality technician", "location": "Supplier warehouse", "seal_id": "SEAL-01"},
            {"event_type": "received_by_lab", "occurred_at": "2026-10-03T11:30:00+03:30",
             "actor": "Lab intake", "location": "Example laboratory", "seal_id": "SEAL-01"},
        ],
    }


def catalog():
    return {
        "schema_version": 1,
        "ingredients": [{
            "ingredient_id": "corn",
            "name": "Maize",
            "ingredient_class": "cereal_grain",
            "price_per_kg": 1.0,
            "price_currency": "IRR",
            "price_as_of": "2026-10-01",
            "price_source": {"provider": "Example", "reference": "price-list", "retrieved_at": "2026-10-01"},
            "inclusion_bounds_kg": {"min": 0, "max": 1000},
            "samples": [{
                "sample_id": "SAMPLE-001",
                "sampled_at": "2026-10-02",
                "moisture_fraction": 0.12,
                "laboratory": "Example laboratory",
                "analysis_report": {
                    "report_id": "LAB-001",
                    "analysis_date": "2026-10-06",
                    "report_reference": "Report page 1",
                    "report_uri": "https://example.org/report.pdf",
                },
                "supplier": {"supplier_id": "SUP-01", "name": "Example supplier"},
                "lot_id": "CORN-LOT-2026-001",
                "nutrient_analyses": {
                    "crude_protein": {"value": 0.08, "unit": "kg/kg", "basis": "as_fed"}
                },
            }],
        }],
    }


def test_exact_catalogue_sample_lot_supplier_and_report_link():
    report = validate_catalog_lot_links(catalog(), [dossier()])
    assert report["review_status"] == "all_supplied_dossiers_linked"
    assert report["linked_dossier_count"] == 1
    assert report["links"][0]["link_status"] == "identity_and_provenance_matched"
    assert report["links"][0]["safety_status"] == "not_assessed"
    assert report["unlinked_catalog_samples"] == []


@pytest.mark.parametrize("mutate,match", [
    (lambda c, d: d.update(ingredient_id="unknown"), "unknown ingredient_id"),
    (lambda c, d: c["ingredients"][0]["samples"][0].update(sample_id="OTHER"), "not present in the catalogue"),
    (lambda c, d: d.update(lot_id="OTHER-LOT"), "lot_id does not match"),
    (lambda c, d: d["supplier"].update(supplier_id="OTHER"), "supplier_id does not match"),
    (lambda c, d: d["supplier"].update(name="Other supplier"), "supplier name does not match"),
    (lambda c, d: c["ingredients"][0]["samples"][0]["analysis_report"].update(report_id="OTHER"), "report_id does not match"),
    (lambda c, d: d["laboratory_report"].update(report_date="2026-10-07"), "analysis_date does not match"),
    (lambda c, d: d["laboratory_report"].update(report_reference="Other report"), "report_reference does not match"),
    (lambda c, d: d["laboratory_report"].update(lab_name="Other laboratory"), "laboratory name does not match"),
    (lambda c, d: d["sample"].update(sampled_at="2026-10-03"), "sampled_at does not match"),
])
def test_identity_or_provenance_mismatch_is_a_hard_error(mutate, match):
    c, d = catalog(), dossier()
    mutate(c, d)
    with pytest.raises(CatalogLotLinkError, match=match):
        validate_catalog_lot_links(c, [d])


def test_missing_catalogue_lot_or_supplier_is_not_assumed_to_match():
    c = catalog()
    c["ingredients"][0]["samples"][0]["lot_id"] = None
    with pytest.raises(CatalogLotLinkError, match="lot_id is required"):
        validate_catalog_lot_links(c, [dossier()])
    c = catalog()
    c["ingredients"][0]["samples"][0]["supplier"] = None
    with pytest.raises(CatalogLotLinkError, match="supplier by name"):
        validate_catalog_lot_links(c, [dossier()])


def test_duplicate_dossier_for_same_sample_is_rejected():
    with pytest.raises(CatalogLotLinkError, match="Duplicate dossier for catalogue sample"):
        validate_catalog_lot_links(catalog(), [dossier(), dossier()])


def test_dossiers_must_be_nonempty_and_orphans_are_rejected():
    with pytest.raises(CatalogLotLinkError, match="non-empty list"):
        validate_catalog_lot_links(catalog(), [])
    orphan = dossier()
    orphan["ingredient_id"] = "other"
    with pytest.raises(CatalogLotLinkError, match="unknown ingredient_id"):
        validate_catalog_lot_links(catalog(), [orphan])


def test_unlinked_catalog_samples_are_reported_but_not_failed_or_certified():
    c = catalog()
    c["ingredients"][0]["samples"].append({
        **copy.deepcopy(c["ingredients"][0]["samples"][0]),
        "sample_id": "SAMPLE-002",
        "lot_id": "CORN-LOT-2026-002",
    })
    report = validate_catalog_lot_links(c, [dossier()])
    assert report["review_status"] == "all_supplied_dossiers_linked"
    assert report["unlinked_catalog_samples"] == [{"ingredient_id": "corn", "sample_id": "SAMPLE-002"}]
    assert report["links"][0]["safety_status"] == "not_assessed"


def test_string_supplier_catalog_entry_matches_by_exact_casefolded_name():
    c = catalog()
    c["ingredients"][0]["samples"][0]["supplier"] = "Example Supplier"
    report = validate_catalog_lot_links(c, [dossier()])
    assert report["linked_dossier_count"] == 1



def test_catalogue_and_dossier_quality_indicator_overlap_must_match():
    c, d = catalog(), dossier()
    d_result = d["results"][0]
    c["ingredients"][0]["samples"][0]["quality_indicators"] = [{
        key: d_result[key]
        for key in ("metric_id", "value", "unit", "analysis_method", "result_type", "tested_at", "report_id")
    }]
    report = validate_catalog_lot_links(c, [d])
    alignment = report["links"][0]["quality_indicator_alignment"]
    assert alignment["matched_metric_ids"] == ["aflatoxin_b1"]
    assert alignment["overlapping_values_match"] is True

    c["ingredients"][0]["samples"][0]["quality_indicators"][0]["value"] = 9.9
    with pytest.raises(CatalogLotLinkError, match="quality indicator 'aflatoxin_b1' differs"):
        validate_catalog_lot_links(c, [d])


def test_catalogue_and_dossier_quality_indicator_partial_coverage_is_explicit():
    c, d = catalog(), dossier()
    report = validate_catalog_lot_links(c, [d])
    alignment = report["links"][0]["quality_indicator_alignment"]
    assert alignment["dossier_only_metric_ids"] == ["aflatoxin_b1"]
    assert alignment["catalogue_only_metric_ids"] == []
    assert alignment["matched_metric_ids"] == []


def test_catalogue_and_dossier_report_fingerprints_must_match_when_both_recorded():
    c, d = catalog(), dossier()
    fingerprint = {
        "sha256": "b" * 64,
        "byte_size": 2048,
        "original_filename": "LAB-001.pdf",
        "captured_at": "2026-10-07T10:00:00+03:30",
        "captured_by": "QA reviewer",
    }
    c["ingredients"][0]["samples"][0]["analysis_report"]["document_integrity"] = copy.deepcopy(fingerprint)
    d["laboratory_report"]["document_integrity"] = copy.deepcopy(fingerprint)
    report = validate_catalog_lot_links(c, [d])
    assert report["links"][0]["document_fingerprint_cross_record_status"] == "both_recorded_and_match"

    d["laboratory_report"]["document_integrity"]["sha256"] = "c" * 64
    with pytest.raises(CatalogLotLinkError, match="file fingerprint does not match"):
        validate_catalog_lot_links(c, [d])


def test_report_fingerprint_presence_is_not_misreported_as_verified():
    c, d = catalog(), dossier()
    d["laboratory_report"]["document_integrity"] = {
        "sha256": "b" * 64,
        "byte_size": 2048,
        "original_filename": "LAB-001.pdf",
        "captured_at": "2026-10-07T10:00:00+03:30",
        "captured_by": "QA reviewer",
    }
    report = validate_catalog_lot_links(c, [d])
    assert report["links"][0]["document_fingerprint_cross_record_status"] == "dossier_only"
    assert "verified" not in report["links"][0]["document_fingerprint_cross_record_status"]
