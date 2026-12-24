from __future__ import annotations

import json

import pytest

from src.nutrient_coverage import (
    NutrientCoverageError,
    build_nutrient_coverage_report,
)
from src.nutrient_coverage_cli import main


SOURCE = {
    "publisher": "Synthetic test source",
    "document_title": "Synthetic nutrient reference",
    "edition": "1",
    "page_or_table": "Table 1",
    "url": "https://example.org/reference.pdf",
    "retrieved_date": "2026-12-24",
}


def _request(result_type="measured"):
    profile_id = "broiler_ross_as_hatched_2_0_3_5kg"
    req = {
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
    }
    ingredients = []
    for ingredient_id, name in (("corn", "Corn"), ("soy", "Soybean Meal")):
        ingredients.append({
            "ingredient_id": ingredient_id,
            "name": name,
            "price_per_kg": 1.0,
            "price_currency": "IRR",
            "price_as_of": "2026-12-20",
            "price_source": {
                "provider": "Synthetic supplier",
                "reference": f"quote-{ingredient_id}",
                "retrieved_at": "2026-12-20T10:00:00+03:30",
            },
            "inclusion_bounds_kg": {"min": 0, "max": 100},
            "samples": [{
                "sample_id": f"{ingredient_id}-sample",
                "sampled_at": "2026-12-01",
                "moisture_fraction": 0.12,
                "laboratory": "Synthetic test laboratory",
                "analysis_report": {
                    "report_id": f"report-{ingredient_id}",
                    "analysis_date": "2026-12-02",
                    "report_reference": f"report ref {ingredient_id}",
                    "report_uri": None,
                },
                "supplier": "Synthetic supplier",
                "lot_id": f"lot-{ingredient_id}",
                "nutrient_analyses": {
                    "lysine_sid": {
                        "value": 10.0,
                        "analysis_method": "Synthetic test method",
                        "result_type": result_type,
                        "laboratory_report_id": f"report-{ingredient_id}" if result_type == "measured" else None,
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
        "ingredient_catalog": {"schema_version": 1, "ingredients": ingredients},
        "sample_selection": {"corn": "corn-sample", "soy": "soy-sample"},
        "requirements": [req],
    }


def test_reports_complete_measured_coverage_for_all_selected_samples():
    report = build_nutrient_coverage_report(**_request())
    assert report["status"] == "complete_measured_coverage"
    assert report["operational_coverage_gate"] == "satisfied"
    assert report["summary"]["total_required_evidence_slots"] == 2
    assert report["summary"]["measured_evidence_slots_covered"] == 2
    assert report["requirements"][0]["minimum"] == 10.0
    assert report["ingredients"][0]["laboratory_report_id"] == "report-corn"
    assert report["ingredients"][0]["nutrients"][0]["value"] == 10.0
    assert report["ingredients"][0]["nutrients"][0]["source"]["publisher"] == "Synthetic test source"


def test_predicted_values_do_not_count_as_measured_coverage():
    report = build_nutrient_coverage_report(**_request("predicted"))
    assert report["status"] == "incomplete_measured_coverage"
    assert report["operational_coverage_gate"] == "blocked"
    assert report["ingredients"][0]["nutrients"][0]["status"] == "not_covered"
    assert "only measured laboratory results count" in report["ingredients"][0]["nutrients"][0]["reasons"][0]


def test_daily_intake_requirement_needs_explicit_feed_intake():
    request = _request()
    request["requirements"][0].update({
        "measurement_basis": "daily_intake_per_bird",
        "unit": "mg/bird/day",
        "basis": "per_bird_per_day",
        "min": 1000,
    })
    with pytest.raises(NutrientCoverageError, match="explicit feed_intake"):
        build_nutrient_coverage_report(**request)


def test_daily_intake_requirement_uses_explicit_feed_intake_basis():
    request = _request()
    request["requirements"][0].update({
        "measurement_basis": "daily_intake_per_bird",
        "unit": "mg/bird/day",
        "basis": "per_bird_per_day",
        "min": 1000,
    })
    request["feed_intake"] = {"value": 100, "unit": "g/bird/day", "basis": "as_fed"}
    report = build_nutrient_coverage_report(**request)
    assert report["requirements"][0]["unit"] == "mg/kg"
    assert report["requirements"][0]["basis"] == "as_fed"


def test_layer_production_requires_age_for_age_banded_minerals():
    request = _request()
    request["profile_id"] = "layer_hyline_brown_conventional_2025"
    request["phase_id"] = "layer_3"
    request["requirements"] = None
    request["phase_observation"] = {
        "hen_day_production_pct": 90,
        "peak_hen_day_production_pct": 98,
    }
    with pytest.raises(NutrientCoverageError, match="also needs age_weeks"):
        build_nutrient_coverage_report(**request)


def test_cli_writes_report_and_refuses_overwrite(tmp_path):
    request = tmp_path / "request.json"
    output = tmp_path / "reports" / "coverage.json"
    request.write_text(json.dumps(_request()), encoding="utf-8")
    assert main([str(request), "--output", str(output)]) == 0
    report = json.loads(output.read_text(encoding="utf-8"))
    assert report["status"] == "complete_measured_coverage"
    assert main([str(request), "--output", str(output)]) == 1



def test_missing_required_nutrient_is_reported_as_uncovered():
    request = _request()
    for ingredient in request["ingredient_catalog"]["ingredients"]:
        sample = ingredient["samples"][0]
        sample["nutrient_analyses"] = {
            "crude_protein": sample["nutrient_analyses"]["lysine_sid"]
        }
    report = build_nutrient_coverage_report(**request)
    assert report["status"] == "incomplete_measured_coverage"
    assert report["summary"]["not_covered_evidence_slots"] == 2
    assert all(
        item["nutrients"][0]["status"] == "missing"
        for item in report["ingredients"]
    )


def test_analytical_basis_mismatch_is_not_counted_as_coverage():
    request = _request()
    for ingredient in request["ingredient_catalog"]["ingredients"]:
        ingredient["samples"][0]["nutrient_analyses"]["lysine_sid"]["basis"] = "dry_matter"
    report = build_nutrient_coverage_report(**request)
    assert report["status"] == "incomplete_measured_coverage"
    assert all(
        any("basis mismatch" in reason for reason in item["nutrients"][0]["reasons"])
        for item in report["ingredients"]
    )



def test_malformed_measured_value_is_not_counted_as_coverage():
    request = _request()
    for ingredient in request["ingredient_catalog"]["ingredients"]:
        ingredient["samples"][0]["nutrient_analyses"]["lysine_sid"]["value"] = "not-a-number"
    report = build_nutrient_coverage_report(**request)
    assert report["status"] == "incomplete_measured_coverage"
    assert all(
        item["nutrients"][0]["status"] == "not_covered"
        and any("Invalid nutrient analysis record" in reason for reason in item["nutrients"][0]["reasons"])
        for item in report["ingredients"]
    )


def test_coverage_requires_sample_selection_for_every_catalogue_ingredient():
    request = _request()
    request["sample_selection"] = {"corn": "corn-sample"}
    with pytest.raises(NutrientCoverageError, match="exactly one sample per catalogue ingredient"):
        build_nutrient_coverage_report(**request)



def test_measured_coverage_requires_exact_sample_laboratory_report_link():
    request = _request()
    request["ingredient_catalog"]["ingredients"][0]["samples"][0]["nutrient_analyses"]["lysine_sid"]["laboratory_report_id"] = "another-report"
    report = build_nutrient_coverage_report(**request)
    nutrient = report["ingredients"][0]["nutrients"][0]
    assert report["status"] == "incomplete_measured_coverage"
    assert nutrient["status"] == "not_covered"
    assert any("exact sample laboratory report" in reason for reason in nutrient["reasons"])


def test_measured_coverage_rejects_missing_laboratory_report_link():
    request = _request()
    del request["ingredient_catalog"]["ingredients"][0]["samples"][0]["nutrient_analyses"]["lysine_sid"]["laboratory_report_id"]
    report = build_nutrient_coverage_report(**request)
    nutrient = report["ingredients"][0]["nutrients"][0]
    assert nutrient["status"] == "not_covered"
    assert any("exact sample laboratory report" in reason for reason in nutrient["reasons"])
