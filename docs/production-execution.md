# Production execution and reconciliation

## Purpose

`src/production_execution.py` validates operator-entered execution records against a ready production-order plan and reservation events already persisted in the inventory ledger. It produces proposed stock issue events, releases unused reservations, and reports planned-versus-actual ingredient variances.

## API

```python
from src.production_execution import build_production_execution_report

report = build_production_execution_report(
    execution=execution_record,
    order_plan=production_order_plan,
    inventory_ledger=ledger_with_persisted_reservations,
)
```

## Required evidence

Each weighment identifies the exact reservation, ingredient, lot, warehouse location, positive actual mass in kg, timezone-aware measurement timestamp, unique scale ticket ID, and unique event ID. The weighment time must fall inside the execution interval. Actual issue cannot exceed the reserved quantity. Repeated scale ticket IDs and reservation identity mismatches are rejected.

The record includes execution/order/batch IDs, operator, start/end timestamps, completed or aborted status, finished product mass, and recorded process loss. Aborted runs cannot report finished product mass.

## Reconciliation

- Actual issues are proposed against the exact reservation and validated by replaying the inventory ledger.
- Any unused reserved quantity is proposed as a reservation-release event at execution end.
- Per-ingredient variance compares actual issue against reserved planned quantity.
- Mass balance reports ingredient input minus finished product and recorded process loss. It is always marked `requires_human_review`; it is not an automatic pass/fail criterion. Moisture changes, work-in-process, rework, samples, dust and scale uncertainty are not fully modelled.
- The result includes a derived inventory report after proposed events but does not mutate or persist the source ledger.

## CLI

```powershell
python -m src.production_execution_cli path/to/execution.json path/to/order-plan.json path/to/inventory-ledger-with-reservations.json --output path/to/execution-reconciliation.json
```

## Operational boundary

This module does not read scales or PLCs, verify scale calibration, authenticate the operator, operate equipment, or confirm physical production. It validates supplied records and references only. The caller must persist proposed issue/release events atomically to the authoritative ledger and prevent concurrent duplicate execution commits. Production completion, mass balance, quality release, food/feed safety and regulatory conformity require separate authorized human review and appropriate plant systems.
