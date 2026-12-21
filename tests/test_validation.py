"""Robustness tests: invalid input handling in QC, optimizer, and manufacturing."""
import copy
import math

import pytest

from src.manufacturing import (MANUFACTURING_STAGES, ManufacturingError, QC_QUANTITY_MATCH_ABS_TOLERANCE_KG, simulate_manufacturing)
from src.optimizer import InvalidInputError, optimize_feed
from src.quality_control import InvalidQCInputError, QualityControlError, validate_formulation

NAN, INF = float("nan"), float("inf")


@pytest.fixture
def sample():
    ingredients = [
        {"name": "Corn", "price_per_kg": .30, "nutrients": {"protein": .085, "energy": 3350}, "min_kg": 40, "max_kg": 65},
        {"name": "Soybean Meal", "price_per_kg": .55, "nutrients": {"protein": .465, "energy": 2450}, "min_kg": 20, "max_kg": 35},
        {"name": "Wheat", "price_per_kg": .32, "nutrients": {"protein": .12, "energy": 3150}, "min_kg": 0, "max_kg": 20},
        {"name": "Vegetable Oil", "price_per_kg": 1.10, "nutrients": {"protein": 0, "energy": 8800}, "min_kg": 0, "max_kg": 5},
    ]
    for item in ingredients:
        item["nutrient_units"] = {"protein": "fraction", "energy": "kcal/kg"}
        item["nutrient_basis"] = "as_fed"
    formulation = {"batch_weight_kg": 100, "nutrients": {"protein": {"min": .18, "unit": "fraction", "basis": "as_fed"},
                                                          "energy": {"min": 3000, "unit": "kcal/kg", "basis": "as_fed"}}}
    return ingredients, formulation


@pytest.fixture
def good(sample):
    ingredients, formulation = sample
    result = optimize_feed(ingredients, formulation)
    return ingredients, formulation, dict(result.quantities)


# ---------------------------------------------------------------- QC
@pytest.mark.parametrize("bad", [NAN, INF, -INF])
def test_qc_rejects_non_finite_quantity(good, bad):
    ingredients, formulation, q = good
    q["Corn"] = bad
    with pytest.raises(QualityControlError):
        validate_formulation(ingredients, formulation, q)


@pytest.mark.parametrize("bad", [NAN, INF, -INF])
def test_qc_rejects_non_finite_ingredient_values(good, bad):
    ingredients, formulation, q = good
    for path in (("price_per_kg",), ("nutrients", "energy"), ("min_kg",), ("max_kg",)):
        broken = copy.deepcopy(ingredients)
        target = broken[0]
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = bad
        with pytest.raises(QualityControlError):
            validate_formulation(broken, formulation, q)


@pytest.mark.parametrize("bad", [NAN, INF, -INF])
def test_qc_rejects_non_finite_nutrient_limits(good, bad):
    ingredients, formulation, q = good
    formulation["nutrients"]["energy"]["min"] = bad
    with pytest.raises(QualityControlError):
        validate_formulation(ingredients, formulation, q)


@pytest.mark.parametrize("tol", [0, -1e-6, NAN, INF, -INF, "1e-6", None, True])
def test_qc_rejects_invalid_tolerance(good, tol):
    ingredients, formulation, q = good
    with pytest.raises(QualityControlError):
        validate_formulation(ingredients, formulation, q, tolerance=tol)


def test_qc_invalid_tolerance_still_a_value_error(good):
    """Backward compatibility: a bad tolerance used to raise ValueError."""
    ingredients, formulation, q = good
    with pytest.raises(ValueError):
        validate_formulation(ingredients, formulation, q, tolerance=0)


@pytest.mark.parametrize("bad", [0, -5, NAN, INF, None, "100", True])
def test_qc_rejects_invalid_batch_weight(good, bad):
    ingredients, formulation, q = good
    formulation["batch_weight_kg"] = bad
    with pytest.raises(InvalidQCInputError):
        validate_formulation(ingredients, formulation, q)


def test_qc_rejects_missing_batch_weight(good):
    ingredients, formulation, q = good
    del formulation["batch_weight_kg"]
    with pytest.raises(InvalidQCInputError):
        validate_formulation(ingredients, formulation, q)


def test_qc_rejects_batch_weight_mismatch(good):
    ingredients, formulation, q = good
    q["Corn"] += 1.0
    with pytest.raises(QualityControlError, match="Batch weight"):
        validate_formulation(ingredients, formulation, q)


def test_qc_rejects_incomplete_quantities(good):
    ingredients, formulation, q = good
    del q["Wheat"]
    with pytest.raises(QualityControlError, match="do not match"):
        validate_formulation(ingredients, formulation, q)


def test_qc_rejects_unexpected_quantity_key(good):
    ingredients, formulation, q = good
    q["Mystery"] = 0.0
    with pytest.raises(QualityControlError):
        validate_formulation(ingredients, formulation, q)


@pytest.mark.parametrize("bad", [None, "56.8", [1], True, {}])
def test_qc_rejects_non_numeric_quantity(good, bad):
    ingredients, formulation, q = good
    q["Corn"] = bad
    with pytest.raises(QualityControlError):
        validate_formulation(ingredients, formulation, q)


@pytest.mark.parametrize("bad_q", [None, [], [1, 2, 3, 4], "abc", 5, {}])
def test_qc_rejects_invalid_quantities_structure(good, bad_q):
    ingredients, formulation, _ = good
    with pytest.raises(QualityControlError):
        validate_formulation(ingredients, formulation, bad_q)


@pytest.mark.parametrize("bad_ing", [None, [], "x", {}, [None], [1], [{"name": ""}]])
def test_qc_rejects_invalid_ingredient_structure(good, bad_ing):
    _, formulation, q = good
    with pytest.raises(QualityControlError):
        validate_formulation(bad_ing, formulation, q)


@pytest.mark.parametrize("bad_form", [None, [], "x", {}, {"batch_weight_kg": 100},
                                      {"batch_weight_kg": 100, "nutrients": {}},
                                      {"batch_weight_kg": 100, "nutrients": {"protein": {}}},
                                      {"batch_weight_kg": 100, "nutrients": {"protein": None}}])
def test_qc_rejects_invalid_formulation_structure(good, bad_form):
    ingredients, _, q = good
    with pytest.raises(QualityControlError):
        validate_formulation(ingredients, bad_form, q)


def test_qc_rejects_invalid_nutrient_bounds(good):
    ingredients, formulation, q = good
    formulation["nutrients"]["protein"] = {"min": .3, "max": .2, "unit": "fraction", "basis": "as_fed"}
    with pytest.raises(QualityControlError, match="min cannot exceed max"):
        validate_formulation(ingredients, formulation, q)
    formulation["nutrients"]["protein"] = {"min": -.1, "unit": "fraction", "basis": "as_fed"}
    with pytest.raises(QualityControlError, match="negative"):
        validate_formulation(ingredients, formulation, q)
    formulation["nutrients"]["protein"] = {"min": 18, "unit": "fraction", "basis": "as_fed"}
    with pytest.raises(QualityControlError, match="fraction"):
        validate_formulation(ingredients, formulation, q)


def test_qc_rejects_missing_nutrient_in_ingredient(good):
    ingredients, formulation, q = good
    del ingredients[1]["nutrients"]["protein"]
    with pytest.raises(QualityControlError, match="missing nutrient"):
        validate_formulation(ingredients, formulation, q)


def test_qc_rejects_duplicate_ingredient_names(good):
    ingredients, formulation, q = good
    ingredients.append(copy.deepcopy(ingredients[0]))
    with pytest.raises(QualityControlError, match="Duplicate"):
        validate_formulation(ingredients, formulation, q)


def test_qc_independently_detects_each_violation(good):
    ingredients, formulation, q = good
    # ingredient bound: Wheat above its max while total weight kept equal
    bad = dict(q); bad["Wheat"] += 5; bad["Corn"] -= 5
    with pytest.raises(QualityControlError, match="inclusion bounds"):
        validate_formulation(ingredients, formulation, bad)
    # negative quantity
    bad = dict(q); bad["Vegetable Oil"] = -1; bad["Corn"] += 1
    with pytest.raises(QualityControlError, match="negative"):
        validate_formulation(ingredients, formulation, bad)
    # nutrient minimum violated although weight and bounds are fine
    bad = {"Corn": 65.0, "Soybean Meal": 20.0, "Wheat": 15.0, "Vegetable Oil": 0.0}
    with pytest.raises(QualityControlError, match="below its minimum"):
        validate_formulation(ingredients, formulation, bad)
    # nutrient maximum violated
    formulation["nutrients"]["energy"]["max"] = 3050
    with pytest.raises(QualityControlError, match="exceeds its maximum"):
        validate_formulation(ingredients, formulation, q)


def test_qc_does_not_trust_optimizer_claims(good):
    """QC recomputes cost from raw data and ignores any claimed values."""
    ingredients, formulation, q = good
    report = validate_formulation(ingredients, formulation, q)
    expected = sum(q[i["name"]] * i["price_per_kg"] for i in ingredients)
    assert report["ingredient_cost"] == pytest.approx(expected)
    assert report["passed"] is True
    assert all(math.isfinite(v) for v in report["nutrient_values"].values())


def test_qc_overflowing_sum_is_not_a_pass(good):
    ingredients, formulation, q = good
    q = {k: 1e308 for k in q}
    with pytest.raises(QualityControlError):
        validate_formulation(ingredients, formulation, q)


# ------------------------------------------------------------- Optimizer
@pytest.mark.parametrize("bad", [NAN, INF, -INF, None, "100", True, [], {}])
def test_optimizer_rejects_bad_batch_weight(sample, bad):
    ingredients, formulation = sample
    formulation["batch_weight_kg"] = bad
    with pytest.raises(InvalidInputError):
        optimize_feed(ingredients, formulation)


@pytest.mark.parametrize("field", ["price_per_kg", "min_kg", "max_kg"])
@pytest.mark.parametrize("bad", [NAN, INF, -INF, "abc", True, [1]])
def test_optimizer_rejects_bad_ingredient_numbers(sample, field, bad):
    ingredients, formulation = sample
    ingredients[0][field] = bad
    with pytest.raises(InvalidInputError):
        optimize_feed(ingredients, formulation)


def test_optimizer_rejects_missing_or_negative_price(sample):
    ingredients, formulation = sample
    del ingredients[0]["price_per_kg"]
    with pytest.raises(InvalidInputError):
        optimize_feed(ingredients, formulation)
    ingredients[0]["price_per_kg"] = -0.1
    with pytest.raises(InvalidInputError):
        optimize_feed(ingredients, formulation)


def test_optimizer_rejects_inverted_ingredient_bounds(sample):
    ingredients, formulation = sample
    ingredients[0]["min_kg"], ingredients[0]["max_kg"] = 50, 10
    with pytest.raises(InvalidInputError):
        optimize_feed(ingredients, formulation)


@pytest.mark.parametrize("bad", [NAN, INF, -INF, -1, "x"])
def test_optimizer_rejects_bad_nutrient_values(sample, bad):
    ingredients, formulation = sample
    ingredients[0]["nutrients"]["protein"] = bad
    with pytest.raises(InvalidInputError):
        optimize_feed(ingredients, formulation)


def test_optimizer_rejects_missing_nutrient_profile(sample):
    ingredients, formulation = sample
    del ingredients[2]["nutrients"]["energy"]
    with pytest.raises(InvalidInputError):
        optimize_feed(ingredients, formulation)
    ingredients[2]["nutrients"] = None
    with pytest.raises(InvalidInputError):
        optimize_feed(ingredients, formulation)


@pytest.mark.parametrize("spec", [{"min": NAN}, {"max": INF}, {"min": -INF}, {"min": -1},
                                  {"min": .3, "max": .2}, {}, None, "x", {"min": 18, "unit": "fraction"}])
def test_optimizer_rejects_bad_nutrient_bounds(sample, spec):
    ingredients, formulation = sample
    formulation["nutrients"]["protein"] = spec
    with pytest.raises(InvalidInputError):
        optimize_feed(ingredients, formulation)


@pytest.mark.parametrize("bad_ing", [None, [], "x", {}, [None], [1], [{"name": "A"}]])
def test_optimizer_rejects_incomplete_ingredients(sample, bad_ing):
    _, formulation = sample
    with pytest.raises(InvalidInputError):
        optimize_feed(bad_ing, formulation)


@pytest.mark.parametrize("bad_form", [None, [], "x", {}, {"batch_weight_kg": 100},
                                      {"batch_weight_kg": 100, "nutrients": {}}])
def test_optimizer_rejects_incomplete_formulation(sample, bad_form):
    ingredients, _ = sample
    with pytest.raises(InvalidInputError):
        optimize_feed(ingredients, bad_form)


def test_optimizer_rejects_duplicate_names(sample):
    ingredients, formulation = sample
    ingredients[1]["name"] = "Corn"
    with pytest.raises(InvalidInputError):
        optimize_feed(ingredients, formulation)


def test_optimizer_detects_inconsistent_batch_limits(sample):
    ingredients, formulation = sample
    formulation["batch_weight_kg"] = 1000  # maxima total 125 kg
    with pytest.raises(InvalidInputError):
        optimize_feed(ingredients, formulation)
    formulation["batch_weight_kg"] = 10    # minima total 60 kg
    with pytest.raises(InvalidInputError):
        optimize_feed(ingredients, formulation)


def test_optimizer_still_reports_infeasible_nutrients(sample):
    from src.optimizer import OptimizationError
    ingredients, formulation = sample
    formulation["nutrients"]["energy"]["min"] = 9000
    with pytest.raises(OptimizationError):
        optimize_feed(ingredients, formulation)


def test_optimizer_accepts_integer_and_unbounded_max(sample):
    ingredients, formulation = sample
    ingredients[2]["max_kg"] = None
    result = optimize_feed(ingredients, formulation)
    assert sum(result.quantities.values()) == pytest.approx(100)


# --------------------------------------------------------- Manufacturing
@pytest.fixture
def qc_ok(good):
    ingredients, formulation, q = good
    return q, validate_formulation(ingredients, formulation, q)


@pytest.mark.parametrize("report", [{"passed": False}, {}, None, "passed", {"passed": 1}, {"passed": "yes"}, []])
def test_manufacturing_requires_successful_qc(qc_ok, report):
    q, _ = qc_ok
    with pytest.raises(ManufacturingError, match="quality control"):
        simulate_manufacturing(q, report)


@pytest.mark.parametrize("bad", [-1.0, NAN, INF, -INF, None, "5", True])
def test_manufacturing_rejects_bad_quantities(qc_ok, bad):
    q, qc = qc_ok
    q = dict(q); q["Corn"] = bad
    with pytest.raises(ManufacturingError):
        simulate_manufacturing(q, qc)


@pytest.mark.parametrize("bad_q", [{}, None, [], "x", {"Corn": 0.0}])
def test_manufacturing_rejects_bad_quantity_structure(qc_ok, bad_q):
    _, qc = qc_ok
    with pytest.raises(ManufacturingError):
        simulate_manufacturing(bad_q, qc)


def test_manufacturing_rejects_qc_report_for_other_batch(qc_ok):
    q, qc = qc_ok
    other = dict(qc); other["batch_weight_kg"] = 250.0
    with pytest.raises(ManufacturingError, match="batch weight"):
        simulate_manufacturing(q, other)


def test_manufacturing_rejects_unknown_fail_stage(qc_ok):
    q, qc = qc_ok
    with pytest.raises(ManufacturingError, match="Unknown stage"):
        simulate_manufacturing(q, qc, fail_at="Teleporting")


def test_manufacturing_full_success_path(qc_ok):
    q, qc = qc_ok
    log = simulate_manufacturing(q, qc)
    assert len(MANUFACTURING_STAGES) == 9
    assert [r["stage"] for r in log] == MANUFACTURING_STAGES
    assert all(r["status"] == "completed" for r in log)


@pytest.mark.parametrize("index,stage", list(enumerate(MANUFACTURING_STAGES)))
def test_manufacturing_stops_exactly_at_failed_stage(qc_ok, index, stage):
    q, qc = qc_ok
    with pytest.raises(ManufacturingError) as info:
        simulate_manufacturing(q, qc, fail_at=stage)
    log = info.value.log
    assert f"'{stage}'" in str(info.value)
    # every earlier stage completed, in order; the failing stage is last; nothing after it ran
    assert [r["stage"] for r in log] == MANUFACTURING_STAGES[: index + 1]
    assert all(r["status"] == "completed" for r in log[:-1])
    assert log[-1]["status"] == "failed"


def test_manufacturing_not_started_when_qc_fails(good):
    """Full pipeline: a failing QC prevents the simulation from starting."""
    ingredients, formulation, q = good
    q["Corn"] += 3.0
    with pytest.raises(QualityControlError):
        qc = validate_formulation(ingredients, formulation, q)
        simulate_manufacturing(q, qc)  # never reached


def test_end_to_end_success_path(sample):
    ingredients, formulation = sample
    result = optimize_feed(ingredients, formulation)
    qc = validate_formulation(ingredients, formulation, result.quantities)
    log = simulate_manufacturing(result.quantities, qc)
    assert qc["passed"] is True and len(log) == 9
    assert result.total_cost == pytest.approx(36.189474, abs=1e-5)


# ------------------------------------------------------------------ main
def test_main_runs_successfully(capsys):
    import json
    from src.main import main
    assert main() == 0
    report = json.loads(capsys.readouterr().out)
    assert report["status"] == "success"
    assert report["ingredient_cost"] == pytest.approx(36.189474, abs=1e-5)
    assert len(report["manufacturing"]) == 9


def test_main_reports_invalid_data(monkeypatch, capsys):
    import src.main as app
    monkeypatch.setattr(app, "load_json", lambda path: {"batch_weight_kg": NAN, "nutrients": {}}
                        if path.name == "formulation.json" else [])
    assert app.main() == 1
    assert capsys.readouterr().out.startswith("ERROR:")



def test_qc_report_contains_exact_validated_quantities(good):
    ingredients, formulation, q = good
    report = validate_formulation(ingredients, formulation, q)
    assert report["validated_quantities_kg"] == q
    assert report["validated_quantities_kg"] is not q


def test_manufacturing_rejects_same_weight_different_formulation(qc_ok):
    q, qc = qc_ok
    changed = dict(q)
    changed["Corn"] -= 1.0
    changed["Wheat"] += 1.0
    assert sum(changed.values()) == pytest.approx(sum(q.values()))
    with pytest.raises(ManufacturingError, match="differ from the QC-approved"):
        simulate_manufacturing(changed, qc)


def test_manufacturing_rejects_same_weight_nutrient_violation(qc_ok):
    q, qc = qc_ok
    # This alternative batch has the same 100 kg total, but lower protein.
    changed = {"Corn": 65.0, "Soybean Meal": 20.0, "Wheat": 15.0, "Vegetable Oil": 0.0}
    assert sum(changed.values()) == pytest.approx(sum(q.values()))
    with pytest.raises(ManufacturingError, match="differ from the QC-approved"):
        simulate_manufacturing(changed, qc)


def test_manufacturing_rejects_pass_flag_without_validated_quantities(qc_ok):
    q, qc = qc_ok
    incomplete = {"passed": True, "batch_weight_kg": qc["batch_weight_kg"]}
    with pytest.raises(ManufacturingError, match="validated_quantities_kg"):
        simulate_manufacturing(q, incomplete)


@pytest.mark.parametrize("change", ["missing", "additional"])
def test_manufacturing_rejects_changed_ingredient_names(qc_ok, change):
    q, qc = qc_ok
    changed = dict(q)
    if change == "missing":
        del changed["Wheat"]
    else:
        changed["Mystery"] = 0.0
    with pytest.raises(ManufacturingError):
        simulate_manufacturing(changed, qc)


@pytest.mark.parametrize(
    "delta,accepted",
    [
        (QC_QUANTITY_MATCH_ABS_TOLERANCE_KG / 2, True),
        (QC_QUANTITY_MATCH_ABS_TOLERANCE_KG * 2, False),
    ],
)
def test_manufacturing_quantity_comparison_tolerance(qc_ok, delta, accepted):
    q, qc = qc_ok
    changed = dict(q)
    changed["Corn"] += delta
    changed["Wheat"] -= delta
    if accepted:
        assert len(simulate_manufacturing(changed, qc)) == 9
    else:
        with pytest.raises(ManufacturingError, match="differ from the QC-approved"):
            simulate_manufacturing(changed, qc)


# --------------------------------------------------- Nutrient metadata contract
def test_qc_rejects_missing_nutrient_unit(good):
    ingredients, formulation, q = good
    del ingredients[0]["nutrient_units"]["protein"]
    with pytest.raises(InvalidQCInputError, match="unit"):
        validate_formulation(ingredients, formulation, q)


def test_qc_rejects_missing_formulation_basis(good):
    ingredients, formulation, q = good
    del formulation["nutrients"]["protein"]["basis"]
    with pytest.raises(InvalidQCInputError, match="basis"):
        validate_formulation(ingredients, formulation, q)


def test_qc_rejects_unit_mismatch(good):
    ingredients, formulation, q = good
    ingredients[0]["nutrient_units"]["energy"] = "MJ/kg"
    with pytest.raises(InvalidQCInputError, match="unit does not match"):
        validate_formulation(ingredients, formulation, q)


def test_qc_rejects_as_fed_dry_matter_mismatch(good):
    ingredients, formulation, q = good
    ingredients[0]["nutrient_basis"] = "dry_matter"
    with pytest.raises(InvalidQCInputError, match="basis does not match"):
        validate_formulation(ingredients, formulation, q)


def test_qc_rejects_fraction_above_one(good):
    ingredients, formulation, q = good
    ingredients[0]["nutrients"]["protein"] = 1.01
    with pytest.raises(InvalidQCInputError, match="valid range"):
        validate_formulation(ingredients, formulation, q)


def test_qc_rejects_unsupported_basis(good):
    ingredients, formulation, q = good
    formulation["nutrients"]["protein"]["basis"] = "wet_basis"
    with pytest.raises(InvalidQCInputError, match="basis"):
        validate_formulation(ingredients, formulation, q)


def test_qc_rejects_non_string_basis_without_type_error(good):
    ingredients, formulation, q = good
    formulation["nutrients"]["protein"]["basis"] = ["as_fed"]
    with pytest.raises(InvalidQCInputError, match="basis"):
        validate_formulation(ingredients, formulation, q)
