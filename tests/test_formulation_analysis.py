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


def test_reports_ingredient_concentration_and_effective_count():
    ingredients, constraints, quantities = sample_inputs()
    report = analyze_formulation(ingredients, constraints, quantities, batch_weight_kg=100)
    concentration = report["ingredient_concentration"]
    assert concentration["active_ingredient_count"] == 2
    assert concentration["largest_ingredient"] == "Corn"
    assert concentration["largest_inclusion_share_pct"] == pytest.approx(200 / 3)
    assert concentration["top_three_inclusion_share_pct"] == pytest.approx(100)
    assert concentration["herfindahl_index_0_10000"] == pytest.approx((200 / 3) ** 2 + (100 / 3) ** 2)
    assert concentration["effective_ingredient_count"] == pytest.approx(1 / ((2 / 3) ** 2 + (1 / 3) ** 2))


def test_reports_nutrient_contribution_concentration():
    ingredients, constraints, quantities = sample_inputs()
    report = analyze_formulation(ingredients, constraints, quantities, batch_weight_kg=100)
    concentration = report["nutrients"]["lysine_sid"]["contribution_concentration"]
    assert concentration["active_source_count"] == 2
    assert concentration["largest_source"] == "Soy"
    assert concentration["top_three_source_share_pct"] == pytest.approx(100)
    assert concentration["herfindahl_index_0_10000"] == pytest.approx((1 / 3 * 100) ** 2 + (2 / 3 * 100) ** 2)


def test_zero_inclusion_ingredients_do_not_count_toward_concentration():
    ingredients, constraints, quantities = sample_inputs()
    quantities = {"Corn": 100, "Soy": 0}
    report = analyze_formulation(ingredients, constraints, quantities, batch_weight_kg=100)
    concentration = report["ingredient_concentration"]
    assert concentration["active_ingredient_count"] == 1
    assert concentration["effective_ingredient_count"] == pytest.approx(1)
    nutrient_concentration = report["nutrients"]["lysine_sid"]["contribution_concentration"]
    assert nutrient_concentration["active_source_count"] == 1
    assert nutrient_concentration["effective_source_count"] == pytest.approx(1)



def test_nutrient_contributions_retain_laboratory_report_link_when_available():
    ingredients, constraints, quantities = sample_inputs()
    ingredients[0]["nutrient_analyses"]["lysine_sid"]["laboratory_report_id"] = "LAB-CORN-001"
    report = analyze_formulation(ingredients, constraints, quantities, batch_weight_kg=100)
    contributions = report["nutrients"]["lysine_sid"]["contributions"]
    assert contributions[0]["laboratory_report_id"] == "LAB-CORN-001"
    assert "laboratory_report_id" not in contributions[1]
