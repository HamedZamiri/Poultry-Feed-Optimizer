"""Tests for versioned ingredient catalogue and explicit sample selection."""
import copy
import pytest

from src.ingredient_catalog import (
    IngredientCatalogError,
    build_selected_ingredient_matrix,
    validate_catalog,
)

SOURCE = {
    "publisher": "Example laboratory",
    "document_title": "Example feed analysis report",
    "edition": "2026",
    "page_or_table": "Table 1",
    "url": "https://example.org/report.pdf",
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
    }
}


def sample(sample_id, value, sampled_at="2026-10-01"):
    return {
        "sample_id": sample_id,
        "sampled_at": sampled_at,
        "moisture_fraction": 0.125,
        "laboratory": "Example laboratory",
        "analysis_report": {
            "report_id": "LAB-2026-001",
            "analysis_date": "2026-10-05",
            "report_reference": "Example laboratory report",
            "report_uri": "https://example.org/report.pdf",
        },
        "supplier": "Example supplier",
        "lot_id": "LOT-001",
        "nutrient_analyses": {
            "lysine_sid": {
                "value": value,
                "analysis_method": "Synthetic reference method for tests",
                "result_type": "measured",
                "laboratory_report_id": "LAB-2026-001",
                "unit": "g/kg",
                "basis": "as_fed",
                "analytical_form": "digestible",
                "digestibility_method": "SID",
                "energy_system": None,
                "source": copy.deepcopy(SOURCE),
            }
        },
    }


def catalog():
    return {
        "schema_version": 1,
        "ingredients": [
            {
                "ingredient_id": "corn",
                "name": "Corn",
                "price_per_kg": 0.30,
                "price_currency": "USD",
                "price_as_of": "2026-12-01",
                "price_source": {"provider": "Example supplier", "reference": "Quote Q-001", "retrieved_at": "2026-12-02T10:00:00Z"},
                "inclusion_bounds_kg": {"min": 0, "max": 60},
                "samples": [sample("corn-2026-10", 2.1), sample("corn-2026-11", 2.2, "2026-11-01")],
            },
            {
                "ingredient_id": "soybean_meal",
                "name": "Soybean Meal",
                "price_per_kg": 0.55,
                "price_currency": "USD",
                "price_as_of": "2026-12-01",
                "price_source": {"provider": "Example supplier", "reference": "Quote Q-002", "retrieved_at": "2026-12-02T10:00:00Z"},
                "inclusion_bounds_kg": {"min": 10, "max": 40},
                "samples": [sample("sbm-2026-10", 27.0)],
            },
        ],
    }


def test_catalog_validates_and_preserves_multiple_samples():
    clean = validate_catalog(catalog())
    assert len(clean["ingredients"][0]["samples"]) == 2
    assert clean["ingredients"][0]["samples"][1]["sample_id"] == "corn-2026-11"


def test_explicit_sample_selection_builds_ingredient_matrix():
    matrix, metadata = build_selected_ingredient_matrix(
        catalog(),
        {"corn": "corn-2026-11", "soybean_meal": "sbm-2026-10"},
        REQUIREMENTS,
    )
    assert matrix[0]["nutrient_analyses"]["lysine_sid"]["value"] == 2.2
    assert metadata["corn"]["sample_id"] == "corn-2026-11"
    assert metadata["corn"]["moisture_fraction"] == 0.125
    assert metadata["corn"]["analysis_report"]["report_id"] == "LAB-2026-001"
    assert metadata["soybean_meal"]["lot_id"] == "LOT-001"


def test_sample_selection_never_implicitly_chooses_latest():
    with pytest.raises(IngredientCatalogError, match="exactly one sample"):
        build_selected_ingredient_matrix(catalog(), {"soybean_meal": "sbm-2026-10"}, REQUIREMENTS)


def test_sample_selection_rejects_unknown_sample():
    with pytest.raises(IngredientCatalogError, match="Unknown sample_id"):
        build_selected_ingredient_matrix(
            catalog(), {"corn": "not-a-sample", "soybean_meal": "sbm-2026-10"}, REQUIREMENTS
        )


@pytest.mark.parametrize("field,value", [
    ("sampled_at", "01/11/2026"),
    ("moisture_fraction", 1.0),
    ("moisture_fraction", -0.01),
    ("laboratory", ""),
])
def test_catalog_rejects_invalid_sample_metadata(field, value):
    data = catalog()
    data["ingredients"][0]["samples"][0][field] = value
    with pytest.raises(IngredientCatalogError):
        validate_catalog(data)


def test_catalog_rejects_duplicate_ingredient_and_sample_ids():
    data = catalog()
    data["ingredients"][1]["ingredient_id"] = "corn"
    with pytest.raises(IngredientCatalogError, match="duplicate ingredient_id"):
        validate_catalog(data)
    data = catalog()
    data["ingredients"][0]["samples"].append(copy.deepcopy(data["ingredients"][0]["samples"][0]))
    with pytest.raises(IngredientCatalogError, match="duplicate sample_id"):
        validate_catalog(data)



def test_catalog_rejects_mixed_price_currencies():
    data = catalog()
    data["ingredients"][1]["price_currency"] = "EUR"
    with pytest.raises(IngredientCatalogError, match="same currency"):
        build_selected_ingredient_matrix(
            data, {"corn": "corn-2026-10", "soybean_meal": "sbm-2026-10"}, REQUIREMENTS
        )


def test_catalog_requires_traceable_price_date_and_source():
    data = catalog()
    del data["ingredients"][0]["price_source"]["reference"]
    with pytest.raises(IngredientCatalogError, match="price_source.reference"):
        validate_catalog(data)
    data = catalog()
    data["ingredients"][0]["price_as_of"] = "not-a-date"
    with pytest.raises(IngredientCatalogError, match="price_as_of"):
        validate_catalog(data)

def test_catalog_rejects_missing_analysis_provenance_or_wrong_requirement():
    data = catalog()
    del data["ingredients"][0]["samples"][0]["nutrient_analyses"]["lysine_sid"]["source"]["publisher"]
    with pytest.raises(IngredientCatalogError, match="publisher"):
        build_selected_ingredient_matrix(
            data, {"corn": "corn-2026-10", "soybean_meal": "sbm-2026-10"}, REQUIREMENTS
        )


def test_catalog_requires_traceable_analysis_report():
    data = catalog()
    del data["ingredients"][0]["samples"][0]["analysis_report"]["report_id"]
    with pytest.raises(IngredientCatalogError, match="analysis_report.report_id"):
        validate_catalog(data)



def test_price_history_requires_explicit_active_quote_and_preserves_history():
    data = catalog()
    ingredient = data["ingredients"][0]
    active = {
        "quote_id": "corn-q-2026-12",
        "price_per_kg": ingredient["price_per_kg"],
        "price_currency": ingredient["price_currency"],
        "price_as_of": ingredient["price_as_of"],
        "price_source": copy.deepcopy(ingredient["price_source"]),
    }
    historical = {
        "quote_id": "corn-q-2026-11",
        "price_per_kg": 0.28,
        "price_currency": "USD",
        "price_as_of": "2026-11-01",
        "price_source": {
            "provider": "Example supplier",
            "reference": "Quote Q-OLD",
            "retrieved_at": "2026-11-02T10:00:00Z",
        },
    }
    ingredient["price_history"] = [historical, active]
    ingredient["selected_price_id"] = active["quote_id"]

    clean = validate_catalog(data)
    assert len(clean["ingredients"][0]["price_history"]) == 2
    assert clean["ingredients"][0]["selected_price_id"] == "corn-q-2026-12"

    matrix, metadata = build_selected_ingredient_matrix(
        data,
        {"corn": "corn-2026-11", "soybean_meal": "sbm-2026-10"},
        REQUIREMENTS,
    )
    assert matrix[0]["price_per_kg"] == 0.30
    assert metadata["corn"]["selected_price_id"] == "corn-q-2026-12"
    assert [q["quote_id"] for q in metadata["corn"]["price_history"]] == [
        "corn-q-2026-11", "corn-q-2026-12"
    ]


def test_price_history_rejects_missing_or_mismatched_active_quote():
    data = catalog()
    ingredient = data["ingredients"][0]
    quote = {
        "quote_id": "corn-q-1",
        "price_per_kg": 0.30,
        "price_currency": "USD",
        "price_as_of": "2026-12-01",
        "price_source": copy.deepcopy(ingredient["price_source"]),
    }
    ingredient["price_history"] = [quote]
    with pytest.raises(IngredientCatalogError, match="selected_price_id is required"):
        validate_catalog(data)

    ingredient["selected_price_id"] = "missing"
    with pytest.raises(IngredientCatalogError, match="does not match any"):
        validate_catalog(data)

    ingredient["selected_price_id"] = "corn-q-1"
    ingredient["price_per_kg"] = 0.31
    with pytest.raises(IngredientCatalogError, match="must exactly match"):
        validate_catalog(data)


def test_price_history_rejects_duplicate_quote_ids_and_bad_dates():
    data = catalog()
    ingredient = data["ingredients"][0]
    quote = {
        "quote_id": "corn-q-1",
        "price_per_kg": 0.30,
        "price_currency": "USD",
        "price_as_of": "2026-12-01",
        "price_source": copy.deepcopy(ingredient["price_source"]),
    }
    ingredient["price_history"] = [quote, copy.deepcopy(quote)]
    ingredient["selected_price_id"] = "corn-q-1"
    with pytest.raises(IngredientCatalogError, match="unique"):
        validate_catalog(data)

    ingredient["price_history"] = [dict(quote, price_as_of="yesterday")]
    with pytest.raises(IngredientCatalogError, match="ISO date"):
        validate_catalog(data)


@pytest.mark.parametrize("currency", ["US", "USDD", "U1D", " USD", "USD "])
def test_catalog_rejects_malformed_currency_codes(currency):
    data = catalog()
    data["ingredients"][0]["price_currency"] = currency
    with pytest.raises(IngredientCatalogError, match="3-letter alphabetic currency code"):
        validate_catalog(data)


def test_price_history_rejects_malformed_historical_currency_code():
    data = catalog()
    ingredient = data["ingredients"][0]
    quote = {
        "quote_id": "corn-q-1",
        "price_per_kg": ingredient["price_per_kg"],
        "price_currency": "U1D",
        "price_as_of": ingredient["price_as_of"],
        "price_source": copy.deepcopy(ingredient["price_source"]),
    }
    ingredient["price_history"] = [quote]
    ingredient["selected_price_id"] = quote["quote_id"]
    with pytest.raises(IngredientCatalogError, match="3-letter currency code"):
        validate_catalog(data)



def test_catalog_preserves_validated_optional_lab_report_fingerprint():
    data = catalog()
    fingerprint = {
        "sha256": "A" * 64,
        "byte_size": 4096,
        "original_filename": "LAB-2026-001.pdf",
        "captured_at": "2026-12-24T10:00:00+03:30",
        "captured_by": "QA reviewer",
    }
    data["ingredients"][0]["samples"][0]["analysis_report"]["document_integrity"] = fingerprint
    clean = validate_catalog(data)
    assert clean["ingredients"][0]["samples"][0]["analysis_report"]["document_integrity"] == {
        **fingerprint,
        "sha256": "a" * 64,
        "captured_at": "2026-12-24T10:00:00+03:30",
    }


@pytest.mark.parametrize("mutate,match", [
    (lambda x: x.update(sha256="invalid"), "64-character hexadecimal"),
    (lambda x: x.update(byte_size=0), "positive integer"),
    (lambda x: x.update(captured_at="2026-12-24T10:00:00"), "include a timezone"),
    (lambda x: x.update(captured_by=" "), "captured_by is required"),
])
def test_catalog_rejects_invalid_lab_report_fingerprint(mutate, match):
    data = catalog()
    fingerprint = {
        "sha256": "a" * 64,
        "byte_size": 4096,
        "original_filename": "LAB-2026-001.pdf",
        "captured_at": "2026-12-24T10:00:00+03:30",
        "captured_by": "QA reviewer",
    }
    mutate(fingerprint)
    data["ingredients"][0]["samples"][0]["analysis_report"]["document_integrity"] = fingerprint
    with pytest.raises(IngredientCatalogError, match=match):
        validate_catalog(data)



def test_catalog_rejects_measured_nutrient_linked_to_another_lab_report():
    data = catalog()
    data["ingredients"][0]["samples"][0]["nutrient_analyses"]["lysine_sid"]["laboratory_report_id"] = "UNRELATED-REPORT"
    with pytest.raises(IngredientCatalogError, match="must match analysis_report.report_id"):
        validate_catalog(data)


def test_catalog_rejects_measured_nutrient_without_lab_report_link():
    data = catalog()
    del data["ingredients"][0]["samples"][0]["nutrient_analyses"]["lysine_sid"]["laboratory_report_id"]
    with pytest.raises(IngredientCatalogError, match="must match analysis_report.report_id"):
        validate_catalog(data)
