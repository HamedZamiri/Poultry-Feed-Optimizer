"""Tests for ingredient catalogue validation CLI."""
import copy
import json

from src.ingredient_catalog_cli import build_catalogue_report, main


def catalogue():
    source = {
        "publisher": "Synthetic test laboratory",
        "document_title": "Synthetic lab report",
        "edition": "2026",
        "page_or_table": "Report 1",
        "url": "https://example.org/lab-report",
        "retrieved_date": "2026-12-21",
    }
    return {
        "schema_version": 1,
        "ingredients": [{
            "ingredient_id": "corn",
            "name": "Synthetic corn",
            "price_per_kg": 0.3,
            "price_currency": "EUR",
            "price_as_of": "2026-12-01",
            "price_source": {
                "provider": "Synthetic supplier",
                "reference": "Quote-001",
                "retrieved_at": "2026-12-02T10:00:00Z",
            },
            "ingredient_class": "cereal_grain",
            "inclusion_bounds_kg": {"min": 0, "max": 100},
            "samples": [{
                "sample_id": "corn-lot-001",
                "sampled_at": "2026-11-01",
                "moisture_fraction": 0.12,
                "laboratory": "Synthetic laboratory",
                "analysis_report": {
                    "report_id": "LAB-001",
                    "analysis_date": "2026-11-05",
                    "report_reference": "Synthetic report 001",
                    "report_uri": None,
                },
                "supplier": "Synthetic supplier",
                "lot_id": "LOT-001",
                "quality_indicators": [{
                    "metric_id": "aflatoxin_b1",
                    "value": 2.5,
                    "unit": "ug/kg",
                    "analysis_method": "Validated LC-MS/MS laboratory method",
                    "result_type": "measured",
                    "tested_at": "2026-11-05",
                    "report_id": "LAB-001",
                }],
                "nutrient_analyses": {
                    "lysine_sid": {
                        "value": 2.1,
                        "analysis_method": "Synthetic test method",
                        "result_type": "measured",
                        "laboratory_report_id": "LAB-001",
                        "unit": "g/kg",
                        "basis": "as_fed",
                        "analytical_form": "digestible",
                        "digestibility_method": "SID",
                        "energy_system": None,
                        "source": source,
                    }
                },
            }],
        }],
    }


def test_catalogue_report_validates_sample_methods_and_counts():
    report = build_catalogue_report(catalogue())
    assert report["status"] == "valid"
    assert report["summary"] == {
        "ingredient_count": 1,
        "sample_count": 1,
        "nutrient_analysis_count": 1,
        "quality_indicator_count": 1,
        "quality_review_warning_count": 0,
        "price_currencies": ["EUR"],
        "supplier_price_quote_count": 0,
        "ingredients_with_versioned_price_history": 0,
    }
    assert report["ingredients"][0]["samples"][0]["analysis_report_id"] == "LAB-001"
    assert report["ingredients"][0]["samples"][0]["quality_indicator_count"] == 1
    assert report["ingredients"][0]["samples"][0]["quality_indicators"][0]["metric_id"] == "aflatoxin_b1"


def test_catalogue_report_rejects_missing_nutrient_method():
    data = catalogue()
    del data["ingredients"][0]["samples"][0]["nutrient_analyses"]["lysine_sid"]["analysis_method"]
    try:
        build_catalogue_report(data)
    except ValueError as exc:
        assert "analysis_method" in str(exc)
    else:
        raise AssertionError("Missing analysis method should be rejected")


def test_catalogue_cli_writes_validation_report(tmp_path):
    source = tmp_path / "catalog.json"
    output = tmp_path / "reports" / "validation.json"
    source.write_text(json.dumps(catalogue()), encoding="utf-8")
    assert main([str(source), "--output", str(output)]) == 0
    report = json.loads(output.read_text(encoding="utf-8"))
    assert report["status"] == "valid"
    assert report["summary"]["sample_count"] == 1


def test_catalogue_cli_returns_nonzero_for_invalid_json(tmp_path, capsys):
    source = tmp_path / "invalid.json"
    source.write_text("{", encoding="utf-8")
    assert main([str(source)]) == 1
    assert "ERROR:" in capsys.readouterr().err


def test_catalogue_report_exposes_selected_and_historical_supplier_quotes():
    data = catalogue()
    ingredient = data["ingredients"][0]
    active = {
        "quote_id": "corn-current",
        "price_per_kg": ingredient["price_per_kg"],
        "price_currency": ingredient["price_currency"],
        "price_as_of": ingredient["price_as_of"],
        "price_source": copy.deepcopy(ingredient["price_source"]),
    }
    previous = {
        "quote_id": "corn-previous",
        "price_per_kg": 0.27,
        "price_currency": "EUR",
        "price_as_of": "2026-10-01",
        "price_source": {
            "provider": "Previous synthetic supplier",
            "reference": "Quote-OLD",
            "retrieved_at": "2026-10-02T10:00:00Z",
        },
    }
    ingredient["price_history"] = [previous, active]
    ingredient["selected_price_id"] = active["quote_id"]

    report = build_catalogue_report(data)
    item = report["ingredients"][0]
    assert item["active_price"]["selected_price_id"] == "corn-current"
    assert item["active_price"]["price_source"] == ingredient["price_source"]
    assert item["price_history_count"] == 2
    assert [quote["quote_id"] for quote in item["price_history"]] == [
        "corn-previous", "corn-current"
    ]
    assert report["summary"]["supplier_price_quote_count"] == 2
    assert report["summary"]["ingredients_with_versioned_price_history"] == 1
