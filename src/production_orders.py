"""Production-order planning and reservation proposals for approved feed formulations.

This module plans material demand and emits validated reservation events. It does
not mutate an inventory ledger, issue ingredients, execute equipment, or certify
physical production.
"""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping

from src.ingredient_inventory import IngredientInventoryError, evaluate_inventory_ledger


class ProductionOrderError(ValueError):
    """Raised when a production order cannot be safely planned."""


def _text(value: Any, label: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ProductionOrderError(f"{label} is required.")
    return value.strip()


def _positive(value: Any, label: str) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise ProductionOrderError(f"{label} must be a finite positive number.")
    try:
        result = Decimal(str(value))
    except InvalidOperation as exc:
        raise ProductionOrderError(f"{label} must be a finite positive number.") from exc
    if not result.is_finite() or result <= 0:
        raise ProductionOrderError(f"{label} must be a finite positive number.")
    return result


def _nonnegative(value: Any, label: str) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (int, float, Decimal)):
        raise ProductionOrderError(f"{label} must be a finite non-negative number.")
    try:
        result = Decimal(str(value))
    except InvalidOperation as exc:
        raise ProductionOrderError(f"{label} must be a finite non-negative number.") from exc
    if not result.is_finite() or result < 0:
        raise ProductionOrderError(f"{label} must be a finite non-negative number.")
    return result


def _aware(value: Any, label: str) -> datetime:
    if not isinstance(value, str):
        raise ProductionOrderError(f"{label} must be a timezone-aware ISO-8601 timestamp.")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ProductionOrderError(f"{label} must be a timezone-aware ISO-8601 timestamp.") from exc
    if parsed.tzinfo is None:
        raise ProductionOrderError(f"{label} must be a timezone-aware ISO-8601 timestamp.")
    return parsed


def build_production_order_plan(
    order: Mapping[str, Any],
    formulation_report: Mapping[str, Any],
    ingredient_catalog: Mapping[str, Any],
    inventory_ledger: Mapping[str, Any],
) -> dict[str, Any]:
    """Scale a QC-passed formulation, allocate exact selected lots by FEFO,
    and return reservation events only when every ingredient is fully covered.

    Required order fields: schema_version, order_id, target_batch_weight_kg,
    planned_at, due_date, created_by.
    """
    if not isinstance(order, Mapping) or order.get("schema_version") != 1:
        raise ProductionOrderError("order must be an object with schema_version 1.")
    order_id = _text(order.get("order_id"), "order.order_id")
    target_weight = _positive(order.get("target_batch_weight_kg"), "order.target_batch_weight_kg")
    planned_at = _aware(order.get("planned_at"), "order.planned_at")
    due_date_raw = order.get("due_date")
    try:
        due_date = date.fromisoformat(due_date_raw) if isinstance(due_date_raw, str) else None
    except ValueError as exc:
        raise ProductionOrderError("order.due_date must be an ISO date.") from exc
    if due_date is None or due_date < planned_at.date():
        raise ProductionOrderError("order.due_date must be an ISO date on or after planned_at.")
    created_by = _text(order.get("created_by"), "order.created_by")

    if not isinstance(formulation_report, Mapping) or formulation_report.get("status") != "success":
        raise ProductionOrderError("A successful formulation report is required.")
    qc = formulation_report.get("quality_control")
    if not isinstance(qc, Mapping) or qc.get("passed") is not True:
        raise ProductionOrderError("A QC-passed formulation report is required.")
    base_weight = _positive(formulation_report.get("batch_weight_kg"), "formulation_report.batch_weight_kg")
    quantities = formulation_report.get("quantities_kg")
    selected = formulation_report.get("selected_ingredient_samples")
    if not isinstance(quantities, Mapping) or not quantities or not isinstance(selected, Mapping) or not selected:
        raise ProductionOrderError("Formulation report must contain quantities_kg and selected_ingredient_samples.")
    if not isinstance(ingredient_catalog, Mapping) or not isinstance(ingredient_catalog.get("ingredients"), list):
        raise ProductionOrderError("ingredient_catalog.ingredients must be a list.")
    names: dict[str, str] = {}
    for item in ingredient_catalog["ingredients"]:
        if not isinstance(item, Mapping):
            raise ProductionOrderError("Every catalogue ingredient must be an object.")
        ingredient_id = _text(item.get("ingredient_id"), "catalogue ingredient_id")
        name = _text(item.get("name"), f"catalogue {ingredient_id}.name")
        if ingredient_id in names or name in names.values():
            raise ProductionOrderError("Catalogue ingredient IDs and names must be unique.")
        names[ingredient_id] = name
    if set(selected) != set(names):
        raise ProductionOrderError("Selected formulation samples must cover exactly the catalogue ingredient IDs.")
    scale = target_weight / base_weight
    demand_by_id: dict[str, Decimal] = {}
    demand_rows = []
    for ingredient_id, sample in selected.items():
        if not isinstance(sample, Mapping):
            raise ProductionOrderError(f"Selected sample for {ingredient_id} must be an object.")
        name = names.get(ingredient_id)
        if name is None or name not in quantities:
            raise ProductionOrderError(f"Formulation quantity for catalogue ingredient {ingredient_id} is missing.")
        base_quantity = _nonnegative(quantities[name], f"quantities_kg.{name}")
        required = base_quantity * scale
        if not required.is_finite():
            raise ProductionOrderError(f"Scaled demand for {ingredient_id} is not finite.")
        demand_by_id[ingredient_id] = required
        demand_rows.append({
            "ingredient_id": ingredient_id,
            "ingredient_name": name,
            "sample_id": _text(sample.get("sample_id"), f"{ingredient_id}.sample_id"),
            "formulation_quantity_kg": float(base_quantity),
            "required_quantity_kg": float(required),
        })

    try:
        inventory = evaluate_inventory_ledger(inventory_ledger, as_of_date=planned_at.date().isoformat())
    except IngredientInventoryError as exc:
        raise ProductionOrderError(f"Inventory ledger validation failed: {exc}") from exc

    allocations: dict[str, list[dict[str, Any]]] = {}
    shortages = []
    for demand in demand_rows:
        ingredient_id = demand["ingredient_id"]
        remaining = demand_by_id[ingredient_id]
        candidates = [
            lot for lot in inventory["lots"]
            if lot["ingredient_id"] == ingredient_id
            and lot["sample_id"] == demand["sample_id"]
            and lot["inventory_status"] == "available"
            and lot["available_to_issue_kg"] > 0
        ]
        candidates.sort(key=lambda lot: (
            lot["expiry_date"] is None,
            lot["expiry_date"] or "9999-12-31",
            lot["receipt_date"],
            lot["lot_id"],
        ))
        ingredient_allocations = []
        for lot in candidates:
            lot_available = Decimal(str(lot["available_to_issue_kg"]))
            lot_take = min(lot_available, remaining)
            if lot_take <= 0:
                continue
            location_balances = lot.get("location_balances_kg", {})
            reserved_by_location: dict[str, Decimal] = {}
            for reservation in lot.get("reservations", []):
                loc = reservation["location"]
                reserved_by_location[loc] = reserved_by_location.get(loc, Decimal("0")) + Decimal(str(reservation["remaining_reserved_kg"]))
            location_remaining = lot_take
            for location in sorted(location_balances):
                free = Decimal(str(location_balances[location])) - reserved_by_location.get(location, Decimal("0"))
                take = min(max(free, Decimal("0")), location_remaining)
                if take > 0:
                    ingredient_allocations.append({
                        "ingredient_id": ingredient_id,
                        "lot_id": lot["lot_id"],
                        "sample_id": demand["sample_id"],
                        "location": location,
                        "quantity_kg": float(take),
                        "expiry_date": lot["expiry_date"],
                    })
                    location_remaining -= take
                if location_remaining <= 0:
                    break
            if location_remaining > 0:
                raise ProductionOrderError(
                    f"Inventory location balances cannot explain available quantity for {ingredient_id}/{lot['lot_id']}."
                )
            remaining -= lot_take
            if remaining <= 0:
                break
        allocations[ingredient_id] = ingredient_allocations
        if remaining > 0:
            shortages.append({
                "ingredient_id": ingredient_id,
                "ingredient_name": demand["ingredient_name"],
                "required_kg": float(demand_by_id[ingredient_id]),
                "allocatable_kg": float(demand_by_id[ingredient_id] - remaining),
                "shortfall_kg": float(remaining),
                "reason": "No sufficient available stock for the exact selected laboratory sample and accepted lot.",
            })

    if shortages:
        return {
            "schema_version": 1,
            "order_id": order_id,
            "status": "blocked_insufficient_inventory",
            "planned_at": planned_at.isoformat(),
            "due_date": due_date.isoformat(),
            "target_batch_weight_kg": float(target_weight),
            "formulation_scale_factor": float(scale),
            "material_requirements": demand_rows,
            "allocations": allocations,
            "shortages": shortages,
            "reservation_events": [],
            "inventory_mutated": False,
            "notice": "Planning only. No reservation, issue, physical production, or stock mutation has occurred.",
        }

    reservation_events = []
    event_index = 1
    for ingredient_id in sorted(allocations):
        for allocation_index, allocation in enumerate(allocations[ingredient_id], start=1):
            reservation_id = f"RES-{order_id}-{ingredient_id}-{allocation_index}"
            reservation_events.append({
                "event_id": f"EV-RES-{order_id}-{event_index:04d}",
                "event_type": "reservation",
                "occurred_at": planned_at.isoformat(),
                "actor": created_by,
                "ingredient_id": ingredient_id,
                "lot_id": allocation["lot_id"],
                "reservation_id": reservation_id,
                "location": allocation["location"],
                "order_reference": order_id,
                "quantity_kg": allocation["quantity_kg"],
            })
            allocation["reservation_id"] = reservation_id
            event_index += 1

    try:
        evaluate_inventory_ledger(
            {"schema_version": inventory_ledger.get("schema_version"), "events": list(inventory_ledger.get("events", [])) + reservation_events},
            as_of_date=planned_at.date().isoformat(),
        )
    except (IngredientInventoryError, TypeError) as exc:
        raise ProductionOrderError(f"Proposed reservations failed inventory validation: {exc}") from exc

    return {
        "schema_version": 1,
        "order_id": order_id,
        "status": "ready_for_reservation",
        "planned_at": planned_at.isoformat(),
        "due_date": due_date.isoformat(),
        "created_by": created_by,
        "target_batch_weight_kg": float(target_weight),
        "formulation_scale_factor": float(scale),
        "formulation_batch_weight_kg": float(base_weight),
        "price_currency": formulation_report.get("price_currency"),
        "material_requirements": demand_rows,
        "allocations": allocations,
        "shortages": [],
        "reservation_events": reservation_events,
        "inventory_mutated": False,
        "notice": "Reservation events are proposed and validated but not appended. Persist them atomically to the authoritative ledger before treating stock as reserved. A plan is not a production issue or physical production record.",
    }
