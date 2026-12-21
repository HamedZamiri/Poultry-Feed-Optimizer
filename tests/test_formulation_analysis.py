"""Tests for explainable formulation analysis."""
import pytest
from src.formulation_analysis import FormulationAnalysisError, analyze_formulation


def sample_inputs():
    ingredients = [
        {"name": "Corn", "price_per_kg": 1.0, "min_kg": 0, "max_kg": 100,
         "nutrient_analyses": {"lysine_sid": {"value": 5.0, "unit": "g/kg", "basis": "as_fed", "result_type": "measured"}}},
        {"name": "Soy", "price_per_kg": 2.0, "min_kg": 0, "max_kg": 100,
         "nutrient_analyses": {"lysine_sid": {"value": 20.0, "unit": "g/kg", "basis": "as_fed", "result_type": "predicted"}}},
    ]
    constraints = {"lysine_sid": {"min": 10.0, "max": 12.0, "unit": "g/kg", "basis": "as_fed"}}
    return ingredients, constraints, {"Corn": 200 / 3, "Soy": 100 / 3}


def test_reports_margins_contributions_cost_shares_and_evidence():
    ingredients, constraints, quantities = sample_inputs()
    report = analyze_formulation(ingredients, constraints, quantities, batch_weight_kg=100)
    nutrient = report["nutrients"]["lysine_sid"]
    assert report["status"] == "analyzed"
    assert nutrient["achieved"] == pytest.approx(10)
    assert nutrient["minimum_margin"] == pytest.approx(0)
    assert nutrient["maximum_margin"] == pytest.approx(2)
    assert nutrient["binding_sides"] == ["minimum"]
    assert nutrient["contributions"][0]["contribution"] == pytest.approx(10 / 3)
    assert sum(x["contribution_share_pct"] for x in nutrient["contributions"]) == pytest.approx(100)
    assert report["ingredient_cost"] == pytest.approx(400 / 3)
    assert sum(x["cost_share_pct"] for x in report["ingredients"]) == pytest.approx(100)
    assert nutrient["analysis_evidence_counts"] == {"measured": 1, "predicted": 1, "calculated": 0}
    assert report["warnings"]


def test_reports_both_sides_as_binding_for_a_narrow_range():
    ingredients, constraints, quantities = sample_inputs()
    constraints["lysine_sid"] = {"min": 10, "max": 10.0001, "unit": "g/kg", "basis": "as_fed"}
    report = analyze_formulation(ingredients, constraints, quantities, batch_weight_kg=100)
    assert report["nutrients"]["lysine_sid"]["binding_sides"] == ["minimum", "maximum"]


def test_zero_cost_has_no_division_by_zero():
    ingredients, constraints, quantities = sample_inputs()
    for item in ingredients:
        item["price_per_kg"] = 0
    report = analyze_formulation(ingredients, constraints, quantities, batch_weight_kg=100)
    assert report["ingredient_cost"] == 0
    assert all(item["cost_share_pct"] is None for item in report["ingredients"])


@pytest.mark.parametrize("bad", [True, "100", float("nan"), float("inf")])
def test_rejects_invalid_batch_weight(bad):
    ingredients, constraints, quantities = sample_inputs()
    with pytest.raises(FormulationAnalysisError):
        analyze_formulation(ingredients, constraints, quantities, batch_weight_kg=bad)


def test_rejects_unexpected_quantity_and_wrong_batch_mass():
    ingredients, constraints, quantities = sample_inputs()
    with pytest.raises(FormulationAnalysisError, match="Unexpected ingredient"):
        analyze_formulation(ingredients, constraints, {**quantities, "Other": 1}, batch_weight_kg=100)
    with pytest.raises(FormulationAnalysisError, match="total"):
        analyze_formulation(ingredients, constraints, {"Corn": 50, "Soy": 20}, batch_weight_kg=100)


def test_rejects_unit_or_basis_mismatch():
    ingredients, constraints, quantities = sample_inputs()
    ingredients[0]["nutrient_analyses"]["lysine_sid"]["unit"] = "mg/kg"
    with pytest.raises(FormulationAnalysisError, match="unit/basis"):
        analyze_formulation(ingredients, constraints, quantities, batch_weight_kg=100)


def test_flags_outside_constraint_instead_of_hiding_it():
    ingredients, constraints, quantities = sample_inputs()
    constraints["lysine_sid"]["min"] = 11
    report = analyze_formulation(ingredients, constraints, quantities, batch_weight_kg=100)
    assert report["nutrients"]["lysine_sid"]["status"] == "outside_constraints"
