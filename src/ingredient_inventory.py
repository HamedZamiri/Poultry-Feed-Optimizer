"""Lot-level ingredient inventory ledger with quarantine and human-disposition gates.

Balances are derived from chronological receipt, disposition and issue events.
This is a software record, not a physical stock count, safety certification,
authorization service, or ERP/accounting system.
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping

from src.ingredient_intake import IngredientIntakeError, build_lot_intake_review
from src.ingredient_disposition import IngredientDispositionError, build_lot_disposition


class IngredientInventoryError(ValueError):
    """Raised when an inventory ledger is malformed or an issue is not permitted."""


def _text(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise IngredientInventoryError(f"{label} is required.")
    return value.strip()


def _timestamp(value: Any, label: str) -> datetime:
    if not isinstance(value, str):
        raise IngredientInventoryError(f"{label} must be a timezone-aware ISO-8601 timestamp.")
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise IngredientInventoryError(f"{label} must be a timezone-aware ISO-8601 timestamp.") from exc
    if result.tzinfo is None:
        raise IngredientInventoryError(f"{label} must be a timezone-aware ISO-8601 timestamp.")
    return result


def _quantity(value: Any, label: str) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise IngredientInventoryError(f"{label} must be a finite positive number in kg.")
    try:
        result = Decimal(str(value))
    except InvalidOperation as exc:
        raise IngredientInventoryError(f"{label} must be a finite positive number in kg.") from exc
    if not result.is_finite() or result <= 0:
        raise IngredientInventoryError(f"{label} must be a finite positive number in kg.")
    return result


def _iso_date(value: Any, label: str) -> date:
    if not isinstance(value, str):
        raise IngredientInventoryError(f"{label} must be an ISO date.")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise IngredientInventoryError(f"{label} must be an ISO date.") from exc


def evaluate_inventory_ledger(ledger: Any, *, as_of_date: str) -> dict[str, Any]:
    """Validate an append-ordered event ledger and derive stock by ingredient lot.

    Event types:
      receipt: creates quarantined stock;
      disposition: validates a human intake decision for the exact receipt;
      issue: consumes available stock only.

    Version 1 intentionally supports one receipt event and one final disposition
    per lot. Corrections, returns, transfers and adjustments need separately
    modelled audited event types rather than editing history.
    """
    evaluated_on = _iso_date(as_of_date, "as_of_date")
    if not isinstance(ledger, Mapping) or ledger.get("schema_version") != 1:
        raise IngredientInventoryError("ledger must be an object with schema_version 1.")
    events = ledger.get("events")
    if not isinstance(events, list) or not events:
        raise IngredientInventoryError("ledger.events must be a non-empty list.")

    lots: dict[tuple[str, str], dict[str, Any]] = {}
    seen_event_ids: set[str] = set()
    seen_receipt_ids: set[str] = set()
    previous_at: datetime | None = None

    for index, event in enumerate(events):
        label = f"events[{index}]"
        if not isinstance(event, Mapping):
            raise IngredientInventoryError(f"{label} must be an object.")
        event_id = _text(event.get("event_id"), f"{label}.event_id")
        if event_id in seen_event_ids:
            raise IngredientInventoryError(f"Duplicate event_id '{event_id}'.")
        seen_event_ids.add(event_id)
        event_type = event.get("event_type")
        if event_type not in {"receipt", "disposition", "issue"}:
            raise IngredientInventoryError(f"{label}.event_type must be receipt, disposition, or issue.")
        occurred_at = _timestamp(event.get("occurred_at"), f"{label}.occurred_at")
        if occurred_at.date() > evaluated_on:
            raise IngredientInventoryError(f"{label}.occurred_at is after as_of_date.")
        if previous_at is not None and occurred_at < previous_at:
            raise IngredientInventoryError("Ledger events must be in chronological order.")
        previous_at = occurred_at
        actor = _text(event.get("actor"), f"{label}.actor")

        if event_type == "receipt":
            ingredient_id = _text(event.get("ingredient_id"), f"{label}.ingredient_id")
            lot_id = _text(event.get("lot_id"), f"{label}.lot_id")
            receipt_id = _text(event.get("receipt_id"), f"{label}.receipt_id")
            lot_key = (ingredient_id, lot_id)
            if lot_key in lots:
                raise IngredientInventoryError(f"Lot '{ingredient_id}/{lot_id}' has more than one receipt event in schema version 1.")
            if receipt_id in seen_receipt_ids:
                raise IngredientInventoryError(f"Duplicate receipt_id '{receipt_id}'.")
            seen_receipt_ids.add(receipt_id)
            supplier_id = _text(event.get("supplier_id"), f"{label}.supplier_id")
            location = _text(event.get("location"), f"{label}.location")
            quantity = _quantity(event.get("quantity_kg"), f"{label}.quantity_kg")
            expiry = event.get("expiry_date")
            if expiry is not None:
                expiry = _iso_date(expiry, f"{label}.expiry_date")
                if expiry < occurred_at.date():
                    raise IngredientInventoryError(f"{label}.expiry_date cannot precede receipt.")
            lots[lot_key] = {
                "ingredient_id": ingredient_id,
                "lot_id": lot_id,
                "receipt_id": receipt_id,
                "supplier_id": supplier_id,
                "location": location,
                "receipt_quantity": quantity,
                "expiry_date": expiry,
                "received_at": occurred_at,
                "receipt_actor": actor,
                "disposition": None,
                "disposition_at": None,
                "issued_quantity": Decimal("0"),
                "issues": [],
            }
            continue

        ingredient_id = _text(event.get("ingredient_id"), f"{label}.ingredient_id")
        lot_id = _text(event.get("lot_id"), f"{label}.lot_id")
        lot = lots.get((ingredient_id, lot_id))
        if lot is None:
            raise IngredientInventoryError(f"{label} references lot '{ingredient_id}/{lot_id}' before its receipt.")
        if occurred_at < lot["received_at"]:
            raise IngredientInventoryError(f"{label}.occurred_at cannot precede receipt.")

        if event_type == "disposition":
            if lot["disposition"] is not None:
                raise IngredientInventoryError(f"Lot '{lot_id}' already has a disposition event.")
            dossier = event.get("dossier")
            intake_review = event.get("intake_review")
            raw_disposition = event.get("disposition")
            if not isinstance(dossier, Mapping) or not isinstance(intake_review, Mapping) or not isinstance(raw_disposition, Mapping):
                raise IngredientInventoryError(f"{label} must contain dossier, intake_review, and disposition objects.")
            try:
                intake_report = build_lot_intake_review(dossier, intake_review)
                disposition_report = build_lot_disposition(dossier, intake_report, raw_disposition)
            except (IngredientIntakeError, IngredientDispositionError) as exc:
                raise IngredientInventoryError(f"{label} human disposition validation failed: {exc}") from exc
            supplier = dossier.get("supplier", {})
            dossier_receipt_date = _iso_date(dossier.get("receipt_date"), f"{label}.dossier.receipt_date")
            intake_received_at = _timestamp(intake_report["received_at"], f"{label}.intake_review.received_at")
            if (
                disposition_report["ingredient_id"] != lot["ingredient_id"]
                or disposition_report["lot_id"] != lot_id
                or intake_report["receipt_id"] != lot["receipt_id"]
                or supplier.get("supplier_id") != lot["supplier_id"]
                or dossier_receipt_date != lot["received_at"].date()
                or intake_received_at != lot["received_at"]
            ):
                raise IngredientInventoryError(f"{label} dossier/intake/disposition identity does not match inventory receipt.")
            if occurred_at < _timestamp(disposition_report["decided_at"], f"{label}.disposition.decided_at"):
                raise IngredientInventoryError(f"{label}.occurred_at cannot precede the human decision timestamp.")
            lot["disposition"] = disposition_report
            lot["disposition_at"] = occurred_at
            lot["disposition_actor"] = actor
            continue

        quantity = _quantity(event.get("quantity_kg"), f"{label}.quantity_kg")
        reference = _text(event.get("reference"), f"{label}.reference")
        if lot["disposition"] is None:
            raise IngredientInventoryError(f"Lot '{lot_id}' is quarantined; no human disposition is recorded.")
        if lot["disposition"]["decision"] != "accepted_for_use":
            raise IngredientInventoryError(
                f"Lot '{lot_id}' is blocked by human disposition '{lot['disposition']['decision']}'."
            )
        if occurred_at < lot["disposition_at"]:
            raise IngredientInventoryError(f"{label}.occurred_at cannot precede human disposition.")
        if lot["expiry_date"] is not None and occurred_at.date() > lot["expiry_date"]:
            raise IngredientInventoryError(f"Lot '{lot_id}' was expired at the issue event.")
        new_issued = lot["issued_quantity"] + quantity
        if new_issued > lot["receipt_quantity"]:
            raise IngredientInventoryError(
                f"Issue exceeds received stock for lot '{lot_id}' (available before issue: "
                f"{lot['receipt_quantity'] - lot['issued_quantity']} kg)."
            )
        lot["issued_quantity"] = new_issued
        lot["issues"].append({
            "event_id": event_id,
            "quantity_kg": quantity,
            "occurred_at": occurred_at,
            "actor": actor,
            "reference": reference,
        })

    lot_reports = []
    for lot in lots.values():
        balance = lot["receipt_quantity"] - lot["issued_quantity"]
        expired = lot["expiry_date"] is not None and evaluated_on > lot["expiry_date"]
        if lot["disposition"] is None:
            status = "quarantined_pending_human_disposition"
        elif lot["disposition"]["decision"] != "accepted_for_use":
            status = "blocked_by_human_disposition"
        elif expired:
            status = "expired"
        elif balance <= 0:
            status = "depleted"
        else:
            status = "available"
        lot_reports.append({
            "ingredient_id": lot["ingredient_id"],
            "lot_id": lot["lot_id"],
            "receipt_id": lot["receipt_id"],
            "supplier_id": lot["supplier_id"],
            "sample_id": lot["disposition"]["sample_id"] if lot["disposition"] else None,
            "location": lot["location"],
            "receipt_quantity_kg": float(lot["receipt_quantity"]),
            "issued_quantity_kg": float(lot["issued_quantity"]),
            "book_balance_kg": float(balance),
            "expiry_date": lot["expiry_date"].isoformat() if lot["expiry_date"] else None,
            "inventory_status": status,
            "available_to_issue_kg": float(balance) if status == "available" else 0.0,
            "human_disposition": (
                {
                    "decision_id": lot["disposition"]["decision_id"],
                    "decision": lot["disposition"]["decision"],
                    "decided_by": lot["disposition"]["decided_by"],
                    "decided_at": lot["disposition"]["decided_at"],
                    "authorization_status": lot["disposition"]["authorization_status"],
                }
                if lot["disposition"] else None
            ),
            "issue_events": [
                {
                    "event_id": item["event_id"],
                    "quantity_kg": float(item["quantity_kg"]),
                    "occurred_at": item["occurred_at"].isoformat(),
                    "actor": item["actor"],
                    "reference": item["reference"],
                }
                for item in lot["issues"]
            ],
        })

    by_ingredient: dict[str, Decimal] = {}
    for item in lot_reports:
        if item["inventory_status"] == "available":
            by_ingredient[item["ingredient_id"]] = (
                by_ingredient.get(item["ingredient_id"], Decimal("0"))
                + Decimal(str(item["available_to_issue_kg"]))
            )
    return {
        "schema_version": 1,
        "as_of_date": evaluated_on.isoformat(),
        "currency": None,
        "quantity_unit": "kg",
        "lot_count": len(lot_reports),
        "available_lot_count": sum(1 for item in lot_reports if item["inventory_status"] == "available"),
        "quarantined_lot_count": sum(1 for item in lot_reports if item["inventory_status"] == "quarantined_pending_human_disposition"),
        "blocked_or_expired_lot_count": sum(1 for item in lot_reports if item["inventory_status"] in {"blocked_by_human_disposition", "expired"}),
        "depleted_lot_count": sum(1 for item in lot_reports if item["inventory_status"] == "depleted"),
        "available_by_ingredient_kg": {key: float(value) for key, value in sorted(by_ingredient.items())},
        "lots": lot_reports,
        "notice": (
            "Derived book inventory from the supplied event ledger only. A recorded human acceptance is not independently authenticated. "
            "Physical stock, safety, regulatory conformity, software release, warehouse controls and ERP/accounting balances are not verified."
        ),
    }
