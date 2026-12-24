# Controlled operational pilot mode

The normal formulation pipeline remains backward compatible. Set the top-level JSON property `"operational_mode": true` only when preparing a controlled, traceable pilot calculation from real supplier-lot evidence.

## Mandatory gates

Operational mode fails closed unless all of the following are true:

- Provisional nutrient-reference basis is disabled.
- `require_lot_intake_reviews`, `require_lot_dispositions`, and `require_inventory_availability` are all true.
- `sample_evaluation_date` and `sample_max_age_days` are explicit. Both the selected sample collection date and its laboratory report date must be within the configured window; future dates and stale evidence block operational calculation.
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
  "inventory_as_of_date": "YYYY-MM-DD",
  "sample_evaluation_date": "YYYY-MM-DD",
  "sample_max_age_days": 90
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


## Operational-readiness report

A successful controlled-pilot calculation now includes a structured `operational_readiness` report with individual checks for measured nutrient evidence, the configured quality-indicator panel, supplier-price freshness, exact lot traceability and human disposition, book inventory availability, and applicable Iranian regulatory assessment. Each check has an explicit status; blocking findings are collected in `blockers` with affected ingredient IDs where available.

A completed optimization is not the same as operational readiness. In particular, if no verified active Iranian rule applies, the regulatory check is `blocked_not_fully_assessed`; `not_assessed` is never treated as conformity. Even when all evaluated rules conform, the overall result remains `requires_human_technical_review`. The report always keeps `feed_release_status` at `not_authorized_by_software` and lists the remaining human actions. It does not certify nutritional adequacy, safety, legal conformity, manufacturability, or suitability for feeding.


## Explicit supplier quotation selection

The ingredient catalogue can optionally retain a `price_history` list per ingredient. Each quote has a unique `quote_id` and its own amount, currency, quote date, and source provenance. When history is supplied, the operator must set `selected_price_id`; the legacy active-price fields must exactly mirror that selected record. The optimizer never selects the newest quote automatically. Operational price freshness is evaluated against the selected quote, and the readiness report carries its quote ID, source provenance, and retained-history count. Historical quotes are retained for audit context and are not used in cost calculations unless explicitly activated.


## Binding inventory acceptance to the selected evidence

When the intake-review, human-disposition and inventory gates are enabled together (as required by operational mode), the pipeline independently revalidates the dossier and intake review embedded in each inventory disposition event. It then requires that:

- the inventory dossier links to the same exact catalogue sample, lot, supplier and laboratory report, including the existing cross-record quality-indicator and document-fingerprint checks;
- the inventory intake review produces the same validated review record used by the selected-sample gate; and
- the inventory human disposition produces the same validated decision record used by the selected-sample gate.

A matching ingredient/lot/sample ID alone is not sufficient. A different laboratory report, intake review or human decision in the inventory ledger blocks the calculation. This closes an evidence-lineage gap between the stock being capped by the optimizer and the evidence/decision that was reviewed for the selected sample. It does not authenticate the human decision, verify physical stock, or authorize feed release.

## Selected sample and laboratory report freshness

Operational mode requires `sample_evaluation_date` and `sample_max_age_days`, independently of the supplier price freshness controls. The software checks both `sampled_at` and the linked laboratory `analysis_date` for every selected ingredient sample. A future date or either date older than the configured maximum blocks the operational calculation. The output's `sample_freshness` section reports both ages, the selected sample ID and report ID.

The age window is an explicit operator/QA policy. It is not a universal scientific shelf-life, a guarantee that a nutrient value remains representative, or an Iranian legal limit. Set it according to ingredient stability, storage conditions, analytical scope, supplier/lot controls and qualified QA review. The normal research/non-operational mode remains backward compatible and does not require these fields.


## Profile-aware nutrient evidence coverage

Every formulation-pipeline result now includes a `nutrient_coverage` report. It evaluates the exact normalized optimizer constraints for the selected profile and phase against every explicitly selected ingredient sample. Each required nutrient must have a semantically matching laboratory result with `result_type: measured`; the nutrient identifier, unit, basis, analytical form, digestibility method and energy system are kept distinct. Missing, predicted/calculated or mismatched evidence is reported as uncovered.

The operational-readiness report also includes a `profile_aware_nutrient_coverage` check with the report summary and selected profile/phase. The existing operational pipeline still enforces the measured-result gate before optimization; this report makes the coverage result visible and auditable rather than weakening or replacing that gate.

In research mode, incomplete coverage is reported but does not add a new blocker or prevent existing research workflows. In operational mode, all existing gates continue to apply. A complete coverage report is not proof of nutritional adequacy, laboratory accuracy, safety, legal conformity, manufacturability or permission to feed.
