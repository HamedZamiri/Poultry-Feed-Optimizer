# Controlled operational pilot mode

The normal formulation pipeline remains backward compatible. Set the top-level JSON property `"operational_mode": true` only when preparing a controlled, traceable pilot calculation from real supplier-lot evidence.

## Mandatory gates

Operational mode fails closed unless all of the following are true:

- Provisional nutrient-reference basis is disabled.
- `require_lot_intake_reviews`, `require_lot_dispositions`, and `require_inventory_availability` are all true.
- Every selected ingredient has a defined `ingredient_class`.
- Every selected sample has supplier and lot identity.
- Every nutrient actually used as an optimizer constraint has a measured, report-linked laboratory result for every selected ingredient sample. A measured result for an unrelated nutrient does not qualify a predicted/calculated optimizer input.
- Other supplementary nutrient values may be `predicted` or `calculated` only when their method and source provenance are fully recorded by the catalogue validator; their counts are shown in the operational-readiness report. A sample supported only by literature/prediction is not accepted.
- Every selected sample has a non-empty panel of measured, report-linked quality indicators. The responsible QA person must still confirm that the panel is complete for the ingredient and intended use.
- The existing lot intake, human disposition, and exact lot/sample inventory validators must pass.

The existing catalogue validator continues to require dated price quotes, currency, source, laboratory identity, report ID, analysis date, and explicit nutrient units/basis/method/provenance.

## Important regulatory hold

The Iran regulatory profile currently contains no verified active numeric rules. Accordingly, a successful controlled-pilot calculation can still report:

- `blocked_pending_verified_iranian_rules_or_required_tests`

This is intentional. It means the mathematical formulation may be reviewed as a pilot calculation, but it is **not cleared for manufacture or feeding**. A future verified official rule set can change the result only after its current edition, legal status, scope, units, clauses, and effective dates are verified and tested.

Even if every loaded rule is conforming, the software reports `feed_release_status: not_authorized_by_software`. Human QA and qualified poultry-nutrition review remain mandatory.

## Example request fragment

Add this property to the existing profile request; do not remove or replace the other fields:

```json
{
  "operational_mode": true,
  "require_lot_intake_reviews": true,
  "require_lot_dispositions": true,
  "require_inventory_availability": true,
  "inventory_as_of_date": "YYYY-MM-DD"
}
```

The fragment is illustrative, not a complete runnable request. The corresponding `inventory_ledger`, `lot_intake_reviews`, exact selected sample IDs, measured analyses, quality indicators, and human decisions must be supplied from actual records. Never fill these fields with synthetic values to bypass the gates.

## Run

```powershell
python -m src.profile_main .\path\to\operational-request.json --output .\reports\operational-formulation.json
```

All selected ingredient prices must use one common currency. The optimizer does not perform implicit currency conversion; if supplier quotations use different currencies, convert them beforehand using an explicit, dated, traceable exchange-rate assumption.
Review `operational_readiness`, `regulatory_compliance`, `quality_control`, `lot_traceability`, and `inventory_control` in the output. The nine manufacturing stages remain software simulations and do not control physical equipment.

 
## Supplier price freshness

Operational pilot requests must provide both `price_evaluation_date` (an explicit ISO date) and `price_max_age_days` (a non-negative integer approved for the procurement context). Each selected ingredient quotation is checked against that date. Future-dated quotations and quotations older than the configured window block the calculation. The report records each selected quote date and age. The window is a configurable control, not a claim about a universal market-validity period; the operator/procurement owner must choose it. Historical quotations remain in the catalogue and are not deleted. The normal non-operational research/calculation mode remains backward compatible and does not enforce this gate.
