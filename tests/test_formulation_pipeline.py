"""End-to-end tests for profile-aware feed formulation."""
import copy
import pytest

from src.formulation_pipeline import FormulationPipelineError, run_formulation_pipeline

SOURCE = {
    "publisher": "Example technical authority",
    "document_title": "Example poultry nutrition specification",
    "edition": "2026",
    "page_or_table": "Table 1",
    "url": "https://example.org/nutrition.pdf",
    "retrieved_date": "2026-12-21",
}


def requirement(profile_id, phase_id, *, daily=False, unit="g/kg", minimum=10.0):
    return {
        "nutrient_id": "lysine_sid",
        "profile_id": profile_id,
        "phase_id": phase_id,
        "measurement_basis": "daily_intake_per_bird" if daily else "diet_concentration",
        "unit": "mg/bird/day" if daily else unit,
        "basis": "per_bird_per_day" if daily else "as_fed",
        "analytical_form": "digestible",
        "digestibility_method": "SID",
        "energy_system": None,
        "min": 1000.0 if daily else minimum,
        "max": None,
        "source": copy.deepcopy(SOURCE),
    }


def analysis(value, unit="g/kg"):
    return {
        "value": value,
        "analysis_method": "Synthetic test method",
        "result_type": "measured",
        "unit": unit,
        "basis": "as_fed",
        "analytical_form": "digestible",
        "digestibility_method": "SID",
        "energy_system": None,
        "source": copy.deepcopy(SOURCE),
    }


def ingredient(ingredient_id, name, price, value, unit="g/kg"):
    return {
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
            "sample_id": f"{ingredient_id}-sample-1",
            "sampled_at": "2026-11-01",
            "moisture_fraction": 0.12,
            "laboratory": "Example lab",
            "analysis_report": {
                "report_id": f"LAB-{ingredient_id}-001",
                "analysis_date": "2026-11-05",
                "report_reference": f"Synthetic report for {ingredient_id}",
                "report_uri": None,
            },
            "supplier": "Example supplier",
            "lot_id": f"LOT-{ingredient_id}",
            "nutrient_analyses": {"lysine_sid": analysis(value, unit)},
        }],
    }


def catalogue(unit="g/kg", values=(5.0, 20.0)):
    return {
        "schema_version": 1,
        "ingredients": [
            ingredient("corn", "Corn", 1.0, values[0], unit),
            ingredient("soy", "Soybean Meal", 2.0, values[1], unit),
        ],
    }


def selection():
    return {"corn": "corn-sample-1", "soy": "soy-sample-1"}


def test_broiler_pipeline_runs_optimizer_qc_and_all_manufacturing_stages():
    profile_id = "broiler_ross_as_hatched_2_0_3_5kg"
    report = run_formulation_pipeline(
        profile_id=profile_id,
        phase_id="starter",
        phase_observation={"age_days": 5},
        requirements=[requirement(profile_id, "starter")],
        ingredient_catalog=catalogue(),
        sample_selection=selection(),
        batch_weight_kg=100,
    )
    assert report["status"] == "success"
    assert report["profile"]["species"] == "broiler"
    assert report["phase"]["phase_id"] == "starter"
    assert report["quality_control"]["passed"] is True
    assert len(report["manufacturing"]) == 9
    assert report["selected_ingredient_samples"]["corn"]["sample_id"] == "corn-sample-1"
    assert report["selected_ingredient_samples"]["corn"]["quality_indicators"] == []
    assert any("not evidence that the lot is safe" in warning for warning in report["selected_ingredient_samples"]["corn"]["quality_indicator_warnings"])
    assert report["regulatory_compliance"]["jurisdiction"] == "IR"
    assert report["regulatory_compliance"]["ingredient_results"]["corn"]["overall_status"] == "not_assessed"
    assert report["nutrients"]["lysine_sid"] == pytest.approx(10.0)
    assert sum(report["quantities_kg"].values()) == pytest.approx(100.0)


def test_layer_daily_intake_requires_explicit_feed_intake():
    profile_id = "layer_hyline_brown_conventional_2025"
    with pytest.raises(FormulationPipelineError, match="explicit feed_intake"):
        run_formulation_pipeline(
            profile_id=profile_id,
            phase_id="layer_3",
            phase_observation={"hen_day_production_pct": 90},
            requirements=[requirement(profile_id, "layer_3", daily=True)],
            ingredient_catalog=catalogue("mg/kg", (5000, 20000)),
            sample_selection=selection(),
            batch_weight_kg=100,
        )


def test_layer_daily_intake_is_converted_using_explicit_feed_intake():
    profile_id = "layer_hyline_brown_conventional_2025"
    report = run_formulation_pipeline(
        profile_id=profile_id,
        phase_id="layer_3",
        phase_observation={"hen_day_production_pct": 90},
        requirements=[requirement(profile_id, "layer_3", daily=True)],
        ingredient_catalog=catalogue("mg/kg", (5000, 20000)),
        sample_selection=selection(),
        batch_weight_kg=100,
        feed_intake={"value": 100, "unit": "g/bird/day", "basis": "as_fed"},
    )
    assert report["status"] == "success"
    assert report["profile"]["species"] == "layer"
    assert report["requirements"][0]["measurement_basis"] == "diet_concentration"
    assert report["requirements"][0]["unit"] == "mg/kg"
    assert report["requirements"][0]["conversion"]["feed_intake_kg_per_bird_day"] == pytest.approx(0.1)
    assert report["nutrients"]["lysine_sid"] == pytest.approx(10000.0)


def test_pipeline_rejects_observation_outside_selected_phase():
    profile_id = "broiler_ross_as_hatched_2_0_3_5kg"
    with pytest.raises(FormulationPipelineError, match="age_days"):
        run_formulation_pipeline(
            profile_id=profile_id,
            phase_id="starter",
            phase_observation={"age_days": 20},
            requirements=[requirement(profile_id, "starter")],
            ingredient_catalog=catalogue(),
            sample_selection=selection(),
            batch_weight_kg=100,
        )


def test_source_backed_layer_pipeline_requires_age_for_calcium_and_phosphorus():
    with pytest.raises(FormulationPipelineError, match="age_weeks"):
        run_formulation_pipeline(
            profile_id="layer_hyline_brown_conventional_2025",
            phase_id="layer_3",
            phase_observation={"hen_day_production_pct": 90, "peak_hen_day_production_pct": 98},
            ingredient_catalog={},
            sample_selection={},
            batch_weight_kg=100,
            feed_intake={"value": 110, "unit": "g/bird/day", "basis": "as_fed"},
        )


def test_source_backed_broiler_pipeline_requires_explicit_basis_confirmation():
    with pytest.raises(FormulationPipelineError, match="basis is provisional"):
        run_formulation_pipeline(
            profile_id="broiler_ross_as_hatched_2_0_3_5kg",
            phase_id="starter",
            phase_observation={"age_days": 5},
            ingredient_catalog={},
            sample_selection={},
            batch_weight_kg=100,
        )


def _source_backed_catalog(profile_id, phase_id, *, age_weeks=None, allow_provisional=False, feed_intake=None):
    from src.reference_requirements import (
        get_age_based_reference_requirements,
        get_reference_requirements,
    )
    from src.nutrient_requirements import convert_daily_intake_to_concentration

    requirements = get_reference_requirements(
        profile_id, phase_id, allow_provisional_basis=allow_provisional
    )
    if age_weeks is not None:
        requirements += get_age_based_reference_requirements(profile_id, phase_id, age_weeks)
    normalized = []
    for item in requirements:
        if item["measurement_basis"] == "daily_intake_per_bird":
            item = convert_daily_intake_to_concentration(
                item,
                feed_intake_value=feed_intake["value"],
                feed_intake_unit=feed_intake["unit"],
                feed_intake_basis=feed_intake["basis"],
            )
        normalized.append(item)

    nutrient_analyses = {}
    for item in normalized:
        low, high = item["min"], item["max"]
        value = (low + high) / 2 if low is not None and high is not None else (
            low if low is not None else high
        )
        nutrient_analyses[item["nutrient_id"]] = {
            "value": value,
            "analysis_method": "Synthetic test method",
            "result_type": "measured",
            "unit": item["unit"],
            "basis": item["basis"],
            "analytical_form": item["analytical_form"],
            "digestibility_method": item.get("digestibility_method"),
            "energy_system": item.get("energy_system"),
            "source": copy.deepcopy(item["source"]),
        }

    ingredients = []
    selection = {}
    for ingredient_id, name, price in (("feed_a", "Synthetic Feed A", 1.0), ("feed_b", "Synthetic Feed B", 1.2)):
        sample_id = f"{ingredient_id}-sample"
        ingredients.append({
            "ingredient_id": ingredient_id,
            "name": name,
            "price_per_kg": price,
            "price_currency": "USD",
            "price_as_of": "2026-12-01",
            "price_source": {
                "provider": "Synthetic test supplier",
                "reference": f"Quote-{ingredient_id}",
                "retrieved_at": "2026-12-02T10:00:00Z",
            },
            "inclusion_bounds_kg": {"min": 0, "max": 100},
            "samples": [{
                "sample_id": sample_id,
                "sampled_at": "2026-11-01",
                "moisture_fraction": 0.12,
                "laboratory": "Synthetic test laboratory",
                "analysis_report": {
                    "report_id": f"SYNTHETIC-{ingredient_id}-001",
                    "analysis_date": "2026-11-05",
                    "report_reference": f"Synthetic test report for {ingredient_id}",
                    "report_uri": None,
                },
                "supplier": "Synthetic test supplier",
                "lot_id": f"LOT-{ingredient_id}",
                "nutrient_analyses": copy.deepcopy(nutrient_analyses),
            }],
        })
        selection[ingredient_id] = sample_id
    return {"schema_version": 1, "ingredients": ingredients}, selection


def test_source_backed_ross_profile_runs_when_basis_is_explicitly_acknowledged():
    profile_id = "broiler_ross_as_hatched_2_0_3_5kg"
    catalog, samples = _source_backed_catalog(
        profile_id, "starter", allow_provisional=True
    )
    report = run_formulation_pipeline(
        profile_id=profile_id,
        phase_id="starter",
        phase_observation={"age_days": 5},
        ingredient_catalog=catalog,
        sample_selection=samples,
        batch_weight_kg=100,
        allow_provisional_reference_basis=True,
    )
    assert report["status"] == "success"
    assert report["profile"]["species"] == "broiler"
    assert report["quality_control"]["passed"] is True
    assert len(report["manufacturing"]) == 9
    assert len(report["requirements"]) == 18


def test_source_backed_hyline_layer_profile_runs_with_explicit_intake_and_age():
    profile_id = "layer_hyline_brown_conventional_2025"
    feed_intake = {"value": 100, "unit": "g/bird/day", "basis": "as_fed"}
    catalog, samples = _source_backed_catalog(
        profile_id, "layer_3", age_weeks=40, feed_intake=feed_intake
    )
    report = run_formulation_pipeline(
        profile_id=profile_id,
        phase_id="layer_3",
        phase_observation={
            "hen_day_production_pct": 90,
            "peak_hen_day_production_pct": 98,
            "age_weeks": 40,
        },
        ingredient_catalog=catalog,
        sample_selection=samples,
        batch_weight_kg=100,
        feed_intake=feed_intake,
    )
    assert report["status"] == "success"
    assert report["profile"]["species"] == "layer"
    assert report["quality_control"]["passed"] is True
    assert len(report["manufacturing"]) == 9
    assert len(report["requirements"]) == 16
    assert any(item["nutrient_id"] == "calcium_total" for item in report["requirements"])
    assert any(item["nutrient_id"] == "phosphorus_digestible" for item in report["requirements"])


def test_source_backed_hyline_rearing_profile_runs_with_explicit_basis_acknowledgement():
    profile_id = "layer_hyline_brown_conventional_2025"
    catalog, samples = _source_backed_catalog(
        profile_id, "starter_1", allow_provisional=True
    )
    report = run_formulation_pipeline(
        profile_id=profile_id,
        phase_id="starter_1",
        phase_observation={"body_weight_g": 190},
        ingredient_catalog=catalog,
        sample_selection=samples,
        batch_weight_kg=100,
        allow_provisional_reference_basis=True,
    )
    assert report["status"] == "success"
    assert report["profile"]["species"] == "layer"
    assert len(report["requirements"]) == 16
    assert report["quality_control"]["passed"] is True
    assert len(report["manufacturing"]) == 9
