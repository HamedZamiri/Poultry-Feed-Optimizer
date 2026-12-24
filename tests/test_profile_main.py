"""Tests for the JSON-configured formulation CLI."""
import json

import pytest

from src.formulation_pipeline import FormulationPipelineError, run_formulation_pipeline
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
                        "laboratory_report_id": f"LAB-{ingredient_id}-001",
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


def test_formulation_rejects_mixed_selected_price_currencies():
    request = config()
    request["ingredient_catalog"]["ingredients"][1]["price_currency"] = "IRR"
    with pytest.raises(FormulationPipelineError, match="same currency"):
        run_formulation_pipeline(**request)


def test_cli_reports_invalid_configuration(tmp_path, capsys):
    request = tmp_path / "invalid.json"
    request.write_text("[]", encoding="utf-8")
    assert main([str(request)]) == 1
    assert "Configuration root must be a JSON object" in capsys.readouterr().err


def test_operational_mode_requires_all_traceability_and_stock_gates():
    with pytest.raises(FormulationPipelineError, match="operational_mode requires"):
        run_formulation_pipeline(**config(), operational_mode=True)


def test_operational_mode_requires_classified_ingredients_and_quality_panel():
    request = config()
    request.update({
        "operational_mode": True,
        "require_lot_intake_reviews": True,
        "require_lot_dispositions": True,
        "require_inventory_availability": True,
        "inventory_ledger": {"schema_version": 1, "events": []},
        "inventory_as_of_date": "2026-12-24",
        "price_evaluation_date": "2026-12-24",
        "price_max_age_days": 30,
        "sample_evaluation_date": "2026-12-24",
        "sample_max_age_days": 90,
        "lot_intake_reviews": [],
    })
    with pytest.raises(FormulationPipelineError, match="ingredient_class"):
        run_formulation_pipeline(**request)


def test_operational_mode_rejects_provisional_reference_basis():
    request = config()
    request.update({
        "operational_mode": True,
        "allow_provisional_reference_basis": True,
        "require_lot_intake_reviews": True,
        "require_lot_dispositions": True,
        "require_inventory_availability": True,
        "price_evaluation_date": "2026-12-24",
        "price_max_age_days": 30,
    })
    with pytest.raises(FormulationPipelineError, match="does not permit provisional"):
        run_formulation_pipeline(**request)


def test_operational_mode_rejects_reference_only_nutrient_samples():
    request = config()
    for ingredient in request["ingredient_catalog"]["ingredients"]:
        ingredient["ingredient_class"] = "cereal_grain" if ingredient["ingredient_id"] == "corn" else "oilseed_meal"
        sample = ingredient["samples"][0]
        sample["nutrient_analyses"]["lysine_sid"]["result_type"] = "predicted"
        # A different measured nutrient must not authorize a predicted LP input.
        sample["nutrient_analyses"]["methionine_sid"] = dict(sample["nutrient_analyses"]["lysine_sid"])
        sample["nutrient_analyses"]["methionine_sid"]["result_type"] = "measured"
        sample["quality_indicators"] = [{
            "metric_id": "aflatoxin_b1",
            "value": 0.0,
            "unit": "ug/kg",
            "analysis_method": "Example validated laboratory method",
            "result_type": "measured",
            "tested_at": "2026-11-05",
            "report_id": sample["analysis_report"]["report_id"],
        }]
    request["requirements"].append({
        **request["requirements"][0],
        "nutrient_id": "methionine_sid",
    })
    request.update({
        "operational_mode": True,
        "require_lot_intake_reviews": True,
        "require_lot_dispositions": True,
        "require_inventory_availability": True,
        "inventory_ledger": {"schema_version": 1, "events": []},
        "inventory_as_of_date": "2026-12-24",
        "price_evaluation_date": "2026-12-24",
        "price_max_age_days": 30,
        "sample_evaluation_date": "2026-12-24",
        "sample_max_age_days": 90,
        "lot_intake_reviews": [],
    })
    with pytest.raises(FormulationPipelineError, match="measured laboratory result for optimizer nutrient"):
        run_formulation_pipeline(**request)

 
def test_operational_mode_rejects_stale_supplier_prices():
    request = config()
    request["price_evaluation_date"] = "2026-12-24"
    request["price_max_age_days"] = 7
    request["sample_evaluation_date"] = "2026-12-24"
    request["sample_max_age_days"] = 90
    request.update({
        "operational_mode": True,
        "require_lot_intake_reviews": True,
        "require_lot_dispositions": True,
        "require_inventory_availability": True,
        "inventory_ledger": {"schema_version": 1, "events": []},
        "inventory_as_of_date": "2026-12-24",
        "lot_intake_reviews": [],
    })
    # The operational gates are evaluated before price freshness; supply the
    # minimal classification and quality evidence to reach the freshness check.
    for ingredient in request["ingredient_catalog"]["ingredients"]:
        ingredient["ingredient_class"] = "cereal_grain" if ingredient["ingredient_id"] == "corn" else "oilseed_meal"
        sample = ingredient["samples"][0]
        sample["quality_indicators"] = [{
            "metric_id": "aflatoxin_b1",
            "value": 0.0,
            "unit": "ug/kg",
            "analysis_method": "Example validated laboratory method",
            "result_type": "measured",
            "tested_at": "2026-11-05",
            "report_id": sample["analysis_report"]["report_id"],
        }]
    with pytest.raises(FormulationPipelineError, match="stale"):
        run_formulation_pipeline(**request)



def test_operational_mode_rejects_stale_selected_laboratory_sample():
    request = config()
    request.update({
        "operational_mode": True,
        "require_lot_intake_reviews": True,
        "require_lot_dispositions": True,
        "require_inventory_availability": True,
        "inventory_ledger": {"schema_version": 1, "events": []},
        "inventory_as_of_date": "2026-12-24",
        "price_evaluation_date": "2026-12-24",
        "price_max_age_days": 30,
        "sample_evaluation_date": "2026-12-24",
        "sample_max_age_days": 30,
        "lot_intake_reviews": [],
    })
    for ingredient in request["ingredient_catalog"]["ingredients"]:
        ingredient["ingredient_class"] = "cereal_grain" if ingredient["ingredient_id"] == "corn" else "oilseed_meal"
        ingredient["samples"][0]["quality_indicators"] = [{
            "metric_id": "aflatoxin_b1",
            "value": 0.0,
            "unit": "ug/kg",
            "analysis_method": "Example validated laboratory method",
            "result_type": "measured",
            "tested_at": "2026-11-05",
            "report_id": ingredient["samples"][0]["analysis_report"]["report_id"],
        }]
    with pytest.raises(FormulationPipelineError, match="sample.*stale"):
        run_formulation_pipeline(**request)


def test_operational_mode_rejects_future_laboratory_report_date():
    request = config()
    request.update({
        "operational_mode": True,
        "require_lot_intake_reviews": True,
        "require_lot_dispositions": True,
        "require_inventory_availability": True,
        "inventory_ledger": {"schema_version": 1, "events": []},
        "inventory_as_of_date": "2026-12-24",
        "price_evaluation_date": "2026-12-24",
        "price_max_age_days": 30,
        "sample_evaluation_date": "2026-12-24",
        "sample_max_age_days": 30,
        "lot_intake_reviews": [],
    })
    for ingredient in request["ingredient_catalog"]["ingredients"]:
        ingredient["ingredient_class"] = "cereal_grain" if ingredient["ingredient_id"] == "corn" else "oilseed_meal"
        sample = ingredient["samples"][0]
        sample["sampled_at"] = "2026-12-10"
        sample["analysis_report"]["analysis_date"] = "2026-12-25"
        sample["quality_indicators"] = [{
            "metric_id": "aflatoxin_b1",
            "value": 0.0,
            "unit": "ug/kg",
            "analysis_method": "Example validated laboratory method",
            "result_type": "measured",
            "tested_at": "2026-12-11",
            "report_id": sample["analysis_report"]["report_id"],
        }]
    with pytest.raises(FormulationPipelineError, match="report date.*future"):
        run_formulation_pipeline(**request)
