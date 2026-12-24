"""Tests for non-invasive ingredient intake readiness reporting."""
import json

import pytest

from src.ingredient_data_intake_cli import main as convert_main
from src.ingredient_data_readiness import (
    IngredientDataReadinessError,
    build_ingredient_data_readiness_report,
)
from src.ingredient_data_readiness_cli import main


SOURCE = {
    "publisher": "Example laboratory",
    "document_title": "Example certificate",
    "edition": "2026",
    "page_or_table": "Results",
    "url": "https://example.org/certificate.pdf",
    "retrieved_date": "2026-12-24",
}


def complete_worksheet():
    return {
        "schema_version_target": 1,
        "ingredients": [{
            "ingredient_id": "corn",
            "name": "Corn",
            "ingredient_class": "cereal",
            "price_per_kg": 100,
            "price_currency": "IRR",
            "price_as_of": "2026-12-24",
            "price_source": {"provider": "Supplier", "reference": "Quote", "retrieved_at": "2026-12-24"},
            "inclusion_bounds_kg": {"min": 0, "max": 100},
            "samples": [{
                "sample_id": "S-1",
                "sampled_at": "2026-12-23",
                "moisture_fraction": 0.12,
                "laboratory": "Lab",
                "analysis_report": {
                    "report_id": "R-1",
                    "analysis_date": "2026-12-24",
                    "report_reference": "Certificate",
                },
                "supplier": "Supplier",
                "lot_id": "LOT-1",
                "nutrient_analyses": {
                    "crude_protein": {
                        "value": 8.5,
                        "analysis_method": "Kjeldahl",
                        "result_type": "measured",
                        "laboratory_report_id": "R-1",
                        "unit": "%",
                        "basis": "as_fed",
                        "analytical_form": "total",
                        "digestibility_method": None,
                        "energy_system": None,
                        "source": SOURCE,
                    }
                },
                "quality_indicators": [],
            }],
        }],
    }


def test_complete_worksheet_passes_catalogue_validator_but_not_operational_gate():
    report = build_ingredient_data_readiness_report(complete_worksheet())
    assert report["overall_status"] == "catalogue_validation_passed"
    assert report["summary"]["complete_ingredient_count"] == 1
    assert report["ingredients"][0]["samples"][0]["measured_nutrient_count"] == 1
    assert report["ingredients"][0]["samples"][0]["quality_indicator_status"] == "not_assessed"
    assert "Current applicable Iranian standards" in report["not_assessed"][4]
    assert report["required_external_operational_gates"]


def test_blank_template_is_reported_without_mutating_or_filling_values():
    raw = {
        "schema_version_target": 1,
        "ingredients": [{
            "ingredient_id": "corn",
            "name": "Corn",
            "price_per_kg": None,
            "price_currency": None,
            "price_as_of": None,
            "price_source": {"provider": None, "reference": None, "retrieved_at": None},
            "inclusion_bounds_kg": {"min": None, "max": None},
            "samples": [{
                "sample_id": None,
                "sampled_at": None,
                "moisture_fraction": None,
                "laboratory": None,
                "analysis_report": {"report_id": None, "analysis_date": None, "report_reference": None},
                "nutrient_analyses": {},
            }],
        }],
    }
    before = json.dumps(raw, sort_keys=True)
    report = build_ingredient_data_readiness_report(raw)
    assert report["overall_status"] == "incomplete"
    assert report["summary"]["incomplete_ingredient_count"] == 1
    assert "ingredients[0].price_per_kg" in report["ingredients"][0]["missing_fields"]
    assert json.dumps(raw, sort_keys=True) == before


def test_predicted_and_calculated_values_are_not_counted_as_measured():
    raw = complete_worksheet()
    analysis = raw["ingredients"][0]["samples"][0]["nutrient_analyses"]["crude_protein"]
    analysis["result_type"] = "predicted"
    report = build_ingredient_data_readiness_report(raw)
    sample = report["ingredients"][0]["samples"][0]
    assert sample["predicted_nutrient_count"] == 1
    assert sample["measured_nutrient_count"] == 0


def test_missing_supplier_and_lot_are_visible_as_operational_traceability_gap():
    raw = complete_worksheet()
    sample = raw["ingredients"][0]["samples"][0]
    sample["supplier"] = None
    sample["lot_id"] = None
    report = build_ingredient_data_readiness_report(raw)
    assert report["ingredients"][0]["status"] == "complete_for_catalogue_validation"
    assert report["ingredients"][0]["operational_traceability_missing"] == [
        {"sample_index": 0, "missing_fields": ["supplier", "lot_id"]}
    ]



def test_operational_traceability_checks_every_sample_not_only_the_first():
    raw = complete_worksheet()
    second = json.loads(json.dumps(raw["ingredients"][0]["samples"][0]))
    second["sample_id"] = "S-2"
    second["lot_id"] = None
    raw["ingredients"][0]["samples"].append(second)
    report = build_ingredient_data_readiness_report(raw)
    assert report["ingredients"][0]["operational_traceability_status"] == "missing_supplier_or_lot_identity"
    assert report["ingredients"][0]["operational_traceability_missing"] == [
        {"sample_index": 1, "missing_fields": ["lot_id"]}
    ]


def test_template_uses_registered_quality_indicator_classes():
    from pathlib import Path
    from src.ingredient_quality import load_quality_indicator_registry

    template = json.loads(
        (Path(__file__).resolve().parents[1] / "examples" / "ingredient-data-intake.template.json")
        .read_text(encoding="utf-8")
    )
    supported = {
        ingredient_class
        for indicator in load_quality_indicator_registry()["indicators"]
        for ingredient_class in indicator["applicable_ingredient_classes"]
    }
    assert all(item["ingredient_class"] in supported for item in template["ingredients"])

def test_catalogue_semantic_failure_is_reported_separately_from_field_completeness():
    raw = complete_worksheet()
    raw["ingredients"][0]["samples"][0]["quality_indicators"] = [{
        "metric_id": "unregistered_metric",
        "value": 1,
        "unit": "unknown",
        "analysis_method": "documented method",
        "result_type": "measured",
        "tested_at": "2026-12-24",
        "report_id": "R-1",
    }]
    report = build_ingredient_data_readiness_report(raw)
    assert report["overall_status"] == "catalogue_validation_failed"
    assert report["catalogue_validation"]["status"] == "failed"


def test_invalid_root_is_rejected():
    with pytest.raises(IngredientDataReadinessError):
        build_ingredient_data_readiness_report([])


def test_cli_writes_report_and_refuses_to_overwrite(tmp_path):
    intake = tmp_path / "intake.json"
    output = tmp_path / "reports" / "readiness.json"
    intake.write_text(json.dumps(complete_worksheet()), encoding="utf-8")
    assert main([str(intake), "--output", str(output)]) == 0
    saved = json.loads(output.read_text(encoding="utf-8"))
    assert saved["report_type"] == "ingredient_data_intake_readiness"
    assert main([str(intake), "--output", str(output)]) == 1


def test_converter_remains_separate_and_does_not_accept_readiness_report(tmp_path):
    intake = tmp_path / "intake.json"
    output = tmp_path / "catalogue.json"
    intake.write_text(json.dumps({"schema_version_target": 1, "ingredients": []}), encoding="utf-8")
    assert convert_main([str(intake), "--output", str(output)]) == 1
    assert not output.exists()



def test_readiness_flags_measured_analysis_not_linked_to_sample_report():
    worksheet = complete_worksheet()
    analysis = worksheet["ingredients"][0]["samples"][0]["nutrient_analyses"]["crude_protein"]
    analysis["laboratory_report_id"] = "UNRELATED-REPORT"
    report = build_ingredient_data_readiness_report(worksheet)
    sample = report["ingredients"][0]["samples"][0]
    assert sample["status"] == "incomplete"
    assert any("laboratory_report_id" in item for item in sample["missing_fields"])
