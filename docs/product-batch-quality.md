# Finished-feed batch quality and traceability

## Purpose

This module links a finished-feed sample and its laboratory report to an exact completed production execution, production order, and the ingredient lots recorded in that execution. It also validates an explicit human disposition for the batch.

## Evidence contract

The operator supplies:
- exact batch, order, execution and finished-product sample IDs;
- sampling date, sampler, method and sampling-plan reference;
- the applicable customer/site/product specification reference;
- a non-empty list of required test IDs configured by the responsible quality function;
- laboratory name, report ID/date, and measured results with exact units, methods, test dates and report linkage.

The application checks sample identity, chronology, duplicate/unconfigured tests, result provenance and completeness against the configured test list. Numeric and qualitative results are retained as reported. No units are converted and no legal or customer acceptance limits are invented or evaluated.

A complete evidence report means only that all configured test IDs have measured results. It is not a pass against product specifications, safety certification, regulatory conformity, or product release.

## Human disposition

`build_product_batch_disposition` records one of:
- `released_for_intended_use`
- `rejected`
- `hold`

A release decision is blocked if configured quality evidence is incomplete. The decision must identify the exact batch/order/execution/sample, decision maker, role, authorization reference, timezone-aware timestamp, rationale and supporting evidence references. The software does not authenticate the person or authority and does not authorize physical dispatch or sale.

## Traceability boundary

The report extracts ingredient/lot/reservation references and sums the recorded issued kilograms for each reservation from the production execution's proposed issue events. It rejects duplicate issue-event IDs and event references that do not identify the exact execution and batch. These are execution records, but they remain proposed inventory events until committed transactionally to the authoritative inventory ledger. The report therefore provides traceability from the supplied production record, not proof of an independently reconciled physical stock movement.

## CLI

Evidence report:

```powershell
python -m src.product_batch_quality_cli path/to/finished-product-sample.json path/to/production-execution-report.json path/to/production-order-plan.json --output path/to/batch-quality-report.json
```

With a human disposition:

```powershell
python -m src.product_batch_quality_cli path/to/finished-product-sample.json path/to/production-execution-report.json path/to/production-order-plan.json --disposition path/to/batch-disposition.json --output path/to/batch-quality-and-disposition.json
```

The sample and disposition JSON contracts are documented in `schemas/product-batch-sample.schema.json` and `schemas/product-batch-disposition.schema.json`. The template is illustrative; required tests and product criteria must be configured from the actual applicable specification.
