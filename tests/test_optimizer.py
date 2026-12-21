"""Tests for optimizer, quality control, and manufacturing."""
import pytest
from src.manufacturing import ManufacturingError, MANUFACTURING_STAGES, simulate_manufacturing
from src.optimizer import InvalidInputError, OptimizationError, optimize_feed
from src.quality_control import QualityControlError, validate_formulation

@pytest.fixture
def sample():
    ingredients = [
        {"name":"Corn","price_per_kg":.30,"nutrients":{"protein":.085,"energy":3350},"min_kg":40,"max_kg":65},
        {"name":"Soybean Meal","price_per_kg":.55,"nutrients":{"protein":.465,"energy":2450},"min_kg":20,"max_kg":35},
        {"name":"Wheat","price_per_kg":.32,"nutrients":{"protein":.12,"energy":3150},"min_kg":0,"max_kg":20},
        {"name":"Vegetable Oil","price_per_kg":1.10,"nutrients":{"protein":0,"energy":8800},"min_kg":0,"max_kg":5},
    ]
    for item in ingredients:
        item["nutrient_units"] = {"protein": "fraction", "energy": "kcal/kg"}
        item["nutrient_basis"] = "as_fed"
    formulation = {"batch_weight_kg":100,"nutrients":{"protein":{"min":.18,"unit":"fraction","basis":"as_fed"},"energy":{"min":3000,"unit":"kcal/kg","basis":"as_fed"}}}
    return ingredients, formulation

def test_optimal_solution_and_cost(sample):
    ingredients, formulation = sample
    result = optimize_feed(ingredients, formulation)
    assert result.quantities["Corn"] == pytest.approx(56.842105, abs=1e-5)
    assert result.quantities["Soybean Meal"] == pytest.approx(23.157895, abs=1e-5)
    assert result.quantities["Wheat"] == pytest.approx(20)
    assert result.quantities["Vegetable Oil"] == pytest.approx(0)
    assert result.total_cost == pytest.approx(36.189474, abs=1e-5)
    assert result.batch_weight_kg == pytest.approx(100)

def test_independent_qc_and_nutrients(sample):
    ingredients, formulation = sample
    result = optimize_feed(ingredients, formulation)
    report = validate_formulation(ingredients, formulation, result.quantities)
    assert report["passed"]
    assert report["nutrient_values"]["protein"] >= .18 - 1e-8
    assert report["nutrient_values"]["energy"] >= 3000
    assert report["ingredient_cost"] == pytest.approx(result.total_cost)

def test_ingredient_bounds(sample):
    ingredients, formulation = sample
    result = optimize_feed(ingredients, formulation)
    for item in ingredients:
        assert item["min_kg"] <= result.quantities[item["name"]] <= item["max_kg"]

def test_infeasible_problem(sample):
    ingredients, formulation = sample
    formulation["nutrients"]["protein"]["min"] = .90
    with pytest.raises(OptimizationError):
        optimize_feed(ingredients, formulation)

def test_invalid_input(sample):
    ingredients, formulation = sample
    formulation["batch_weight_kg"] = -1
    with pytest.raises(InvalidInputError):
        optimize_feed(ingredients, formulation)

def test_nutrient_upper_bound(sample):
    ingredients, formulation = sample
    formulation["nutrients"]["energy"]["max"] = 3200
    result = optimize_feed(ingredients, formulation)
    assert result.nutrient_values["energy"] <= 3200 + 1e-6

def test_qc_rejects_bad_quantities(sample):
    ingredients, formulation = sample
    with pytest.raises(QualityControlError):
        validate_formulation(ingredients, formulation, {item["name"]:0 for item in ingredients})

def test_manufacturing_stages_and_failure(sample):
    ingredients, formulation = sample
    result = optimize_feed(ingredients, formulation)
    qc = validate_formulation(ingredients, formulation, result.quantities)
    log = simulate_manufacturing(result.quantities, qc)
    assert [row["stage"] for row in log] == MANUFACTURING_STAGES
    with pytest.raises(ManufacturingError):
        simulate_manufacturing(result.quantities, qc, fail_at="Pelleting")

def test_manufacturing_requires_qc(sample):
    ingredients, formulation = sample
    result = optimize_feed(ingredients, formulation)
    with pytest.raises(ManufacturingError):
        simulate_manufacturing(result.quantities, {"passed":False})


def test_optimizer_rejects_missing_unit(sample):
    ingredients, formulation = sample
    del formulation["nutrients"]["protein"]["unit"]
    with pytest.raises(InvalidInputError, match="unit"):
        optimize_feed(ingredients, formulation)


def test_optimizer_rejects_unit_mismatch(sample):
    ingredients, formulation = sample
    ingredients[0]["nutrient_units"]["energy"] = "MJ/kg"
    with pytest.raises(InvalidInputError, match="unit does not match"):
        optimize_feed(ingredients, formulation)


def test_optimizer_rejects_basis_mismatch(sample):
    ingredients, formulation = sample
    ingredients[0]["nutrient_basis"] = "dry_matter"
    with pytest.raises(InvalidInputError, match="basis does not match"):
        optimize_feed(ingredients, formulation)


def test_optimizer_rejects_fraction_above_one(sample):
    ingredients, formulation = sample
    ingredients[0]["nutrients"]["protein"] = 1.01
    with pytest.raises(InvalidInputError, match="valid range"):
        optimize_feed(ingredients, formulation)


def test_optimizer_rejects_non_string_basis(sample):
    ingredients, formulation = sample
    formulation["nutrients"]["protein"]["basis"] = ["as_fed"]
    with pytest.raises(InvalidInputError, match="basis"):
        optimize_feed(ingredients, formulation)
