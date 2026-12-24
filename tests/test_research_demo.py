"""Tests for the isolated reference-based research/demo runner."""
from copy import deepcopy
import json
from pathlib import Path

import pytest

from src.research_demo import ResearchDemoError, evaluate_research_demo


ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "examples" / "research-demo"


def load(name):
    return json.loads((DEMO / name).read_text(encoding="utf-8"))


@pytest.fixture
def bundle():
    return load("ingredients.json"), load("formulation.json"), load("provenance.json")


def test_demo_runs_and_reports_explicit_limitations(bundle):
    ingredients, formulation, provenance = bundle
    report = evaluate_research_demo(ingredients, formulation, provenance)
    assert report["status"] == "success"
    assert report["mode"] == "research_demo_only"
    assert report["quality_control"]["passed"] is True
    assert report["optimizer"]["batch_weight_kg"] == pytest.approx(100)
    assert sum(report["optimizer"]["quantities_kg"].values()) == pytest.approx(100)
    assert report["optimizer"]["nutrient_values"]["protein"] >= 0.18 - 1e-9
    assert report["optimizer"]["test_credit_code"] == "XTS"
    assert any("not a complete poultry diet" in note for note in report["notices"])


def test_demo_rejects_non_demo_mode(bundle):
    ingredients, formulation, provenance = bundle
    provenance["mode"] = "operational"
    with pytest.raises(ResearchDemoError, match="research_demo_only"):
        evaluate_research_demo(ingredients, formulation, provenance)


def test_demo_rejects_real_currency_or_unlabelled_price(bundle):
    ingredients, formulation, provenance = bundle
    provenance["price_assumptions"]["currency_code"] = "IRR"
    with pytest.raises(ResearchDemoError, match="XTS"):
        evaluate_research_demo(ingredients, formulation, provenance)
    provenance["price_assumptions"]["currency_code"] = "XTS"
    provenance["price_assumptions"]["values_are_fictional"] = False
    with pytest.raises(ResearchDemoError, match="fictional"):
        evaluate_research_demo(ingredients, formulation, provenance)


def test_demo_rejects_unlabelled_or_changed_nutrient_target(bundle):
    ingredients, formulation, provenance = bundle
    provenance["nutrient_mapping"]["target_status"] = "real_broiler_requirement"
    with pytest.raises(ResearchDemoError, match="algorithm-test"):
        evaluate_research_demo(ingredients, formulation, provenance)


def test_demo_rejects_extra_nutrients(bundle):
    ingredients, formulation, provenance = bundle
    formulation["nutrients"]["energy"] = {
        "min": 3000, "unit": "kcal/kg", "basis": "as_fed"
    }
    with pytest.raises(ResearchDemoError, match="exactly one nutrient"):
        evaluate_research_demo(ingredients, formulation, provenance)


def test_demo_rejects_changed_reference_value(bundle):
    ingredients, formulation, provenance = bundle
    ingredients[0]["nutrients"]["protein"] = 0.09
    with pytest.raises(ResearchDemoError, match="calculated provenance"):
        evaluate_research_demo(ingredients, formulation, provenance)


def test_demo_rejects_changed_price_or_bounds(bundle):
    ingredients, formulation, provenance = bundle
    ingredients[0]["price_per_kg"] = 100
    with pytest.raises(ResearchDemoError, match="price or inclusion"):
        evaluate_research_demo(ingredients, formulation, provenance)


def test_demo_does_not_mutate_inputs(bundle):
    ingredients, formulation, provenance = bundle
    before = deepcopy((ingredients, formulation, provenance))
    evaluate_research_demo(ingredients, formulation, provenance)
    assert (ingredients, formulation, provenance) == before
