"""Controlled append-only supplier quotation updates for ingredient catalogues."""
from __future__ import annotations

from copy import deepcopy
from typing import Any, Mapping

from src.ingredient_catalog import IngredientCatalogError, validate_catalog


class SupplierPriceHistoryError(ValueError):
    """Raised when a supplier quotation cannot be safely appended."""


def append_supplier_price_quote(
    catalog: Any,
    ingredient_id: str,
    quote: Mapping[str, Any],
    *,
    activate: bool = False,
    legacy_quote_id: str | None = None,
) -> dict[str, Any]:
    """Return a new catalogue with one quote appended; never mutate the input.

    When a catalogue has no history yet, the current active price is first
    retained as a legacy quote. The caller must supply its audit identifier.
    A newly appended quote becomes active only when activate=True.
    """
    try:
        clean = validate_catalog(catalog)
    except IngredientCatalogError as exc:
        raise SupplierPriceHistoryError(f"Existing catalogue is invalid: {exc}") from exc
    if not isinstance(ingredient_id, str) or not ingredient_id.strip():
        raise SupplierPriceHistoryError("ingredient_id must be a non-empty string.")
    if not isinstance(activate, bool):
        raise SupplierPriceHistoryError("activate must be a boolean.")
    if not isinstance(quote, Mapping):
        raise SupplierPriceHistoryError("quote must be an object.")
    required_quote_fields = {
        "quote_id", "price_per_kg", "price_currency", "price_as_of", "price_source"
    }
    if set(quote) != required_quote_fields:
        raise SupplierPriceHistoryError(
            "quote must contain exactly quote_id, price_per_kg, price_currency, price_as_of, and price_source."
        )
    quote_source = quote.get("price_source")
    if not isinstance(quote_source, Mapping) or set(quote_source) != {
        "provider", "reference", "retrieved_at"
    }:
        raise SupplierPriceHistoryError(
            "quote.price_source must contain exactly provider, reference, and retrieved_at."
        )
    result = deepcopy(catalog)
    ingredient = next(
        (item for item in result["ingredients"] if item["ingredient_id"] == ingredient_id),
        None,
    )
    if ingredient is None:
        raise SupplierPriceHistoryError(f"Unknown ingredient_id '{ingredient_id}'.")
    existing_history = ingredient.get("price_history")
    if existing_history is None:
        if not isinstance(legacy_quote_id, str) or not legacy_quote_id.strip():
            raise SupplierPriceHistoryError(
                "legacy_quote_id is required to preserve the current active price when starting price history."
            )
        if legacy_quote_id == quote.get("quote_id"):
            raise SupplierPriceHistoryError("legacy_quote_id and new quote_id must be different.")
        history = [{
            "quote_id": legacy_quote_id,
            "price_per_kg": ingredient["price_per_kg"],
            "price_currency": ingredient["price_currency"],
            "price_as_of": ingredient["price_as_of"],
            "price_source": deepcopy(ingredient["price_source"]),
        }]
        selected_price_id = legacy_quote_id
    else:
        if legacy_quote_id is not None:
            raise SupplierPriceHistoryError(
                "legacy_quote_id is only used when initializing history for a catalogue without price_history."
            )
        history = deepcopy(existing_history)
        selected_price_id = ingredient["selected_price_id"]
    quote_id = quote.get("quote_id")
    if not isinstance(quote_id, str) or not quote_id.strip():
        raise SupplierPriceHistoryError("quote.quote_id must be a non-empty operator-assigned identifier.")
    if any(item["quote_id"] == quote_id for item in history):
        raise SupplierPriceHistoryError(f"Duplicate quote_id '{quote_id}'.")
    history.append(deepcopy(dict(quote)))
    ingredient["price_history"] = history
    if activate:
        ingredient["selected_price_id"] = quote_id
        ingredient["price_per_kg"] = quote.get("price_per_kg")
        ingredient["price_currency"] = quote.get("price_currency")
        ingredient["price_as_of"] = quote.get("price_as_of")
        ingredient["price_source"] = deepcopy(quote.get("price_source"))
    else:
        ingredient["selected_price_id"] = selected_price_id
    try:
        validate_catalog(result)
    except IngredientCatalogError as exc:
        raise SupplierPriceHistoryError(f"New supplier quotation is invalid: {exc}") from exc
    return result



def select_supplier_price_quote(
    catalog: Any,
    ingredient_id: str,
    quote_id: str,
) -> dict[str, Any]:
    """Activate one previously retained quotation without changing history."""
    try:
        validate_catalog(catalog)
    except IngredientCatalogError as exc:
        raise SupplierPriceHistoryError(f"Existing catalogue is invalid: {exc}") from exc
    if not isinstance(ingredient_id, str) or not ingredient_id.strip():
        raise SupplierPriceHistoryError("ingredient_id must be a non-empty string.")
    if not isinstance(quote_id, str) or not quote_id.strip():
        raise SupplierPriceHistoryError("quote_id must be a non-empty string.")
    result = deepcopy(catalog)
    ingredient = next(
        (item for item in result["ingredients"] if item["ingredient_id"] == ingredient_id),
        None,
    )
    if ingredient is None:
        raise SupplierPriceHistoryError(f"Unknown ingredient_id '{ingredient_id}'.")
    history = ingredient.get("price_history")
    if not isinstance(history, list):
        raise SupplierPriceHistoryError(
            f"Ingredient '{ingredient_id}' has no versioned price history."
        )
    selected = next((item for item in history if item["quote_id"] == quote_id), None)
    if selected is None:
        raise SupplierPriceHistoryError(
            f"Unknown quote_id '{quote_id}' for ingredient '{ingredient_id}'."
        )
    ingredient["selected_price_id"] = quote_id
    ingredient["price_per_kg"] = selected["price_per_kg"]
    ingredient["price_currency"] = selected["price_currency"]
    ingredient["price_as_of"] = selected["price_as_of"]
    ingredient["price_source"] = deepcopy(selected["price_source"])
    try:
        validate_catalog(result)
    except IngredientCatalogError as exc:
        raise SupplierPriceHistoryError(f"Selected supplier quotation is invalid: {exc}") from exc
    return result
