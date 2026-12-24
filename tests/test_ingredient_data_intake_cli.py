"""Tests for converting the ingredient-data intake worksheet."""
import json

import pytest

from src.ingredient_data_intake_cli import (
    IngredientDataIntakeError,
    build_catalogue_from_intake,
    main,
)


SOURCE = {
    "publisher": "Example laboratory",
    "document_title": "Example certificate",
    "edition": "2026",
    "page_or_table": "Results",
    "url": "https://example.org/certificate.pdf",
    "retrieved_date": "2026-12-24",
}


def complete_intake():
    return {
        "_template_notice": "collection worksheet only",
        "schema_version_target": 1,
        "currency_note": "example",
        "ingredients": [{
            "ingredient_id": "corn",
            "name": "Corn",
            "ingredient_class": "cereal",
            "price_per_kg": 10000,
            "price_currency": "IRR",
            "price_as_of": "2026-12-24",
            "price_source": {
                "provider": "Example supplier",
                "reference": "Quote-001; original quote recorded",
                "retrieved_at": "2026-12-24T10:00:00+03:30",
            },
            "inclusion_bounds_kg": {"min": 0, "max": 100},
            "samples": [{
                "sample_id": "CORN-LOT-001-S1",
                "sampled_at": "2026-12-23",
                "moisture_fraction": 0.12,
                "laboratory": "Example laboratory",
                "analysis_report": {
                    "report_id": "LAB-001",
                    "analysis_date": "2026-12-24",
                    "report_reference": "Certificate LAB-001",
                    "report_uri": None,
                },
                "supplier": "Example supplier",
                "lot_id": "LOT-001",
                "nutrient_analyses": {
                    "crude_protein": {
                        "value": 8.5,
                        "analysis_method": "Kjeldahl",
                        "result_type": "measured",
                        "laboratory_report_id": "LAB-001",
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


def test_completed_intake_becomes_validated_catalogue_without_worksheet_metadata():
    raw = complete_intake()
    result = build_catalogue_from_intake(raw)
    assert result["schema_version"] == 1
    assert len(result["ingredients"]) == 1
    assert result["ingredients"][0]["samples"][0]["nutrient_analyses"]["crude_protein"]["value"] == 8.5
    assert "_template_notice" not in result
    assert "schema_version_target" not in result


def test_incomplete_template_is_rejected_without_filling_placeholders():
    raw = complete_intake()
    raw["ingredients"][0]["price_per_kg"] = None
    with pytest.raises(IngredientDataIntakeError, match="no values were inferred"):
        build_catalogue_from_intake(raw)


def test_cli_writes_validated_catalogue(tmp_path):
    intake = tmp_path / "intake.json"
    output = tmp_path / "data" / "ingredient_catalog.json"
    intake.write_text(json.dumps(complete_intake()), encoding="utf-8")
    assert main([str(intake), "--output", str(output)]) == 0
    saved = json.loads(output.read_text(encoding="utf-8"))
    assert saved["schema_version"] == 1
    assert len(saved["ingredients"]) == 1
