# Ingredient lot inventory ledger

## Purpose

The event ledger derives book stock for each ingredient lot and warehouse location. Version 1 accepts the original receipt, human disposition and issue events, plus operational events for transfers, reservations, reservation releases, returns and approved adjustments. Quantities remain in kg; no automatic unit conversion is performed.

## Event types

- **receipt** — records supplier, lot, receipt, quantity, initial location and optional explicit expiry date. A new lot starts in quarantine.
- **disposition** — embeds the dossier, configured receipt checklist and human disposition record. The existing validators are rerun; only a structurally valid \`accepted_for_use\` decision enables stock operations.
- **transfer** — moves quantity between two distinct locations for the same lot. It cannot move reserved stock.
- **reservation** — earmarks unreserved stock at a location for an order reference. It does not reduce physical book balance but reduces available-to-issue quantity.
- **reservation_release** — releases part or all of an existing reservation.
- **issue** — consumes unreserved stock, or consumes stock against a matching reservation ID. An issue cannot exceed the location balance.
- **return** — returns unused quantity against a specific issue event. Cumulative returns cannot exceed that issue's unreturned quantity. Returns after expiry are blocked from returning to usable stock.
- **adjustment** — records an increase or decrease with reason, approver, authorization reference and source document. Decreases cannot consume reserved stock. Adjustments change book stock based on a recorded human approval; they do not prove a physical count.

Each event has a unique event ID, actor and timezone-aware timestamp. Events must be supplied in chronological order. Each lot still has one receipt and one final disposition in schema version 1. Do not edit historical events to correct a record; corrections must be recorded as new adjustment events with supporting evidence.

## Multi-location balances

The report includes balances per location, total lot book balance, outstanding reservations, and unreserved quantity. A transfer changes location balances but not the lot's total balance. Reserved stock is excluded from unreserved availability and cannot be transferred or consumed by an unreserved issue.

## FEFO planning

\`plan_fefo_allocations\` creates a **planning-only** allocation by earliest expiry date first (FEFO), then receipt date and lot ID. Lots without an expiry date are considered after dated lots. The planner excludes blocked, quarantined, expired and depleted stock, and reports any shortfall.

The FEFO planner does not reserve stock. To lock a planned quantity, append reservation events to the ledger and re-evaluate it. Planning is not a production issue.

CLI example:

\`\`\`powershell
python -m src.ingredient_inventory_cli .\examples\ingredient-inventory-ledger.template.json --as-of 2026-12-01 --fefo-ingredient corn --fefo-quantity-kg 750 --output .\reports\inventory-and-fefo.json
\`\`\`

For balances only:

\`\`\`powershell
python -m src.ingredient_inventory_cli .\examples\ingredient-inventory-ledger.template.json --as-of 2026-12-01 --output .\reports\inventory.json
\`\`\`

## Formulation integration

The optional pipeline gate (\`require_inventory_availability: true\`) matches each selected catalogue sample to an exact ingredient ID, lot ID and sample ID, then caps the optimizer's maximum inclusion at the unreserved book balance. It blocks if no exact match exists, the lot is not human-accepted, it is expired/depleted, or the available quantity is below the ingredient's minimum inclusion. Reserved stock is not available to the optimizer.

## Important limits

This is derived book inventory, not a physical weighbridge/silo measurement. The system does not authenticate staff or authority, certify feed safety, establish Iranian legal compliance, verify warehouse conditions, or authorize release. An adjustment is a recorded assertion, not an independently verified stock count. The ledger is not an ERP, accounting ledger, or warehouse-control system. See [the JSON Schema](../schemas/ingredient-inventory-ledger.schema.json).
