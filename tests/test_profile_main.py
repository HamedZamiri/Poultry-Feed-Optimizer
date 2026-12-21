"""Tests for the JSON-configured formulation CLI."""
import json

from src.profile_main import main


SOURCE = {
    "publisher": "Example technical authority",
    "document_title": "Example poultry nutrition specification",
    "edition": "2026",
    "page_or_table": "Table 1",
    "url": "https://example.org/nutrition.pdf",
    "retrieved_date": "2026-12-21",
}


def config():
    profile_id = "broiler_ross_as_hatched_2_0_3_5kg"
    ingredients = []
    for ingredient_id, name, price, lysine in (
        ("corn", "Corn", 1.0, 5.0),
        ("soy", "Soybean Meal", 2.0, 20.0),
    ):
        ingredients.append({
            "ingredient_id": ingredient_id,
            "name": name,
            "price_per_kg": price,
            "price_currency": "USD",
            "price_as_of": "2026-12-01",
            "price_source": {
                "provider": "Example supplier",
                "reference": f"Quote-{ingredient_id}",
                "retrieved_at": "2026-12-02T10:00:00Z",
            },
            "inclusion_bounds_kg": {"min": 0, "max": 100},
            "samples": [{
                "sample_id": f"{ingredient_id}-sample",
                "sampled_at": "2026-11-01",
                "moisture_fraction": 0.12,
                "laboratory": "Example lab",
                "analysis_report": {
                    "report_id": f"LAB-{ingredient_id}-001",
                    "analysis_date": "2026-11-05",
                    "report_reference": f"Synthetic CLI test report for {ingredient_id}",
                    "report_uri": None,
                },
                "supplier": "Example supplier",
                "lot_id": f"LOT-{ingredient_id}",
                "nutrient_analyses": {
                    "lysine_sid": {
                        "value": lysine,
                        "analysis_method": "Synthetic CLI test method",
                        "result_type": "measured",
                        "unit": "g/kg",
                        "basis": "as_fed",
                        "analytical_form": "digestible",
                        "digestibility_method": "SID",
                        "energy_system": None,
                        "source": SOURCE,
                    }
                },
            }],
        })
    return {
        "profile_id": profile_id,
        "phase_id": "starter",
        "phase_observation": {"age_days": 5},
        "requirements": [{
            "nutrient_id": "lysine_sid",
            "profile_id": profile_id,
            "phase_id": "starter",
            "measurement_basis": "diet_concentration",
            "unit": "g/kg",
            "basis": "as_fed",
            "analytical_form": "digestible",
            "digestibility_method": "SID",
            "energy_system": None,
            "min": 10.0,
            "max": None,
            "source": SOURCE,
        }],
        "ingredient_catalog": {"schema_version": 1, "ingredients": ingredients},
        "sample_selection": {"corn": "corn-sample", "soy": "soy-sample"},
        "batch_weight_kg": 100,
    }


def test_cli_writes_json_report(tmp_path):
    request = tmp_path / "request.json"
    output = tmp_path / "reports" / "result.json"
    request.write_text(json.dumps(config()), encoding="utf-8")
    assert main([str(request), "--output", str(output)]) == 0
    report = json.loads(output.read_text(encoding="utf-8"))
    assert report["status"] == "success"
    assert report["profile"]["species"] == "broiler"
    assert report["quality_control"]["passed"] is True
    assert len(report["manufacturing"]) == 9


def test_cli_reports_invalid_configuration(tmp_path, capsys):
    request = tmp_path / "invalid.json"
    request.write_text("[]", encoding="utf-8")
    assert main([str(request)]) == 1
    assert "Configuration root must be a JSON object" in capsys.readouterr().err
