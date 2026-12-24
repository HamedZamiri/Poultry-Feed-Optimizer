"""Tests for safe supplier quotation history updates."""
import copy
import json

import pytest

from src.supplier_price_history import (
    SupplierPriceHistoryError,
    append_supplier_price_quote,
    select_supplier_price_quote,
)
from src.supplier_price_cli import main


def make_catalog():
    return {
        "schema_version": 1,
        "ingredients": [{
            "ingredient_id": "corn",
            "name": "Corn",
            "price_per_kg": 100000,
            "price_currency": "IRR",
            "price_as_of": "2026-12-01",
            "price_source": {
                "provider": "Supplier A",
                "reference": "Invoice/quote 001",
                "retrieved_at": "2026-12-02T10:00:00Z",
            },
            "inclusion_bounds_kg": {"min": 0, "max": 100},
            "samples": [{
                "sample_id": "corn-sample-001",
                "sampled_at": "2026-11-25",
                "moisture_fraction": 0.12,
                "laboratory": "Laboratory A",
                "analysis_report": {
                    "report_id": "LAB-001",
                    "analysis_date": "2026-11-27",
                    "report_reference": "Report 001",
                    "report_uri": None,
                },
                "nutrient_analyses": {"crude_protein": {"value": 8.0}},
            }],
        }],
    }


def quote(quote_id="corn-q-002", price=110000, date="2026-12-10"):
    return {
        "quote_id": quote_id,
        "price_per_kg": price,
        "price_currency": "IRR",
        "price_as_of": date,
        "price_source": {
            "provider": "Supplier B",
            "reference": f"Quotation {quote_id}",
            "retrieved_at": "2026-12-11T09:30:00Z",
        },
    }


def test_append_quote_initializes_history_and_preserves_active_price():
    original = make_catalog()
    before = copy.deepcopy(original)
    result = append_supplier_price_quote(
        original,
        "corn",
        quote(),
        legacy_quote_id="corn-q-001",
    )
    ingredient = result["ingredients"][0]
    assert original == before
    assert ingredient["price_per_kg"] == 100000
    assert ingredient["selected_price_id"] == "corn-q-001"
    assert [item["quote_id"] for item in ingredient["price_history"]] == [
        "corn-q-001", "corn-q-002"
    ]


def test_append_quote_can_activate_new_price_explicitly():
    result = append_supplier_price_quote(
        make_catalog(),
        "corn",
        quote(),
        activate=True,
        legacy_quote_id="corn-q-001",
    )
    ingredient = result["ingredients"][0]
    assert ingredient["selected_price_id"] == "corn-q-002"
    assert ingredient["price_per_kg"] == 110000
    assert ingredient["price_as_of"] == "2026-12-10"
    assert ingredient["price_source"]["provider"] == "Supplier B"
    assert len(ingredient["price_history"]) == 2


def test_append_quote_to_existing_history_keeps_current_selection_by_default():
    initial = append_supplier_price_quote(
        make_catalog(), "corn", quote(), legacy_quote_id="corn-q-001"
    )
    later = quote("corn-q-003", 120000, "2026-12-15")
    result = append_supplier_price_quote(initial, "corn", later)
    ingredient = result["ingredients"][0]
    assert ingredient["selected_price_id"] == "corn-q-001"
    assert ingredient["price_per_kg"] == 100000
    assert len(ingredient["price_history"]) == 3


def test_append_quote_requires_legacy_id_and_rejects_duplicate_ids():
    with pytest.raises(SupplierPriceHistoryError, match="legacy_quote_id is required"):
        append_supplier_price_quote(make_catalog(), "corn", quote())
    initial = append_supplier_price_quote(
        make_catalog(), "corn", quote(), legacy_quote_id="corn-q-001"
    )
    with pytest.raises(SupplierPriceHistoryError, match="Duplicate quote_id"):
        append_supplier_price_quote(initial, "corn", quote())


def test_append_quote_rejects_unknown_ingredient_and_invalid_quote():
    with pytest.raises(SupplierPriceHistoryError, match="Unknown ingredient_id"):
        append_supplier_price_quote(
            make_catalog(), "wheat", quote(), legacy_quote_id="wheat-q-001"
        )
    with pytest.raises(SupplierPriceHistoryError, match="New supplier quotation is invalid"):
        append_supplier_price_quote(
            make_catalog(),
            "corn",
            quote(price=-1),
            legacy_quote_id="corn-q-001",
        )


def test_supplier_price_cli_writes_new_catalogue_without_overwriting(tmp_path):
    catalog_path = tmp_path / "catalog.json"
    quote_path = tmp_path / "quote.json"
    output_path = tmp_path / "out" / "catalog.updated.json"
    catalog_path.write_text(json.dumps(make_catalog()), encoding="utf-8")
    quote_path.write_text(json.dumps(quote()), encoding="utf-8")

    assert main([
        str(catalog_path),
        str(quote_path),
        "--output", str(output_path),
        "--ingredient-id", "corn",
        "--legacy-quote-id", "corn-q-001",
    ]) == 0
    updated = json.loads(output_path.read_text(encoding="utf-8"))
    assert len(updated["ingredients"][0]["price_history"]) == 2
    assert "inclusion_bounds_kg" in updated["ingredients"][0]
    assert "min_kg" not in updated["ingredients"][0]
    from src.ingredient_catalog import validate_catalog
    assert validate_catalog(updated)["ingredients"][0]["ingredient_id"] == "corn"

    assert main([
        str(catalog_path),
        str(quote_path),
        "--output", str(output_path),
        "--ingredient-id", "corn",
        "--legacy-quote-id", "corn-q-001",
    ]) == 1


def test_append_quote_rejects_unmodeled_fields_and_non_boolean_activation():
    with pytest.raises(SupplierPriceHistoryError, match="exactly quote_id"):
        append_supplier_price_quote(
            make_catalog(),
            "corn",
            dict(quote(), unmodeled_note="must not be silently discarded"),
            legacy_quote_id="corn-q-001",
        )
    with pytest.raises(SupplierPriceHistoryError, match="activate must be a boolean"):
        append_supplier_price_quote(
            make_catalog(),
            "corn",
            quote(),
            activate="yes",
            legacy_quote_id="corn-q-001",
        )



def test_select_existing_quote_changes_active_price_without_changing_history():
    initial = append_supplier_price_quote(
        make_catalog(), "corn", quote(), legacy_quote_id="corn-q-001"
    )
    before_history = copy.deepcopy(initial["ingredients"][0]["price_history"])
    result = select_supplier_price_quote(initial, "corn", "corn-q-002")
    ingredient = result["ingredients"][0]
    assert ingredient["selected_price_id"] == "corn-q-002"
    assert ingredient["price_per_kg"] == 110000
    assert ingredient["price_as_of"] == "2026-12-10"
    assert ingredient["price_history"] == before_history
    assert initial["ingredients"][0]["selected_price_id"] == "corn-q-001"


def test_select_quote_rejects_missing_history_or_unknown_quote():
    with pytest.raises(SupplierPriceHistoryError, match="no versioned price history"):
        select_supplier_price_quote(make_catalog(), "corn", "corn-q-001")
    initial = append_supplier_price_quote(
        make_catalog(), "corn", quote(), legacy_quote_id="corn-q-001"
    )
    with pytest.raises(SupplierPriceHistoryError, match="Unknown quote_id"):
        select_supplier_price_quote(initial, "corn", "not-found")


def test_supplier_price_cli_can_activate_retained_quote(tmp_path):
    initial = append_supplier_price_quote(
        make_catalog(), "corn", quote(), legacy_quote_id="corn-q-001"
    )
    catalog_path = tmp_path / "catalog.json"
    output_path = tmp_path / "selected.json"
    catalog_path.write_text(json.dumps(initial), encoding="utf-8")
    assert main([
        str(catalog_path),
        "--output", str(output_path),
        "--ingredient-id", "corn",
        "--select-quote-id", "corn-q-002",
    ]) == 0
    selected = json.loads(output_path.read_text(encoding="utf-8"))
    assert selected["ingredients"][0]["selected_price_id"] == "corn-q-002"
    assert selected["ingredients"][0]["price_per_kg"] == 110000
