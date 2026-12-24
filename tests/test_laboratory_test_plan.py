"""Tests for profile-aware laboratory nutrient test planning."""
import json

import pytest

from src.laboratory_test_plan import (
    LaboratoryTestPlanError,
    build_laboratory_test_plan,
)
from src.laboratory_test_plan_cli import main


def _ingredients():
    return [
        {"ingredient_id": "corn", "name": "Corn", "ingredient_class": "cereal_grain", "supplier": "Supplier A"},
        {"ingredient_id": "soy", "name": "Soybean Meal", "ingredient_class": "soybean_meal", "lot_id": "LOT-SOY-01"},
    ]


def _broiler_request():
    return {
        "profile_id": "broiler_ross_as_hatched_2_0_3_5kg",
        "phase_id": "starter",
        "phase_observation": {"age_days": 5},
        "ingredients": _ingredients(),
    }


def test_broiler_plan_lists_each_source_backed_nutrient_for_every_ingredient():
    report = build_laboratory_test_plan(**_broiler_request(), allow_provisional_reference_basis=True)
    assert report["status"] == "ready_to_request"
    assert report["profile"]["species"] == "broiler"
    assert report["phase"]["phase_id"] == "starter"
    assert report["summary"]["ingredient_count"] == 2
    assert report["summary"]["required_nutrient_count_per_ingredient"] == 18
    assert report["summary"]["total_ingredient_nutrient_tests"] == 36
    assert len(report["ingredient_requests"][0]["requested_nutrient_tests"]) == 18
    assert "sample_id" not in report["ingredient_requests"][0]
    assert all(item["require_laboratory_result_type"] == "measured" for item in report["requirements"])


def test_layer_production_plan_resolves_age_banded_minerals_and_intake():
    report = build_laboratory_test_plan(
        profile_id="layer_hyline_brown_conventional_2025",
        phase_id="layer_3",
        phase_observation={
            "hen_day_production_pct": 90,
            "peak_hen_day_production_pct": 98,
            "age_weeks": 40,
        },
        feed_intake={"value": 100, "unit": "g/bird/day", "basis": "as_fed"},
        ingredients=_ingredients(),
    )
    nutrient_ids = report["summary"]["nutrient_ids"]
    assert report["profile"]["species"] == "layer"
    assert "calcium_total" in nutrient_ids
    assert "phosphorus_digestible" in nutrient_ids
    assert report["summary"]["required_nutrient_count_per_ingredient"] == 16


def test_layer_production_requires_age_for_age_banded_test_plan():
    with pytest.raises(LaboratoryTestPlanError, match="age_weeks"):
        build_laboratory_test_plan(
            profile_id="layer_hyline_brown_conventional_2025",
            phase_id="layer_3",
            phase_observation={
                "hen_day_production_pct": 90,
                "peak_hen_day_production_pct": 98,
            },
            ingredients=_ingredients(),
        )


def test_daily_intake_requirements_need_explicit_feed_intake():
    request = _broiler_request()
    request["requirements"] = [{
        "nutrient_id": "lysine_sid",
        "profile_id": request["profile_id"],
        "phase_id": request["phase_id"],
        "measurement_basis": "daily_intake_per_bird",
        "unit": "mg/bird/day",
        "basis": "per_bird_per_day",
        "analytical_form": "digestible",
        "digestibility_method": "SID",
        "energy_system": None,
        "min": 1000,
        "max": None,
        "source": {
            "publisher": "Synthetic test source",
            "document_title": "Synthetic requirement",
            "edition": "1",
            "page_or_table": "Table 1",
            "url": "https://example.org/requirement",
            "retrieved_date": "2026-12-24",
        },
    }]
    with pytest.raises(LaboratoryTestPlanError, match="explicit feed_intake"):
        build_laboratory_test_plan(**request)


def test_provisional_reference_basis_is_blocked_unless_explicitly_acknowledged():
    request = _broiler_request()
    with pytest.raises(LaboratoryTestPlanError, match="provisional"):
        build_laboratory_test_plan(**request)
    request["allow_provisional_reference_basis"] = True
    report = build_laboratory_test_plan(**request)
    assert report["status"] == "ready_to_request"


def test_duplicate_ingredient_ids_are_rejected():
    request = _broiler_request()
    request["allow_provisional_reference_basis"] = True
    request["ingredients"].append({"ingredient_id": "corn", "name": "Duplicate Corn"})
    with pytest.raises(LaboratoryTestPlanError, match="unique"):
        build_laboratory_test_plan(**request)


def test_finished_feed_bounds_are_not_presented_as_ingredient_acceptance_limits():
    report = build_laboratory_test_plan(**_broiler_request(), allow_provisional_reference_basis=True)
    item = report["requirements"][0]
    assert "finished_feed_constraint" in item
    assert "ingredient_acceptance_limit" not in item
    assert "not ingredient acceptance limits" in report["notice"]


def test_cli_writes_plan_and_refuses_overwrite(tmp_path):
    request = tmp_path / "request.json"
    output = tmp_path / "reports" / "lab-test-plan.json"
    request_data = _broiler_request()
    request_data["allow_provisional_reference_basis"] = True
    request.write_text(json.dumps(request_data), encoding="utf-8")
    assert main([str(request), "--output", str(output)]) == 0
    report = json.loads(output.read_text(encoding="utf-8"))
    assert report["report_type"] == "profile_aware_laboratory_nutrient_test_plan"
    assert report["summary"]["total_ingredient_nutrient_tests"] == 36
    assert main([str(request), "--output", str(output)]) == 1
