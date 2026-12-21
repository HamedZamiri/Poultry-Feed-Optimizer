# Production order planning

## Purpose

`src/production_orders.py` scales a successful, QC-passed formulation to a target production batch, calculates ingredient demand, matches exact selected laboratory sample IDs to accepted inventory lots, and allocates stock by FEFO.

## API

```python
from src.production_orders import build_production_order_plan

plan = build_production_order_plan(
    order=order_request,
    formulation_report=formulation_report,
    ingredient_catalog=ingredient_catalog,
    inventory_ledger=inventory_ledger,
)
```

The order request uses schema version 1 and requires `order_id`, `target_batch_weight_kg`, timezone-aware `planned_at`, `due_date`, and `created_by`.

## Controls

- The formulation report must be successful and its independent QC result must have `passed: true`.
- Ingredient IDs and names are resolved through the supplied catalogue; demand is scaled from the report batch weight to the requested target weight.
- Inventory is matched by exact ingredient ID and selected sample ID. Quarantined, held, rejected, expired, depleted, and already-reserved stock is excluded by the inventory evaluator.
- FEFO sorts eligible lots by expiry date, then receipt date and lot ID. Within a lot, locations are allocated in deterministic name order.
- If any ingredient has a shortfall, the whole order is blocked and no reservation events are proposed.
- If fully covered, the result contains reservation events. The module validates those events against a copy of the supplied ledger but does not append them or mutate stock.
- Reservation events must be persisted atomically by the caller to the authoritative ledger before stock is considered reserved. Concurrent order planning requires serialized ledger updates or a transactional storage layer; this in-memory planner is not a concurrency-control system.

## Execution boundary

This module does not issue stock, control factory equipment, confirm actual production, or record actual consumption/yield. The existing nine-stage manufacturing module remains a software simulation. Actual production and reconciliation need separate operator-confirmed execution records, calibrated weighment evidence, and a persistent transactional store.

The plan is operational planning evidence only; it is not regulatory, safety, quality, or release certification.
