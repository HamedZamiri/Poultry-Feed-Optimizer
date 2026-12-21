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
        if event_type not in {"receipt", "disposition", "issue", "transfer", "reservation", "reservation_release", "return", "adjustment"}:
            raise IngredientInventoryError(f"{label}.event_type is not a supported inventory event.")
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
                "location_balances": {location: quantity},
                "reservations": {},
                "receipt_quantity": quantity,
                "expiry_date": expiry,
                "received_at": occurred_at,
                "receipt_actor": actor,
                "disposition": None,
                "disposition_at": None,
                "issued_quantity": Decimal("0"),
                "issues": [],
                "issue_records": {},
                "transfers": [],
                "returns": [],
                "adjustments": [],
            }
            continue

        ingredient_id = _text(event.get("ingredient_id"), f"{label}.ingredient_id")
        lot_id = _text(event.get("lot_id"), f"{label}.lot_id")
        lot = lots.get((ingredient_id, lot_id))
        if lot is None:
            raise IngredientInventoryError(f"{label} references lot '{ingredient_id}/{lot_id}' before its receipt.")
        if occurred_at < lot["received_at"]:
            raise IngredientInventoryError(f"{label}.occurred_at cannot precede receipt.")

        if event_type == "transfer":
            source = _text(event.get("source_location"), f"{label}.source_location")
            destination = _text(event.get("destination_location"), f"{label}.destination_location")
            if source == destination:
                raise IngredientInventoryError(f"{label} source and destination locations must differ.")
            quantity = _quantity(event.get("quantity_kg"), f"{label}.quantity_kg")
            if lot["disposition"] is None or lot["disposition"]["decision"] != "accepted_for_use":
                raise IngredientInventoryError(f"Lot '{lot_id}' cannot be transferred before human acceptance.")
            if lot["expiry_date"] is not None and occurred_at.date() > lot["expiry_date"]:
                raise IngredientInventoryError(f"Lot '{lot_id}' cannot be transferred after expiry.")
            source_balance = lot["location_balances"].get(source, Decimal("0"))
            reserved = sum(item["remaining_kg"] for item in lot["reservations"].values() if item["location"] == source)
            if quantity > source_balance - reserved:
                raise IngredientInventoryError(f"{label} transfer exceeds unreserved stock at '{source}'.")
            lot["location_balances"][source] = source_balance - quantity
            lot["location_balances"][destination] = lot["location_balances"].get(destination, Decimal("0")) + quantity
            lot["transfers"].append({"event_id": event_id, "quantity_kg": quantity, "occurred_at": occurred_at, "actor": actor, "source_location": source, "destination_location": destination, "reference": _text(event.get("reference"), f"{label}.reference")})
            continue

        if event_type == "reservation":
            reservation_id = _text(event.get("reservation_id"), f"{label}.reservation_id")
            if reservation_id in lot["reservations"]:
                raise IngredientInventoryError(f"Duplicate reservation_id '{reservation_id}'.")
            location = _text(event.get("location"), f"{label}.location")
            order_reference = _text(event.get("order_reference"), f"{label}.order_reference")
            quantity = _quantity(event.get("quantity_kg"), f"{label}.quantity_kg")
            if lot["disposition"] is None or lot["disposition"]["decision"] != "accepted_for_use":
                raise IngredientInventoryError(f"Lot '{lot_id}' cannot be reserved before human acceptance.")
            if lot["expiry_date"] is not None and occurred_at.date() > lot["expiry_date"]:
                raise IngredientInventoryError(f"Lot '{lot_id}' cannot be reserved after expiry.")
            balance = lot["location_balances"].get(location, Decimal("0"))
            reserved = sum(item["remaining_kg"] for item in lot["reservations"].values() if item["location"] == location)
            if quantity > balance - reserved:
                raise IngredientInventoryError(f"{label} reservation exceeds unreserved stock at '{location}'.")
            lot["reservations"][reservation_id] = {"location": location, "order_reference": order_reference, "quantity_kg": quantity, "remaining_kg": quantity, "occurred_at": occurred_at, "actor": actor}
            continue

        if event_type == "reservation_release":
            reservation_id = _text(event.get("reservation_id"), f"{label}.reservation_id")
            reservation = lot["reservations"].get(reservation_id)
            if reservation is None:
                raise IngredientInventoryError(f"{label} references an unknown reservation.")
            quantity = _quantity(event.get("quantity_kg"), f"{label}.quantity_kg")
            if quantity > reservation["remaining_kg"]:
                raise IngredientInventoryError(f"{label} releases more than the remaining reservation.")
            reservation["remaining_kg"] -= quantity
            reservation.setdefault("releases", []).append({"event_id": event_id, "quantity_kg": quantity, "occurred_at": occurred_at, "actor": actor, "reference": _text(event.get("reference"), f"{label}.reference")})
            continue

        if event_type == "return":
            issue_event_id = _text(event.get("issue_event_id"), f"{label}.issue_event_id")
            issue_record = lot["issue_records"].get(issue_event_id)
            if issue_record is None:
                raise IngredientInventoryError(f"{label} references an unknown issue event.")
            quantity = _quantity(event.get("quantity_kg"), f"{label}.quantity_kg")
            if quantity > issue_record["returnable_kg"]:
                raise IngredientInventoryError(f"{label} return exceeds the unreturned quantity of its issue.")
            if lot["expiry_date"] is not None and occurred_at.date() > lot["expiry_date"]:
                raise IngredientInventoryError(f"Lot '{lot_id}' cannot be returned to usable stock after expiry.")
            location = _text(event.get("location"), f"{label}.location")
            issue_record["returnable_kg"] -= quantity
            lot["location_balances"][location] = lot["location_balances"].get(location, Decimal("0")) + quantity
            lot["returns"].append({"event_id": event_id, "issue_event_id": issue_event_id, "quantity_kg": quantity, "occurred_at": occurred_at, "actor": actor, "location": location, "reference": _text(event.get("reference"), f"{label}.reference")})
            continue

        if event_type == "adjustment":
            direction = event.get("direction")
            if direction not in {"increase", "decrease"}:
                raise IngredientInventoryError(f"{label}.direction must be increase or decrease.")
            location = _text(event.get("location"), f"{label}.location")
            quantity = _quantity(event.get("quantity_kg"), f"{label}.quantity_kg")
            reason = _text(event.get("reason"), f"{label}.reason")
            approved_by = _text(event.get("approved_by"), f"{label}.approved_by")
            authorization_reference = _text(event.get("authorization_reference"), f"{label}.authorization_reference")
            source_reference = _text(event.get("source_reference"), f"{label}.source_reference")
            balance = lot["location_balances"].get(location, Decimal("0"))
            reserved = sum(item["remaining_kg"] for item in lot["reservations"].values() if item["location"] == location)
            if direction == "decrease":
                if quantity > balance - reserved:
                    raise IngredientInventoryError(f"{label} decrease would consume reserved or unavailable stock.")
                lot["location_balances"][location] = balance - quantity
            else:
                lot["location_balances"][location] = balance + quantity
            lot["adjustments"].append({"event_id": event_id, "direction": direction, "quantity_kg": quantity, "occurred_at": occurred_at, "actor": actor, "approved_by": approved_by, "authorization_reference": authorization_reference, "source_reference": source_reference, "reason": reason, "location": location})
            continue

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
        location = _text(event.get("location", lot["location"]), f"{label}.location")
        if lot["disposition"] is None:
            raise IngredientInventoryError(f"Lot '{lot_id}' is quarantined; no human disposition is recorded.")
        if lot["disposition"]["decision"] != "accepted_for_use":
            raise IngredientInventoryError(f"Lot '{lot_id}' is blocked by human disposition '{lot['disposition']['decision']}'.")
        if occurred_at < lot["disposition_at"]:
            raise IngredientInventoryError(f"{label}.occurred_at cannot precede human disposition.")
        if lot["expiry_date"] is not None and occurred_at.date() > lot["expiry_date"]:
            raise IngredientInventoryError(f"Lot '{lot_id}' was expired at the issue event.")
        reservation_id = event.get("reservation_id")
        if reservation_id is not None:
            reservation = lot["reservations"].get(_text(reservation_id, f"{label}.reservation_id"))
            if reservation is None or reservation["location"] != location:
                raise IngredientInventoryError(f"{label} reservation does not match the issue lot/location.")
            if quantity > reservation["remaining_kg"]:
                raise IngredientInventoryError(f"{label} issue exceeds the remaining reserved quantity.")
            reservation["remaining_kg"] -= quantity
        else:
            reserved = sum(item["remaining_kg"] for item in lot["reservations"].values() if item["location"] == location)
            balance = lot["location_balances"].get(location, Decimal("0"))
            total_balance = sum(lot["location_balances"].values(), Decimal("0"))
            if quantity > total_balance:
                raise IngredientInventoryError(
                    f"Issue exceeds received stock for lot '{lot_id}' (available before issue: {total_balance} kg)."
                )
            if quantity > balance - reserved:
                raise IngredientInventoryError(f"Issue exceeds unreserved stock at '{location}'.")
        location_balance = lot["location_balances"].get(location, Decimal("0"))
        if quantity > location_balance:
            raise IngredientInventoryError(f"Issue exceeds book balance at '{location}'.")
        lot["location_balances"][location] = location_balance - quantity
        lot["issued_quantity"] += quantity
        issue_record = {"event_id": event_id, "quantity_kg": quantity, "returnable_kg": quantity, "occurred_at": occurred_at, "actor": actor, "reference": reference, "location": location, "reservation_id": reservation_id}
        lot["issues"].append(issue_record)
        lot["issue_records"][event_id] = issue_record

    lot_reports = []
    for lot in lots.values():
        balance = sum(lot["location_balances"].values(), Decimal("0"))
        reserved_total = sum((item["remaining_kg"] for item in lot["reservations"].values()), Decimal("0"))
        unreserved_balance = balance - reserved_total
        expired = lot["expiry_date"] is not None and evaluated_on > lot["expiry_date"]
        if lot["disposition"] is None:
            status = "quarantined_pending_human_disposition"
        elif lot["disposition"]["decision"] != "accepted_for_use":
            status = "blocked_by_human_disposition"
        elif expired:
            status = "expired"
        elif balance <= 0:
            status = "depleted"
        elif unreserved_balance <= 0:
            status = "fully_reserved"
        else:
            status = "available"
        lot_reports.append({
            "ingredient_id": lot["ingredient_id"],
            "lot_id": lot["lot_id"],
            "receipt_id": lot["receipt_id"],
            "supplier_id": lot["supplier_id"],
            "sample_id": lot["disposition"]["sample_id"] if lot["disposition"] else None,
            "receipt_date": lot["received_at"].date().isoformat(),
            "location": lot["location"],
            "location_balances_kg": {key: float(value) for key, value in sorted(lot["location_balances"].items())},
            "reserved_quantity_kg": float(reserved_total),
            "unreserved_balance_kg": float(unreserved_balance),
            "reservations": [{"reservation_id": key, "location": item["location"], "order_reference": item["order_reference"], "reserved_quantity_kg": float(item["quantity_kg"]), "remaining_reserved_kg": float(item["remaining_kg"])} for key, item in sorted(lot["reservations"].items())],
            "transfer_events": [{"event_id": item["event_id"], "quantity_kg": float(item["quantity_kg"]), "occurred_at": item["occurred_at"].isoformat(), "actor": item["actor"], "source_location": item["source_location"], "destination_location": item["destination_location"], "reference": item["reference"]} for item in lot["transfers"]],
            "return_events": [{"event_id": item["event_id"], "issue_event_id": item["issue_event_id"], "quantity_kg": float(item["quantity_kg"]), "occurred_at": item["occurred_at"].isoformat(), "actor": item["actor"], "location": item["location"], "reference": item["reference"]} for item in lot["returns"]],
            "adjustment_events": [{"event_id": item["event_id"], "direction": item["direction"], "quantity_kg": float(item["quantity_kg"]), "occurred_at": item["occurred_at"].isoformat(), "actor": item["actor"], "approved_by": item["approved_by"], "authorization_reference": item["authorization_reference"], "source_reference": item["source_reference"], "reason": item["reason"], "location": item["location"]} for item in lot["adjustments"]],
            "receipt_quantity_kg": float(lot["receipt_quantity"]),
            "issued_quantity_kg": float(lot["issued_quantity"]),
            "book_balance_kg": float(balance),
            "expiry_date": lot["expiry_date"].isoformat() if lot["expiry_date"] else None,
            "inventory_status": status,
            "available_to_issue_kg": float(unreserved_balance) if status == "available" else 0.0,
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
                    "location": item["location"],
                    "reservation_id": item["reservation_id"],
                    "returnable_kg": float(item["returnable_kg"]),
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
        "fully_reserved_lot_count": sum(1 for item in lot_reports if item["inventory_status"] == "fully_reserved"),
        "available_by_ingredient_kg": {key: float(value) for key, value in sorted(by_ingredient.items())},
        "lots": lot_reports,
        "notice": (
            "Derived book inventory from the supplied event ledger only. A recorded human acceptance is not independently authenticated. "
            "Physical stock, safety, regulatory conformity, software release, warehouse controls and ERP/accounting balances are not verified."
        ),
    }


def plan_fefo_allocations(inventory_report: Any, *, ingredient_id: str, required_kg: Any) -> dict[str, Any]:
    """Plan a non-reserving FEFO allocation from available lot book balances."""
    ingredient = _text(ingredient_id, "ingredient_id")
    required = _quantity(required_kg, "required_kg")
    if not isinstance(inventory_report, Mapping) or not isinstance(inventory_report.get("lots"), list):
        raise IngredientInventoryError("inventory_report must contain a lots list.")
    candidates = [
        item for item in inventory_report["lots"]
        if isinstance(item, Mapping) and item.get("ingredient_id") == ingredient
        and item.get("inventory_status") == "available"
        and isinstance(item.get("available_to_issue_kg"), (int, float))
        and item["available_to_issue_kg"] > 0
    ]
    candidates.sort(key=lambda item: (
        item.get("expiry_date") is None,
        item.get("expiry_date") or "9999-12-31",
        item.get("receipt_date") or "9999-12-31",
        item.get("lot_id") or "",
    ))
    remaining = required
    allocations = []
    for lot in candidates:
        available = Decimal(str(lot["available_to_issue_kg"]))
        take = min(available, remaining)
        if take > 0:
            allocations.append({"ingredient_id": ingredient, "lot_id": lot["lot_id"], "sample_id": lot.get("sample_id"), "quantity_kg": float(take), "expiry_date": lot.get("expiry_date"), "location_balances_kg": lot.get("location_balances_kg", {})})
            remaining -= take
        if remaining <= 0:
            break
    return {"ingredient_id": ingredient, "required_kg": float(required), "allocated_kg": float(required - remaining), "shortfall_kg": float(remaining), "fully_allocated": remaining == 0, "allocation_policy": "FEFO", "allocations": allocations, "notice": "Planning only: this function does not append reservation or issue events and does not lock stock."}
