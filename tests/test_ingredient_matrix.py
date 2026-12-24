"""Tests for source-attributed ingredient nutrient analyses."""
import copy
import pytest

from src.ingredient_matrix import (
    IngredientMatrixError,
    prepare_optimizer_inputs,
    validate_ingredient_matrix,
)

SOURCE = {
    "publisher": "Example laboratory",
    "document_title": "Example ingredient analysis report",
    "edition": "2026",
    "page_or_table": "Table 2",
    "url": "https://example.org/analysis.pdf",
    "retrieved_date": "2026-12-21",
}

REQUIREMENTS = {
    "lysine_sid": {
        "min": 8.0,
        "max": None,
        "unit": "g/kg",
        "basis": "as_fed",
        "analytical_form": "digestible",
        "digestibility_method": "SID",
        "energy_system": None,
    },
    "metabolizable_energy_amen": {
        "min": 2900,
        "max": 3200,
        "unit": "kcal/kg",
        "basis": "as_fed",
        "analytical_form": "metabolizable",
        "digestibility_method": None,
        "energy_system": "AMEn",
    },
}


def ingredient(name="Corn"):
    return {
        "name": name,
        "price_per_kg": 0.30,
        "min_kg": 0,
        "max_kg": 60,
        "nutrient_analyses": {
            "lysine_sid": {
                "value": 2.1,
                "analysis_method": "Synthetic reference method for tests",
                "result_type": "measured",
                "unit": "g/kg",
                "basis": "as_fed",
                "analytical_form": "digestible",
                "digestibility_method": "SID",
                "energy_system": None,
                "source": copy.deepcopy(SOURCE),
            },
            "metabolizable_energy_amen": {
                "value": 3300,
                "analysis_method": "Synthetic reference method for tests",
                "result_type": "measured",
                "unit": "kcal/kg",
                "basis": "as_fed",
                "analytical_form": "metabolizable",
                "digestibility_method": None,
                "energy_system": "AMEn",
                "source": copy.deepcopy(SOURCE),
            },
        },
    }


def test_valid_matrix_preserves_each_analysis_source_and_metadata():
    clean = validate_ingredient_matrix([ingredient()], REQUIREMENTS)
    assert clean[0]["nutrient_analyses"]["lysine_sid"]["value"] == 2.1
    assert clean[0]["nutrient_analyses"]["lysine_sid"]["digestibility_method"] == "SID"
    assert clean[0]["nutrient_analyses"]["metabolizable_energy_amen"]["energy_system"] == "AMEn"
    assert clean[0]["nutrient_analyses"]["lysine_sid"]["source"] == SOURCE


@pytest.mark.parametrize("field,value", [
    ("unit", "fraction"),
    ("basis", "dry_matter"),
    ("analytical_form", "total"),
    ("digestibility_method", "AID"),
])
def test_matrix_rejects_analysis_metadata_mismatch(field, value):
    data = ingredient()
    data["nutrient_analyses"]["lysine_sid"][field] = value
    with pytest.raises(IngredientMatrixError, match=field):
        validate_ingredient_matrix([data], REQUIREMENTS)


def test_matrix_rejects_missing_or_unrequested_nutrients():
    data = ingredient()
    del data["nutrient_analyses"]["lysine_sid"]
    with pytest.raises(IngredientMatrixError, match="do not match"):
        validate_ingredient_matrix([data], REQUIREMENTS)
    data = ingredient()
    data["nutrient_analyses"]["unrequested"] = copy.deepcopy(data["nutrient_analyses"]["lysine_sid"])
    with pytest.raises(IngredientMatrixError, match="do not match"):
        validate_ingredient_matrix([data], REQUIREMENTS)


@pytest.mark.parametrize("value", [-0.1, float("nan"), float("inf"), True, "2.1"])
def test_matrix_rejects_invalid_analysis_values(value):
    data = ingredient()
    data["nutrient_analyses"]["lysine_sid"]["value"] = value
    with pytest.raises(IngredientMatrixError):
        validate_ingredient_matrix([data], REQUIREMENTS)


def test_matrix_requires_independent_source_for_each_analysis():
    data = ingredient()
    del data["nutrient_analyses"]["lysine_sid"]["source"]["publisher"]
    with pytest.raises(IngredientMatrixError, match="publisher"):
        validate_ingredient_matrix([data], REQUIREMENTS)


def test_matrix_rejects_duplicate_ingredient_names():
    with pytest.raises(IngredientMatrixError, match="duplicate"):
        validate_ingredient_matrix([ingredient(), ingredient()], REQUIREMENTS)


def test_optimizer_adapter_maps_semantic_ids_and_preserves_units():
    rows, constraints = prepare_optimizer_inputs([ingredient()], REQUIREMENTS)
    assert rows[0]["nutrients"] == {
        "lysine_sid": 2.1,
        "metabolizable_energy_amen": 3300,
    }
    assert rows[0]["nutrient_units"]["lysine_sid"] == "g/kg"
    assert rows[0]["nutrient_basis"] == "as_fed"
    assert constraints["lysine_sid"]["min"] == 8.0
    assert constraints["metabolizable_energy_amen"]["max"] == 3200


def test_optimizer_adapter_rejects_mixed_analytical_bases():
    requirements = copy.deepcopy(REQUIREMENTS)
    requirements["metabolizable_energy_amen"]["basis"] = "dry_matter"
    data = ingredient()
    data["nutrient_analyses"]["metabolizable_energy_amen"]["basis"] = "dry_matter"
    with pytest.raises(IngredientMatrixError, match="one analytical basis"):
        prepare_optimizer_inputs([data], requirements)


def test_adapter_returns_defensive_copies():
    data = ingredient()
    clean = validate_ingredient_matrix([data], REQUIREMENTS)
    clean[0]["nutrient_analyses"]["lysine_sid"]["source"]["publisher"] = "mutated"
    assert data["nutrient_analyses"]["lysine_sid"]["source"]["publisher"] == "Example laboratory"


@pytest.mark.parametrize("result_type", ["measured", "predicted", "calculated"])
def test_matrix_preserves_result_type_and_method(result_type):
    data = ingredient()
    data["nutrient_analyses"]["lysine_sid"]["result_type"] = result_type
    clean = validate_ingredient_matrix([data], REQUIREMENTS)
    result = clean[0]["nutrient_analyses"]["lysine_sid"]
    assert result["result_type"] == result_type
    assert result["analysis_method"] == "Synthetic reference method for tests"


def test_matrix_rejects_missing_analysis_method_or_invalid_result_type():
    data = ingredient()
    del data["nutrient_analyses"]["lysine_sid"]["analysis_method"]
    with pytest.raises(IngredientMatrixError, match="analysis_method"):
        validate_ingredient_matrix([data], REQUIREMENTS)
    data = ingredient()
    data["nutrient_analyses"]["lysine_sid"]["result_type"] = "unknown"
    with pytest.raises(IngredientMatrixError, match="result_type"):
        validate_ingredient_matrix([data], REQUIREMENTS)



def test_matrix_rejects_literature_reference_as_a_lot_analysis():
    data = ingredient()
    data["nutrient_analyses"]["lysine_sid"]["result_type"] = "literature_reference"
    with pytest.raises(IngredientMatrixError, match="result_type"):
        validate_ingredient_matrix([data], REQUIREMENTS)



def test_matrix_preserves_optional_laboratory_report_link():
    data = ingredient()
    data["nutrient_analyses"]["lysine_sid"]["laboratory_report_id"] = "LAB-001"
    clean = validate_ingredient_matrix([data], REQUIREMENTS)
    assert clean[0]["nutrient_analyses"]["lysine_sid"]["laboratory_report_id"] == "LAB-001"


def test_matrix_rejects_malformed_optional_laboratory_report_link():
    data = ingredient()
    data["nutrient_analyses"]["lysine_sid"]["laboratory_report_id"] = " "
    with pytest.raises(IngredientMatrixError, match="laboratory_report_id"):
        validate_ingredient_matrix([data], REQUIREMENTS)
