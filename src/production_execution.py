"""Operator-confirmed production execution and inventory reconciliation.

This module validates recorded weighments and proposes issue/release ledger events.
It never controls equipment, authenticates operators, or mutates the source ledger.
"""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping

from src.ingredient_inventory import IngredientInventoryError, evaluate_inventory_ledger


class ProductionExecutionError(ValueError):
    """Raised when an execution record cannot be reconciled safely."""


def _text(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ProductionExecutionError(f"{label} is required.")
    return value.strip()


def _number(value: Any, label: str, *, positive: bool = False) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise ProductionExecutionError(f"{label} must be a finite {'positive' if positive else 'non-negative'} number.")
    try:
        result = Decimal(str(value))
    except InvalidOperation as exc:
        raise ProductionExecutionError(f"{label} must be a finite number.") from exc
    if not result.is_finite() or (result <= 0 if positive else result < 0):
        raise ProductionExecutionError(f"{label} must be a finite {'positive' if positive else 'non-negative'} number.")
    return result


def _time(value: Any, label: str) -> datetime:
    if not isinstance(value, str):
        raise ProductionExecutionError(f"{label} must be timezone-aware ISO-8601.")
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ProductionExecutionError(f"{label} must be timezone-aware ISO-8601.") from exc
    if result.tzinfo is None:
        raise ProductionExecutionError(f"{label} must be timezone-aware ISO-8601.")
    return result


def build_production_execution_report(
    execution: Mapping[str, Any],
    order_plan: Mapping[str, Any],
    inventory_ledger: Mapping[str, Any],
) -> dict[str, Any]:
    """Validate actual batch records and return proposed issue/release events.

    Each actual weighment must identify the exact ingredient, lot, location,
    reservation, scale ticket and measured quantity in kg. Unused reservation
    balances are released at execution end. Source ledger is never mutated.
    """
    if not isinstance(execution, Mapping) or execution.get("schema_version") != 1:
        raise ProductionExecutionError("execution must be an object with schema_version 1.")
    if not isinstance(order_plan, Mapping) or order_plan.get("status") != "ready_for_reservation":
        raise ProductionExecutionError("A ready_for_reservation production order plan is required.")
    order_id = _text(execution.get("order_id"), "execution.order_id")
    if order_id != order_plan.get("order_id"):
        raise ProductionExecutionError("Execution order_id does not match the production order plan.")
    execution_id = _text(execution.get("execution_id"), "execution.execution_id")
    batch_id = _text(execution.get("batch_id"), "execution.batch_id")
    operator = _text(execution.get("operator"), "execution.operator")
    started = _time(execution.get("started_at"), "execution.started_at")
    ended = _time(execution.get("ended_at"), "execution.ended_at")
    if ended < started:
        raise ProductionExecutionError("execution.ended_at cannot precede started_at.")
    planned_at = _time(order_plan.get("planned_at"), "order_plan.planned_at")
    if started < planned_at:
        raise ProductionExecutionError("execution.started_at cannot precede order_plan.planned_at.")
    if execution.get("status") not in {"completed", "aborted"}:
        raise ProductionExecutionError("execution.status must be completed or aborted.")
    weighments = execution.get("weighments")
    if not isinstance(weighments, list):
        raise ProductionExecutionError("execution.weighments must be a list.")
    if not weighments and execution.get("status") != "aborted":
        raise ProductionExecutionError("Completed executions require at least one recorded weighment.")
    tickets: set[str] = set()
    reservations: dict[str, dict[str, Any]] = {}
    for event in order_plan.get("reservation_events", []):
        if not isinstance(event, Mapping):
            raise ProductionExecutionError("Order plan contains an invalid reservation event.")
        rid = _text(event.get("reservation_id"), "reservation_id")
        if rid in reservations:
            raise ProductionExecutionError(f"Duplicate reservation_id '{rid}' in order plan.")
        reservations[rid] = dict(event)
    if not reservations:
        raise ProductionExecutionError("Order plan contains no reservation events.")

    seen_events: set[str] = set()
    actual_by_reservation: dict[str, Decimal] = {}
    proposed = []
    for index, item in enumerate(weighments):
        label = f"weighments[{index}]"
        if not isinstance(item, Mapping):
            raise ProductionExecutionError(f"{label} must be an object.")
        ticket = _text(item.get("scale_ticket_id"), f"{label}.scale_ticket_id")
        if ticket in tickets:
            raise ProductionExecutionError(f"Duplicate scale_ticket_id '{ticket}'.")
        tickets.add(ticket)
        reservation_id = _text(item.get("reservation_id"), f"{label}.reservation_id")
        reservation = reservations.get(reservation_id)
        if reservation is None:
            raise ProductionExecutionError(f"{label} references a reservation outside this order plan.")
        for field in ("ingredient_id", "lot_id", "location"):
            if item.get(field) != reservation.get(field):
                raise ProductionExecutionError(f"{label}.{field} does not match reservation {reservation_id}.")
        quantity = _number(item.get("actual_quantity_kg"), f"{label}.actual_quantity_kg", positive=True)
        measured_at = _time(item.get("measured_at"), f"{label}.measured_at")
        if measured_at < started or measured_at > ended:
            raise ProductionExecutionError(f"{label}.measured_at must fall within the execution interval.")
        event_id = _text(item.get("event_id"), f"{label}.event_id")
        if event_id in seen_events:
            raise ProductionExecutionError(f"Duplicate execution event_id '{event_id}'.")
        seen_events.add(event_id)
        actual_by_reservation[reservation_id] = actual_by_reservation.get(reservation_id, Decimal("0")) + quantity
        proposed.append({
            "event_id": event_id,
            "event_type": "issue",
            "occurred_at": measured_at.isoformat(),
            "actor": operator,
            "ingredient_id": reservation["ingredient_id"],
            "lot_id": reservation["lot_id"],
            "reservation_id": reservation_id,
            "location": reservation["location"],
            "quantity_kg": float(quantity),
            "reference": f"production_execution:{execution_id};batch:{batch_id};scale_ticket:{ticket}",
        })

    if execution["status"] == "completed":
        finished = _number(execution.get("finished_product_quantity_kg"), "finished_product_quantity_kg", positive=True)
        waste = _number(execution.get("recorded_process_loss_kg", 0), "recorded_process_loss_kg")
    else:
        if execution.get("finished_product_quantity_kg") not in (None, 0, 0.0):
            raise ProductionExecutionError("Aborted executions must not report finished product quantity.")
        finished = Decimal("0")
        waste = _number(execution.get("recorded_process_loss_kg", 0), "recorded_process_loss_kg")

    for reservation_id, reservation in reservations.items():
        reserved = _number(reservation.get("quantity_kg"), f"{reservation_id}.quantity_kg", positive=True)
        actual = actual_by_reservation.get(reservation_id, Decimal("0"))
        if actual > reserved:
            raise ProductionExecutionError(f"Actual issue exceeds reserved quantity for {reservation_id}.")
        remaining = reserved - actual
        if remaining > 0:
            release_id = f"EV-REL-{execution_id}-{len(proposed)+1:04d}"
            if release_id in seen_events:
                raise ProductionExecutionError(f"Duplicate generated event ID '{release_id}'.")
            proposed.append({
                "event_id": release_id,
                "event_type": "reservation_release",
                "occurred_at": ended.isoformat(),
                "actor": operator,
                "ingredient_id": reservation["ingredient_id"],
                "lot_id": reservation["lot_id"],
                "reservation_id": reservation_id,
                "quantity_kg": float(remaining),
                "reference": f"production_execution:{execution_id};unused_reservation_release",
            })

    proposed.sort(key=lambda event: _time(event["occurred_at"], "proposed event occurred_at").timestamp())
    base_events = inventory_ledger.get("events") if isinstance(inventory_ledger, Mapping) else None
    if not isinstance(base_events, list):
        raise ProductionExecutionError("inventory_ledger.events must be a list.")
    persisted_reservations = {
        event.get("reservation_id"): event
        for event in base_events
        if isinstance(event, Mapping) and event.get("event_type") == "reservation"
    }
    for reservation_id, planned_reservation in reservations.items():
        persisted = persisted_reservations.get(reservation_id)
        if not isinstance(persisted, Mapping):
            raise ProductionExecutionError(f"Reservation '{reservation_id}' is not persisted in the supplied inventory ledger.")
        for field in ("ingredient_id", "lot_id", "location", "order_reference", "quantity_kg"):
            if persisted.get(field) != planned_reservation.get(field):
                raise ProductionExecutionError(
                    f"Persisted reservation '{reservation_id}' does not match the production order plan ({field})."
                )
    try:
        inventory_after = evaluate_inventory_ledger(
            {"schema_version": inventory_ledger.get("schema_version"), "events": base_events + proposed},
            as_of_date=ended.date().isoformat(),
        )
    except IngredientInventoryError as exc:
        raise ProductionExecutionError(f"Proposed execution inventory events are invalid: {exc}") from exc

    actual_by_ingredient: dict[str, Decimal] = {}
    planned_by_ingredient: dict[str, Decimal] = {}
    for rid, reservation in reservations.items():
        ingredient = reservation["ingredient_id"]
        actual_by_ingredient[ingredient] = actual_by_ingredient.get(ingredient, Decimal("0")) + actual_by_reservation.get(rid, Decimal("0"))
        planned_by_ingredient[ingredient] = planned_by_ingredient.get(ingredient, Decimal("0")) + Decimal(str(reservation["quantity_kg"]))
    variances = []
    for ingredient in sorted(planned_by_ingredient):
        planned = planned_by_ingredient[ingredient]
        actual = actual_by_ingredient.get(ingredient, Decimal("0"))
        variances.append({
            "ingredient_id": ingredient,
            "planned_reserved_kg": float(planned),
            "actual_issued_kg": float(actual),
            "variance_kg": float(actual - planned),
            "unused_released_kg": float(planned - actual),
        })

    total_issued = sum(actual_by_ingredient.values(), Decimal("0"))
    mass_balance = {
        "total_ingredient_input_kg": float(total_issued),
        "finished_product_kg": float(finished),
        "recorded_process_loss_kg": float(waste),
        "unexplained_difference_kg": float(total_issued - finished - waste),
        "status": "requires_human_review",
        "notice": "Mass balance is descriptive only. Moisture changes, retained work-in-process, rework, sampling, dust collection, scale uncertainty and other process streams are not modelled.",
    }
    return {
        "schema_version": 1,
        "execution_id": execution_id,
        "order_id": order_id,
        "batch_id": batch_id,
        "status": "reconciled_pending_human_review",
        "execution_status": execution["status"],
        "operator": operator,
        "started_at": started.isoformat(),
        "ended_at": ended.isoformat(),
        "weighment_count": len(weighments),
        "ingredient_variances": variances,
        "total_actual_ingredient_input_kg": float(total_issued),
        "finished_product_quantity_kg": float(finished),
        "recorded_process_loss_kg": float(waste),
        "mass_balance": mass_balance,
        "proposed_inventory_events": proposed,
        "inventory_after_proposed_events": inventory_after,
        "inventory_mutated": False,
        "notice": "Operator-entered records and scale ticket references are not independently authenticated. Proposed events are validated but not persisted. No physical production, quality release, regulatory compliance, or product safety is certified.",
    }
