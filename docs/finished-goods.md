# Finished-goods inventory and dispatch

## Scope

`src/finished_goods.py` provides an append-ordered ledger for finished-feed batch receipts, customer dispatches and subsequent human quality holds / hold releases. Stock is derived by replaying the event history; the module never edits or persists the user's ledger.

## Batch receipt gate

A `production_receipt` must include the exact completed production execution report, finished-product quality evidence report and human disposition report. The batch/order/execution/sample identities must match. The quality report must also carry a non-empty, duplicate-free list of consumed ingredient lots with reservation IDs and actual issued kilograms; the derived stock report preserves this genealogy alongside every customer dispatch. The quality report must be `evidence_complete_for_human_decision`, and the human decision must be `released_for_intended_use`. Rejected, held, incomplete or mismatched records cannot enter finished-goods stock.

The packed quantity must not exceed the execution's reported finished quantity. Package count multiplied by package size must equal the recorded packed kilograms. A single receipt per batch is supported in schema version 1.

## Customer-order allocation and dispatch

A `sales_order_reservation` event allocates a specific quantity and package count from one batch to a customer order. The ledger calculates unreserved stock and prevents two orders from reserving the same packages. A `sales_order_release` event can return unused allocation to the unreserved pool.

A `dispatch` event must reference the exact sales reservation and identify the batch, product code, customer, customer order, dispatch reference, location, package count and quantity. Dispatch is checked against the exact batch product, location balance, remaining package count, expiry date and any active quality hold. Dispatch quantity must be an exact multiple of the package size.

`propose_sales_order_reservation` and `propose_batch_dispatch` create proposed events without changing the ledger. The caller must append it to the authoritative ledger through a transaction-safe process, then re-evaluate the ledger. Duplicate event IDs and dispatch references are rejected.

## Quality hold

A `hold` event requires a reason, approver, authorization reference and evidence/case reference. While held, a batch cannot be dispatched. A separate `hold_release` event requires its own approver, authorization and reference. Both are append-only events; previous history is not overwritten.

## CLI

```powershell
# Evaluate stock
python -m src.finished_goods_cli path/to/finished-goods-ledger.json --as-of-date 2026-12-31 --output path/to/finished-goods-stock-report.json

# Propose allocation of 50 kg (5 x 10 kg bags) to a customer order
python -m src.finished_goods_cli path/to/finished-goods-ledger.json --as-of-date 2026-12-31 --propose-reservation --batch-id BATCH-001 --customer-id CUSTOMER-001 --customer-order-id SO-001 --reservation-id RES-SO-001 --quantity-kg 50 --occurred-at 2026-12-31T09:00:00+03:30 --actor "Sales planner" --location "Finished Goods A" --output path/to/sales-reservation-proposal.json

# Propose dispatch against the exact persisted reservation
python -m src.finished_goods_cli path/to/finished-goods-ledger.json --as-of-date 2026-12-31 --propose-dispatch --batch-id BATCH-001 --customer-id CUSTOMER-001 --customer-order-id SO-001 --reservation-id RES-SO-001 --quantity-kg 20 --occurred-at 2026-12-31T14:00:00+03:30 --actor "Dispatch operator" --location "Finished Goods A" --dispatch-reference DN-001 --reference SO-001 --output path/to/dispatch-proposal.json
```

Reservation and dispatch commands produce proposed events only. Append each reviewed event to the authoritative ledger in chronological order through a transaction-safe process, then re-evaluate the ledger. A dispatch proposal requires the reservation event to have already been persisted.

The schema supports `sales_order_reservation` and `sales_order_release` events in addition to receipts, dispatches and quality holds. The schema is `schemas/finished-goods-ledger.schema.json`; `examples/finished-goods-ledger.template.json` is illustrative and its embedded report objects must be replaced with actual validated records.

## Limitations

This is book inventory, not a physical count, ERP or accounting system. It does not authenticate customer orders, transport documents, carrier handover, delivery receipt, commercial authority, safety or regulatory compliance. It does not implement partial bags, repacking, returns, transfers, multi-receipt batches or concurrent database transactions. A dispatch event is a recorded operator action, not proof that goods physically left the facility or reached a customer.
