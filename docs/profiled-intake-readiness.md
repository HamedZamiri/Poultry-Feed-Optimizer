# Profile-aware intake evidence readiness

This report connects the ingredient collection worksheet to the exact nutrient panel required by a selected broiler or layer profile and phase. It is intended to show which laboratory tests are still missing before real laboratory reports are available.

## Request

Create a JSON request with two top-level objects:

- `intake_worksheet`: the collection worksheet object (same structure as `examples/ingredient-data-intake.template.json`).
- `profile_request`: the arguments accepted by `build_laboratory_test_plan`: `profile_id`, `phase_id`, `phase_observation`, and optionally explicit `feed_intake`, `requirements`, and `allow_provisional_reference_basis`.

The ingredient IDs and names are taken from the worksheet. Every sample in each ingredient is audited against every required nutrient for the selected profile/phase. Layer production still needs explicit `age_weeks`; daily-intake requirements still need explicit feed-intake value, unit, and basis.

## Run

```powershell
python -m src.profiled_intake_readiness_cli .\path\to\profiled-intake-request.json --output .\reports\profiled-intake-readiness.json
```

The output must be new; existing reports are never overwritten.

## Statuses

- `measured_covered`: exact nutrient ID, unit, basis, analytical form, digestibility method and energy system match; result type is measured; report ID exactly matches the enclosing sample report.
- `missing`: no record for the required nutrient.
- `predicted_or_calculated`: present, but not measured laboratory evidence.
- `metadata_mismatch`: semantic metadata differs; no automatic conversion is attempted.
- `report_link_mismatch`: measured result is not linked to the exact sample report ID.
- `invalid_result`: value is not a finite non-negative number, analysis method is absent, or source provenance is incomplete.

The report does not determine whether a laboratory or report is authentic, whether methods are suitable, or whether measured values are accurate or representative. It is not a nutritional adequacy, ingredient acceptance, safety, Iranian legal conformity, manufacturing or feed-release decision. Finished-feed constraints are not ingredient acceptance limits. It never modifies the worksheet or invents values.
