# Profile-aware measured nutrient coverage

Use this preflight before a controlled formulation to see whether every selected ingredient sample has a measured laboratory result for every nutrient constraint in the chosen profile and phase.

## Run

Create a JSON request using the same profile/phase identity, phase observation, ingredient catalogue, exact sample selection, and optional explicit feed-intake assumption used by the formulation pipeline. For example, the top-level keys are:

- `profile_id`
- `phase_id`
- `phase_observation`
- `ingredient_catalog`
- `sample_selection`
- optional `feed_intake` (required when daily-intake requirements are selected)
- optional `requirements` (otherwise the versioned source-backed profile requirements are resolved automatically)
- optional `allow_provisional_reference_basis: true` only when explicitly acknowledging a source whose analytical basis is provisional (currently relevant to the Ross reference data)

Then run:

```powershell
python -m src.nutrient_coverage_cli .\path\to\coverage-request.json --output .\reports\nutrient-coverage.json
```

The output path must be new; existing reports are never overwritten.

## Interpretation

The report evaluates each selected ingredient/sample against each nutrient constraint. It shows the configured minimum/maximum, measured value, analytical method, source provenance and laboratory report ID/date where available. A slot counts as covered only when the exact semantic nutrient ID is present, its unit, analytical basis, analytical form, digestibility method and energy system match the selected requirement, the result type is `measured`, and each measured analysis explicitly carries a `laboratory_report_id` equal to the enclosing sample's `analysis_report.report_id`.

Missing, predicted or calculated records, malformed numeric/provenance records, missing or mismatched laboratory report IDs, and metadata mismatches remain uncovered. The audit requires exactly one explicit sample selection for every catalogue ingredient, matching the formulation pipeline's selection boundary. No total-to-digestible, SID, available-phosphorus, ME/AMEn, dry-matter/as-fed, or other conversion is inferred. Layer daily-intake requirements are converted only with an explicit feed-intake value, unit and basis. Layer production age-banded mineral requirements also need explicit `age_weeks`.

When `requirements` is omitted, the report resolves the selected profile/phase from the project's source-backed reference catalogue. For layer production it also resolves the configured age band. The report does not create missing requirements or infer nutrient needs from another profile. The Ross reference basis remains blocked by default; set `allow_provisional_reference_basis: true` explicitly only after reviewing and accepting that source-basis limitation.

This is a preflight evidence-coverage report, not a nutritional adequacy calculation, safety assessment, legal-conformity decision, manufacturing approval, or authorization to feed. A fully covered report does not prove that the analyses are accurate, representative, current, or suitable; all existing operational, lot, inventory, regulatory and qualified human-review gates remain in force.
