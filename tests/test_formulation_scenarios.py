"""Tests for deterministic formulation what-if scenarios."""
import pytest
from src.formulation_scenarios import FormulationScenarioError, compare_formulation_scenarios


def inputs():
    ingredients = [
        {"name": "Corn", "price_per_kg": 1.0, "min_kg": 0, "max_kg": 100,
         "nutrients": {"protein": 0.08, "energy": 3300},
         "nutrient_units": {"protein": "fraction", "energy": "kcal/kg"}, "nutrient_basis": "as_fed"},
        {"name": "Soy", "price_per_kg": 2.0, "min_kg": 0, "max_kg": 100,
         "nutrients": {"protein": 0.48, "energy": 2400},
         "nutrient_units": {"protein": "fraction", "energy": "kcal/kg"}, "nutrient_basis": "as_fed"},
    ]
    formulation = {"batch_weight_kg": 100, "nutrients": {
        "protein": {"min": 0.2, "max": None, "unit": "fraction", "basis": "as_fed"},
        "energy": {"min": 3000, "max": None, "unit": "kcal/kg", "basis": "as_fed"}}}
    return ingredients, formulation


def test_baseline_and_price_scenarios_are_reoptimized():
    ingredients, formulation = inputs()
    report = compare_formulation_scenarios(ingredients, formulation, [
        {"scenario_id": "corn_up", "price_multipliers": {"Corn": 1.25}},
        {"scenario_id": "soy_discount", "price_overrides": {"Soy": 1.5}}])
    baseline, corn_up, soy_discount = report["scenarios"]
    assert report["status"] == "compared"
    assert report["scenario_count"] == 3
    assert all(item["status"] == "feasible" for item in report["scenarios"])
    assert corn_up["ingredient_cost"] >= baseline["ingredient_cost"]
    assert corn_up["ingredient_quantity_changes"]["Corn"]["change_kg"] <= 1e-6
    assert soy_discount["ingredient_cost"] <= baseline["ingredient_cost"]
    assert soy_discount["ingredient_quantity_changes"]["Soy"]["change_kg"] >= -1e-6


def test_availability_cap_changes_solution_and_can_make_scenario_infeasible():
    ingredients, formulation = inputs()
    report = compare_formulation_scenarios(ingredients, formulation, [
        {"scenario_id": "corn_limited", "max_inclusion_kg": {"Corn": 60}},
        {"scenario_id": "soy_unavailable", "max_inclusion_kg": {"Soy": 0}}])
    assert report["scenarios"][1]["status"] == "feasible"
    assert report["scenarios"][1]["quantities_kg"]["Corn"] <= 60 + 1e-6
    assert report["scenarios"][2]["status"] == "infeasible"
    assert report["infeasible_scenario_count"] == 1


def test_rejects_unknown_ingredient_and_conflicting_price_inputs():
    ingredients, formulation = inputs()
    with pytest.raises(FormulationScenarioError, match="unknown ingredients"):
        compare_formulation_scenarios(ingredients, formulation, [
            {"scenario_id": "bad", "price_overrides": {"Wheat": 1}}])
    with pytest.raises(FormulationScenarioError, match="both a price multiplier"):
        compare_formulation_scenarios(ingredients, formulation, [
            {"scenario_id": "bad", "price_multipliers": {"Corn": 1.1}, "price_overrides": {"Corn": 1.2}}])


@pytest.mark.parametrize("bad", [True, "1.1", 0, -1, float("nan")])
def test_rejects_invalid_price_multiplier(bad):
    ingredients, formulation = inputs()
    with pytest.raises(FormulationScenarioError):
        compare_formulation_scenarios(ingredients, formulation, [
            {"scenario_id": "bad", "price_multipliers": {"Corn": bad}}])


def test_rejects_availability_cap_outside_configured_bounds():
    ingredients, formulation = inputs()
    ingredients[0]["min_kg"] = 10
    with pytest.raises(FormulationScenarioError, match="below its configured minimum"):
        compare_formulation_scenarios(ingredients, formulation, [
            {"scenario_id": "bad", "max_inclusion_kg": {"Corn": 5}}])
    with pytest.raises(FormulationScenarioError, match="cannot exceed its configured maximum"):
        compare_formulation_scenarios(ingredients, formulation, [
            {"scenario_id": "bad", "max_inclusion_kg": {"Corn": 101}}])


def test_does_not_mutate_caller_inputs():
    ingredients, formulation = inputs()
    original = repr(ingredients), repr(formulation)
    compare_formulation_scenarios(ingredients, formulation, [
        {"scenario_id": "corn_up", "price_multipliers": {"Corn": 1.1}}])
    assert (repr(ingredients), repr(formulation)) == original


def test_rejects_infeasible_baseline():
    ingredients, formulation = inputs()
    formulation["nutrients"]["protein"]["min"] = 0.9
    with pytest.raises(FormulationScenarioError, match="Baseline formulation must be feasible"):
        compare_formulation_scenarios(ingredients, formulation, [])
