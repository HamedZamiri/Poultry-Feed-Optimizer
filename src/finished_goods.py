"""Finished-feed warehouse ledger and dispatch controls.

This append-only ledger tracks packed batch stock and customer dispatches.
Only a complete quality-evidence report plus an explicit human release decision
can create finished-goods stock. This is not a shipping authorization service.
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
import math
from typing import Any, Mapping


class FinishedGoodsError(ValueError):
    """Raised when finished-goods inventory or dispatch records are invalid."""


def _text(data: Mapping[str, Any], key: str, label: str) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise FinishedGoodsError(f"{label}.{key} is required.")
    return value.strip()


def _string(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise FinishedGoodsError(f"{label} is required.")
    return value.strip()


def _timestamp(value: Any, label: str) -> datetime:
    if not isinstance(value, str):
        raise FinishedGoodsError(f"{label} must be a timezone-aware ISO-8601 timestamp.")
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise FinishedGoodsError(f"{label} must be a timezone-aware ISO-8601 timestamp.") from exc
    if result.tzinfo is None:
        raise FinishedGoodsError(f"{label} must be a timezone-aware ISO-8601 timestamp.")
    return result


def _date(value: Any, label: str) -> date:
    if not isinstance(value, str):
        raise FinishedGoodsError(f"{label} must be an ISO date.")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise FinishedGoodsError(f"{label} must be an ISO date.") from exc


def _qty(value: Any, label: str, *, allow_zero: bool = False) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise FinishedGoodsError(f"{label} must be a finite {'nonnegative' if allow_zero else 'positive'} number.")
    try:
        result = Decimal(str(value))
    except InvalidOperation as exc:
        raise FinishedGoodsError(f"{label} must be a finite number.") from exc
    if not result.is_finite() or (result < 0 if allow_zero else result <= 0):
        raise FinishedGoodsError(f"{label} must be a finite {'nonnegative' if allow_zero else 'positive'} number.")
    return result


def _count(value: Any, label: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise FinishedGoodsError(f"{label} must be a positive integer.")
    return value


def evaluate_finished_goods_ledger(ledger: Any, *, as_of_date: str) -> dict[str, Any]:
    """Replay finished-goods receipts, dispatches and human hold controls."""
    evaluated_on = _date(as_of_date, "as_of_date")
    if not isinstance(ledger, Mapping) or ledger.get("schema_version") != 1:
        raise FinishedGoodsError("ledger must be an object with schema_version 1.")
    events = ledger.get("events")
    if not isinstance(events, list) or not events:
        raise FinishedGoodsError("ledger.events must be a non-empty list.")

    batches: dict[str, dict[str, Any]] = {}
    seen_events: set[str] = set()
    seen_dispatch_refs: set[str] = set()
    previous_at: datetime | None = None

    for index, event in enumerate(events):
        label = f"events[{index}]"
        if not isinstance(event, Mapping):
            raise FinishedGoodsError(f"{label} must be an object.")
        event_id = _text(event, "event_id", label)
        if event_id in seen_events:
            raise FinishedGoodsError(f"Duplicate event_id '{event_id}'.")
        seen_events.add(event_id)
        event_type = event.get("event_type")
        if event_type not in {"production_receipt", "sales_order_reservation", "sales_order_release", "dispatch", "hold", "hold_release"}:
            raise FinishedGoodsError(f"{label}.event_type is not supported.")
        occurred_at = _timestamp(event.get("occurred_at"), f"{label}.occurred_at")
        if occurred_at.date() > evaluated_on:
            raise FinishedGoodsError(f"{label}.occurred_at is after as_of_date.")
        if previous_at is not None and occurred_at < previous_at:
            raise FinishedGoodsError("Finished-goods ledger events must be chronological.")
        previous_at = occurred_at
        actor = _text(event, "actor", label)
        batch_id = _text(event, "batch_id", label)

        if event_type == "production_receipt":
            if batch_id in batches:
                raise FinishedGoodsError(f"Batch '{batch_id}' has more than one finished-goods receipt in schema version 1.")
            execution = event.get("production_execution_report")
            quality = event.get("quality_report")
            disposition = event.get("human_disposition")
            if not isinstance(execution, Mapping) or not isinstance(quality, Mapping) or not isinstance(disposition, Mapping):
                raise FinishedGoodsError(f"{label} must include production_execution_report, quality_report and human_disposition.")
            if execution.get("schema_version") != 1 or execution.get("status") != "reconciled_pending_human_review" or execution.get("execution_status") != "completed":
                raise FinishedGoodsError(f"{label} requires a completed reconciled production execution.")
            if quality.get("schema_version") != 1 or quality.get("quality_evidence_status") != "evidence_complete_for_human_decision":
                raise FinishedGoodsError(f"{label} requires complete configured finished-product quality evidence.")
            if disposition.get("schema_version") != 1 or disposition.get("decision") != "released_for_intended_use" or disposition.get("product_release_status") != "human_recorded_release_for_intended_use":
                raise FinishedGoodsError(f"{label} requires an explicit human release decision for intended use.")
            order_id = _text(event, "order_id", label)
            execution_id = _text(event, "execution_id", label)
            if (
                execution.get("batch_id") != batch_id or quality.get("batch_id") != batch_id or disposition.get("batch_id") != batch_id
                or execution.get("order_id") != order_id or quality.get("order_id") != order_id or disposition.get("order_id") != order_id
                or execution.get("execution_id") != execution_id or quality.get("execution_id") != execution_id or disposition.get("execution_id") != execution_id
                or quality.get("sample_id") != disposition.get("sample_id")
            ):
                raise FinishedGoodsError(f"{label} execution, quality report and human disposition identities do not match.")
            if execution.get("inventory_mutated") is not False:
                raise FinishedGoodsError(f"{label} production execution must explicitly state inventory_mutated=false.")
            produced = _qty(execution.get("finished_product_quantity_kg"), f"{label}.production_execution_report.finished_product_quantity_kg")
            quantity = _qty(event.get("quantity_kg"), f"{label}.quantity_kg")
            if quantity > produced:
                raise FinishedGoodsError(f"{label} packed quantity exceeds the reported finished production quantity.")
            package_count = _count(event.get("package_count"), f"{label}.package_count")
            package_size = _qty(event.get("package_size_kg"), f"{label}.package_size_kg")
            if package_size * package_count != quantity:
                raise FinishedGoodsError(f"{label} quantity_kg must equal package_count multiplied by package_size_kg.")
            product_code = _text(event, "product_code", label)
            location = _text(event, "location", label)
            expiry = event.get("expiry_date")
            if expiry is not None:
                expiry = _date(expiry, f"{label}.expiry_date")
                if expiry < occurred_at.date():
                    raise FinishedGoodsError(f"{label}.expiry_date cannot precede finished-goods receipt.")
            consumed_lots = quality.get("consumed_ingredient_lots")
            if not isinstance(consumed_lots, list) or not consumed_lots:
                raise FinishedGoodsError(f"{label}.quality_report must include consumed ingredient-lot genealogy.")
            normalized_lots = []
            seen_lots = set()
            for lot_index, lot_item in enumerate(consumed_lots):
                lot_label = f"{label}.quality_report.consumed_ingredient_lots[{lot_index}]"
                if not isinstance(lot_item, Mapping):
                    raise FinishedGoodsError(f"{lot_label} must be an object.")
                ingredient_id = _text(lot_item, "ingredient_id", lot_label)
                lot_id = _text(lot_item, "lot_id", lot_label)
                reservation_id = _text(lot_item, "reservation_id", lot_label)
                issued_quantity = _qty(lot_item.get("issued_quantity_kg"), f"{lot_label}.issued_quantity_kg")
                lot_key = (ingredient_id, lot_id, reservation_id)
                if lot_key in seen_lots:
                    raise FinishedGoodsError(f"{lot_label} duplicates a consumed ingredient-lot reservation.")
                seen_lots.add(lot_key)
                normalized_lots.append({"ingredient_id": ingredient_id, "lot_id": lot_id, "reservation_id": reservation_id, "issued_quantity_kg": issued_quantity})
            if occurred_at < _timestamp(execution.get("ended_at"), f"{label}.production_execution_report.ended_at"):
                raise FinishedGoodsError(f"{label}.occurred_at cannot precede production execution end.")
            if occurred_at.date() < _date(disposition.get("decided_at")[:10], f"{label}.human_disposition.decided_at"):
                raise FinishedGoodsError(f"{label}.occurred_at cannot precede human product release decision.")
            batches[batch_id] = {
                "batch_id": batch_id, "order_id": order_id, "execution_id": execution_id,
                "sample_id": quality.get("sample_id"), "product_code": product_code,
                "ingredient_lot_genealogy": normalized_lots,
                "location_balances": {location: quantity}, "package_size_kg": package_size,
                "sales_reservations": {},
                "package_count_received": package_count, "package_count_remaining": package_count,
                "received_quantity_kg": quantity, "dispatched_quantity_kg": Decimal("0"),
                "dispatches": [], "holds": [], "is_on_hold": False, "hold_history": [],
                "expiry_date": expiry, "received_at": occurred_at, "actor": actor,
                "human_decision_id": disposition.get("decision_id"),
                "quality_evidence_status": quality.get("quality_evidence_status"),
            }
            continue

        batch = batches.get(batch_id)
        if batch is None:
            raise FinishedGoodsError(f"{label} references batch '{batch_id}' before its finished-goods receipt.")
        if occurred_at < batch["received_at"]:
            raise FinishedGoodsError(f"{label}.occurred_at cannot precede finished-goods receipt.")
        if batch["expiry_date"] is not None and occurred_at.date() > batch["expiry_date"]:
            raise FinishedGoodsError(f"{label} references expired finished goods.")
        if event_type == "hold":
            if batch["is_on_hold"]:
                raise FinishedGoodsError(f"Batch '{batch_id}' is already on hold.")
            reason = _text(event, "reason", label)
            approved_by = _text(event, "approved_by", label)
            authorization = _text(event, "authorization_reference", label)
            reference = _text(event, "reference", label)
            batch["is_on_hold"] = True
            batch["hold_history"].append({"event_id": event_id, "action": "hold", "occurred_at": occurred_at, "actor": actor, "approved_by": approved_by, "authorization_reference": authorization, "reference": reference, "reason": reason})
            continue
        if event_type == "sales_order_reservation":
            if batch["is_on_hold"]:
                raise FinishedGoodsError(f"Batch '{batch_id}' is on hold and cannot be reserved for a customer order.")
            reservation_id = _text(event, "reservation_id", label)
            if reservation_id in batch["sales_reservations"]:
                raise FinishedGoodsError(f"Duplicate sales reservation_id '{reservation_id}'.")
            customer_id = _text(event, "customer_id", label)
            customer_order_id = _text(event, "customer_order_id", label)
            location = _text(event, "location", label)
            quantity = _qty(event.get("quantity_kg"), f"{label}.quantity_kg")
            package_count = _count(event.get("package_count"), f"{label}.package_count")
            if package_count * batch["package_size_kg"] != quantity:
                raise FinishedGoodsError(f"{label} quantity must equal package_count multiplied by package size.")
            reserved_here = sum(item["remaining_quantity_kg"] for item in batch["sales_reservations"].values() if item["location"] == location)
            reserved_packages = sum(item["remaining_package_count"] for item in batch["sales_reservations"].values() if item["location"] == location)
            location_balance = batch["location_balances"].get(location, Decimal("0"))
            if quantity > location_balance - reserved_here or package_count > batch["package_count_remaining"] - reserved_packages:
                raise FinishedGoodsError(f"{label} exceeds unreserved finished-goods stock at '{location}'.")
            batch["sales_reservations"][reservation_id] = {
                "reservation_id": reservation_id, "customer_id": customer_id,
                "customer_order_id": customer_order_id, "location": location,
                "reserved_quantity_kg": quantity, "remaining_quantity_kg": quantity,
                "reserved_package_count": package_count, "remaining_package_count": package_count,
                "occurred_at": occurred_at, "actor": actor,
            }
            continue
        if event_type == "sales_order_release":
            reservation_id = _text(event, "reservation_id", label)
            reservation = batch["sales_reservations"].get(reservation_id)
            if reservation is None:
                raise FinishedGoodsError(f"{label} references an unknown sales reservation.")
            quantity = _qty(event.get("quantity_kg"), f"{label}.quantity_kg")
            package_count = _count(event.get("package_count"), f"{label}.package_count")
            if package_count * batch["package_size_kg"] != quantity:
                raise FinishedGoodsError(f"{label} release quantity must equal package count multiplied by package size.")
            if quantity > reservation["remaining_quantity_kg"] or package_count > reservation["remaining_package_count"]:
                raise FinishedGoodsError(f"{label} releases more than the remaining sales reservation.")
            reservation["remaining_quantity_kg"] -= quantity
            reservation["remaining_package_count"] -= package_count
            reservation.setdefault("releases", []).append({"event_id": event_id, "quantity_kg": quantity, "package_count": package_count, "occurred_at": occurred_at, "actor": actor, "reference": _text(event, "reference", label)})
            continue
        if event_type == "hold_release":
            if not batch["is_on_hold"]:
                raise FinishedGoodsError(f"Batch '{batch_id}' is not on hold.")
            approved_by = _text(event, "approved_by", label)
            authorization = _text(event, "authorization_reference", label)
            reference = _text(event, "reference", label)
            reason = _text(event, "reason", label)
            batch["is_on_hold"] = False
            batch["hold_history"].append({"event_id": event_id, "action": "hold_release", "occurred_at": occurred_at, "actor": actor, "approved_by": approved_by, "authorization_reference": authorization, "reference": reference, "reason": reason})
            continue

        if batch["is_on_hold"]:
            raise FinishedGoodsError(f"Batch '{batch_id}' is on hold and cannot be dispatched.")
        dispatch_reference = _text(event, "dispatch_reference", label)
        if dispatch_reference in seen_dispatch_refs:
            raise FinishedGoodsError(f"Duplicate dispatch_reference '{dispatch_reference}'.")
        seen_dispatch_refs.add(dispatch_reference)
        customer_id = _text(event, "customer_id", label)
        customer_order_id = _text(event, "customer_order_id", label)
        reservation_id = _text(event, "reservation_id", label)
        reservation = batch["sales_reservations"].get(reservation_id)
        if reservation is None:
            raise FinishedGoodsError(f"{label} references an unknown sales reservation.")
        if reservation["customer_id"] != customer_id or reservation["customer_order_id"] != customer_order_id:
            raise FinishedGoodsError(f"{label} customer and customer order do not match the sales reservation.")
        if event.get("order_id") != batch["order_id"]:
            raise FinishedGoodsError(f"{label}.order_id does not match the production order for this batch.")
        location = _text(event, "location", label)
        quantity = _qty(event.get("quantity_kg"), f"{label}.quantity_kg")
        package_count = _count(event.get("package_count"), f"{label}.package_count")
        if event.get("product_code") != batch["product_code"]:
            raise FinishedGoodsError(f"{label}.product_code does not match the received batch.")
        if package_count * batch["package_size_kg"] != quantity:
            raise FinishedGoodsError(f"{label} dispatch quantity must equal package_count multiplied by the batch package_size_kg.")
        if package_count > batch["package_count_remaining"]:
            raise FinishedGoodsError(f"{label} dispatch exceeds remaining package count.")
        location_balance = batch["location_balances"].get(location, Decimal("0"))
        if reservation["location"] != location:
            raise FinishedGoodsError(f"{label} location does not match the sales reservation.")
        if quantity > reservation["remaining_quantity_kg"] or package_count > reservation["remaining_package_count"]:
            raise FinishedGoodsError(f"{label} dispatch exceeds its sales-order reservation.")
        if quantity > location_balance:
            raise FinishedGoodsError(f"{label} dispatch exceeds stock at location '{location}'.")
        reservation["remaining_quantity_kg"] -= quantity
        reservation["remaining_package_count"] -= package_count
        batch["location_balances"][location] = location_balance - quantity
        batch["package_count_remaining"] -= package_count
        batch["dispatched_quantity_kg"] += quantity
        batch["dispatches"].append({
            "event_id": event_id, "dispatch_reference": dispatch_reference,
            "customer_id": customer_id, "customer_order_id": customer_order_id,
            "quantity_kg": quantity, "package_count": package_count,
            "location": location, "occurred_at": occurred_at, "actor": actor,
            "reference": _text(event, "reference", label),
        })

    batch_reports = []
    for batch in batches.values():
        book_balance = sum(batch["location_balances"].values(), Decimal("0"))
        if batch["is_on_hold"]:
            status = "on_hold"
        elif batch["expiry_date"] is not None and evaluated_on > batch["expiry_date"]:
            status = "expired"
        elif book_balance == 0:
            status = "depleted"
        else:
            status = "available_for_dispatch"
        batch_reports.append({
            "batch_id": batch["batch_id"], "order_id": batch["order_id"],
            "execution_id": batch["execution_id"], "sample_id": batch["sample_id"],
            "product_code": batch["product_code"], "inventory_status": status,
            "ingredient_lot_genealogy": [{**item, "issued_quantity_kg": float(item["issued_quantity_kg"])} for item in batch["ingredient_lot_genealogy"]],
            "is_on_hold": batch["is_on_hold"], "expiry_date": batch["expiry_date"].isoformat() if batch["expiry_date"] else None,
            "received_quantity_kg": float(batch["received_quantity_kg"]),
            "dispatched_quantity_kg": float(batch["dispatched_quantity_kg"]),
            "book_balance_kg": float(book_balance),
            "package_size_kg": float(batch["package_size_kg"]),
            "package_count_received": batch["package_count_received"],
            "package_count_remaining": batch["package_count_remaining"],
            "reserved_quantity_kg": float(sum(item["remaining_quantity_kg"] for item in batch["sales_reservations"].values())),
            "available_to_reserve_kg": float(book_balance - sum(item["remaining_quantity_kg"] for item in batch["sales_reservations"].values())),
            "sales_reservations": [{key: (float(value) if isinstance(value, Decimal) else value) for key, value in item.items() if key not in {"occurred_at", "releases"}} | {"occurred_at": item["occurred_at"].isoformat()} for item in batch["sales_reservations"].values()],
            "location_balances_kg": {key: float(value) for key, value in batch["location_balances"].items()},
            "dispatches": [{
                "event_id": item["event_id"], "dispatch_reference": item["dispatch_reference"],
                "customer_id": item["customer_id"], "customer_order_id": item["customer_order_id"],
                "quantity_kg": float(item["quantity_kg"]), "package_count": item["package_count"],
                "location": item["location"], "occurred_at": item["occurred_at"].isoformat(),
                "actor": item["actor"], "reference": item["reference"],
            } for item in batch["dispatches"]],
            "hold_history": [{
                **{key: value for key, value in item.items() if key != "occurred_at"},
                "occurred_at": item["occurred_at"].isoformat(),
            } for item in batch["hold_history"]],
            "human_decision_id": batch["human_decision_id"],
            "quality_evidence_status": batch["quality_evidence_status"],
        })
    return {
        "schema_version": 1, "as_of_date": evaluated_on.isoformat(),
        "batch_count": len(batch_reports), "batches": batch_reports,
        "available_by_product_code_kg": {
            code: round(sum(item["book_balance_kg"] for item in batch_reports if item["product_code"] == code and item["inventory_status"] == "available_for_dispatch"), 9)
            for code in sorted({item["product_code"] for item in batch_reports})
        },
        "notice": "Book inventory is derived from supplied events, not a physical count. Only batches with complete configured quality evidence and an explicit human release decision enter stock. Dispatch records do not authenticate customer orders, transport, delivery, regulatory compliance, safety, or commercial authorization.",
    }


def propose_sales_order_reservation(
    inventory_report: Any, *, batch_id: str, customer_id: str, customer_order_id: str,
    quantity_kg: Any, reservation_id: str, occurred_at: str, actor: str, location: str,
) -> dict[str, Any]:
    """Create a proposed customer-order allocation against one finished batch."""
    if not isinstance(inventory_report, Mapping) or not isinstance(inventory_report.get("batches"), list):
        raise FinishedGoodsError("inventory_report must contain a batches list.")
    batch = next((item for item in inventory_report["batches"] if isinstance(item, Mapping) and item.get("batch_id") == batch_id), None)
    if batch is None or batch.get("inventory_status") != "available_for_dispatch" or batch.get("is_on_hold") is not False:
        raise FinishedGoodsError(f"Batch '{batch_id}' is not available for customer-order reservation.")
    quantity = _qty(quantity_kg, "quantity_kg")
    package_size = _qty(batch.get("package_size_kg"), "batch.package_size_kg")
    count_decimal = quantity / package_size
    if count_decimal != count_decimal.to_integral_value():
        raise FinishedGoodsError("Reservation quantity must be an exact multiple of the batch package size.")
    package_count = int(count_decimal)
    if quantity > _qty(batch.get("available_to_reserve_kg"), "batch.available_to_reserve_kg", allow_zero=True):
        raise FinishedGoodsError("Reservation exceeds unreserved finished-goods stock.")
    location = _string(location, "location")
    location_balance = _qty(batch.get("location_balances_kg", {}).get(location, 0), f"batch.location_balances_kg.{location}", allow_zero=True)
    reserved_at_location = sum(item.get("remaining_quantity_kg", 0) for item in batch.get("sales_reservations", []) if item.get("location") == location)
    if quantity > location_balance - reserved_at_location:
        raise FinishedGoodsError(f"Reservation exceeds unreserved stock at location '{location}'.")
    if package_count > batch.get("package_count_remaining", 0) - sum(item.get("remaining_package_count", 0) for item in batch.get("sales_reservations", [])):
        raise FinishedGoodsError("Reservation exceeds unreserved package count.")
    reservation_id = _string(reservation_id, "reservation_id")
    event = {
        "event_id": f"EV-SALES-RES-{reservation_id}", "event_type": "sales_order_reservation",
        "occurred_at": _timestamp(occurred_at, "occurred_at").isoformat(), "actor": _string(actor, "actor"),
        "batch_id": batch_id, "reservation_id": reservation_id,
        "customer_id": _string(customer_id, "customer_id"), "customer_order_id": _string(customer_order_id, "customer_order_id"),
        "quantity_kg": float(quantity), "package_count": package_count,
        "location": location,
    }
    return {"schema_version": 1, "status": "proposed_pending_ledger_commit", "event": event, "inventory_mutated": False}


def propose_batch_dispatch(
    inventory_report: Any, *, batch_id: str, reservation_id: str, customer_id: str, customer_order_id: str,
    quantity_kg: Any, dispatch_reference: str, occurred_at: str, actor: str,
    location: str, reference: str,
) -> dict[str, Any]:
    """Create one validated proposed dispatch event; never mutates the ledger."""
    if not isinstance(inventory_report, Mapping) or not isinstance(inventory_report.get("batches"), list):
        raise FinishedGoodsError("inventory_report must contain a batches list.")
    batch = next((item for item in inventory_report["batches"] if isinstance(item, Mapping) and item.get("batch_id") == batch_id), None)
    if batch is None:
        raise FinishedGoodsError(f"Unknown finished-product batch '{batch_id}'.")
    if batch.get("inventory_status") != "available_for_dispatch" or batch.get("is_on_hold") is not False:
        raise FinishedGoodsError(f"Batch '{batch_id}' is not available for dispatch.")
    quantity = _qty(quantity_kg, "quantity_kg")
    package_size = _qty(batch.get("package_size_kg"), "batch.package_size_kg")
    package_count_decimal = quantity / package_size
    if package_count_decimal != package_count_decimal.to_integral_value():
        raise FinishedGoodsError("Dispatch quantity must be an exact multiple of the batch package size.")
    package_count = int(package_count_decimal)
    reservation = next((item for item in batch.get("sales_reservations", []) if item.get("reservation_id") == reservation_id), None)
    if reservation is None or reservation.get("customer_id") != customer_id or reservation.get("customer_order_id") != customer_order_id:
        raise FinishedGoodsError("Dispatch requires an exact customer-order reservation for this batch.")
    if quantity > reservation.get("remaining_quantity_kg", 0) or package_count > reservation.get("remaining_package_count", 0):
        raise FinishedGoodsError("Dispatch quantity exceeds the remaining customer-order reservation.")
    location = _string(location, "location")
    if reservation.get("location") != location:
        raise FinishedGoodsError("Dispatch location does not match the customer-order reservation.")
    dispatch_ref = _string(dispatch_reference, "dispatch_reference")
    event = {
        "event_id": f"EV-DISPATCH-{dispatch_ref}",
        "event_type": "dispatch", "occurred_at": _timestamp(occurred_at, "occurred_at").isoformat(),
        "actor": _string(actor, "actor"), "batch_id": batch_id,
        "order_id": _string(batch.get("order_id"), "batch.order_id"),
        "reservation_id": _string(reservation_id, "reservation_id"),
        "customer_id": _string(customer_id, "customer_id"),
        "customer_order_id": _string(customer_order_id, "customer_order_id"),
        "quantity_kg": float(quantity), "package_count": package_count,
        "product_code": _string(batch.get("product_code"), "batch.product_code"),
        "location": location,
        "dispatch_reference": dispatch_ref,
        "reference": _string(reference, "reference"),
    }
    return {"schema_version": 1, "status": "proposed_pending_ledger_commit", "event": event, "inventory_mutated": False}
