# Ingredient lot inventory ledger

## Purpose and scope

The inventory ledger derives book stock for each ingredient lot from an append-ordered event list. Version 1 supports three event types:

1. **receipt** — records the quantity received, supplier, warehouse location and optional expiry date. Receipt always starts in quarantine.
2. **disposition** — embeds the dossier, configured receipt checklist and human disposition record. The same validators used by the intake/disposition workflow are rerun. Only a structurally valid \`accepted_for_use\` disposition makes the lot eligible for issue.
3. **issue** — records a quantity consumed by a production/order reference. Issues are rejected for quarantined, held, rejected or expired lots and cannot exceed the remaining book balance.

Balances are calculated from the events; the caller does not submit a trusted stock balance. Quantities are in kg. Decimal arithmetic is used for accumulation and over-issue checks.

## Event ordering and identity

- Events must be supplied in chronological order and have unique event IDs.
- Each lot has exactly one receipt event and one final disposition event in version 1.
- The receipt's ingredient, lot, receipt ID, supplier ID and calendar date must match the dossier and intake review embedded in the disposition event.
- The human disposition must match the same ingredient, lot, sample and receipt. Its timestamp must follow receipt and recorded checklist evidence.
- Every issue references the same ingredient and lot, occurs after the human decision, and includes an actor and production/order reference.
- An optional expiry date is explicit. No shelf life is inferred. A lot is treated as expired after that date; issues after expiry are rejected. A fully issued lot is reported as `depleted`, not `available`.

Returns, transfers, adjustments, multiple receipts for one lot, partial disposition reversals, reservations, FEFO picking, and multi-location transfers are deliberately outside schema version 1. Do not edit historical events to correct a record; a future version must introduce explicit correction/reversal events.

## Important limits

The report is **book inventory**, not a physical weighbridge/silo measurement. It does not authenticate staff identities or authority, certify feed safety, establish Iranian legal compliance, verify warehouse conditions, or authorize release. An accepted human disposition is required as a workflow condition, but remains a recorded assertion. The inventory module is not an ERP, accounting ledger, or warehouse-control system.

## CLI

Evaluate the ledger at an explicit local business date:

\`\`\`powershell
python -m src.ingredient_inventory_cli .\examples\ingredient-inventory-ledger.template.json --as-of 2026-12-01 --output .\reports\inventory.json
\`\`\`

The as-of date is mandatory so expiry handling is reproducible. See [ingredient-inventory-ledger.schema.json](../schemas/ingredient-inventory-ledger.schema.json).

## Formulation integration

The formulation pipeline can optionally require inventory availability:

- \`require_inventory_availability: true\`
- \`inventory_ledger\`: the validated event ledger
- \`inventory_as_of_date\`: explicit ISO date

For every selected catalogue sample, the gate requires an exact match on ingredient ID, lot ID and sample ID to an available lot. It then caps that ingredient's optimizer maximum inclusion at the remaining book stock. Quarantined, rejected, held, expired, missing, or insufficient lots block formulation. The optimizer cannot consume more of a selected lot than its derived available balance. This is still a book-stock constraint, not confirmation of physical stock.

The inventory gate is independent of the other optional dossier/intake flags because the inventory disposition event itself contains and validates the dossier, checklist and decision.
