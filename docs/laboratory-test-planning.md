# Profile-aware laboratory nutrient test planning

Use this tool before requesting ingredient analyses from a laboratory. It creates one test checklist per ingredient and includes every nutrient constraint required by the selected broiler/layer profile and phase.

The planner resolves the project's versioned source-backed requirements. Some Ross reference values have a provisional analytical-basis interpretation and remain blocked unless the request explicitly sets `allow_provisional_reference_basis: true` after review. It does not create ingredient values, sample IDs, lab results, analytical methods, or ingredient acceptance limits.

## Run

Create a request JSON file with:
- `profile_id`
- `phase_id`
- `phase_observation` (the same selection observation used by formulation)
- `ingredients`: one entry per ingredient, with `ingredient_id` and `name`; optional `ingredient_class`, `supplier`, `lot_id`, and `sample_id`
- optional `feed_intake` when a selected profile requirement is expressed as daily intake
- optional `requirements` only when supplying a complete, explicitly source-attributed requirement set instead of the built-in profile data
- optional `allow_provisional_reference_basis: true` only after explicitly reviewing the provisional source basis

Example request for broiler starter (the Ross source-basis acknowledgement is explicit here; review the source limitation before using it):

```json
{
  "profile_id": "broiler_ross_as_hatched_2_0_3_5kg",
  "phase_id": "starter",
  "phase_observation": {
    "age_days": 5
  },
  "allow_provisional_reference_basis": true,
  "ingredients": [
    {
      "ingredient_id": "corn",
      "name": "Corn",
      "ingredient_class": "cereal_grain",
      "supplier": "Supplier name",
      "lot_id": "Supplier lot reference"
    },
    {
      "ingredient_id": "soybean_meal",
      "name": "Soybean Meal",
      "ingredient_class": "soybean_meal",
      "supplier": "Supplier name",
      "lot_id": "Supplier lot reference"
    }
  ]
}
```

Run:

```powershell
python -m src.laboratory_test_plan_cli .\path\to\lab-test-plan-request.json --output .\reports\lab-test-plan.json
```

The output path must be new; existing reports are never overwritten.

For layer production, include `age_weeks` in `phase_observation` so age-banded calcium and phosphorus requirements can be resolved. If daily-intake requirements are selected, supply the explicit `feed_intake` value, unit, and basis. The planner will not guess feed intake.

## How to use the plan

For every ingredient/sample, ask the laboratory to provide results for the listed nutrient identities and to state the analytical method, numeric result, unit, and analytical basis. Preserve the laboratory's original wording and report. A qualified nutritionist or QA reviewer must map the reported result to the project's exact semantic nutrient ID and confirm that the analytical form, digestibility method, energy system, and basis are genuinely equivalent.

When results are entered into the ingredient catalogue, every `result_type: "measured"` nutrient record must include `laboratory_report_id` equal to that sample's exact `analysis_report.report_id`. This is required by the catalogue validator and profile-aware evidence coverage gate.

The `finished_feed_constraint` in each panel row is included only to explain why the nutrient is requested. Its minimum/maximum is a finished-feed formulation constraint, not an ingredient acceptance limit and not a laboratory pass/fail threshold.

The plan covers only nutrients used by the selected optimizer profile/phase. It does not replace a QA-defined ingredient quality panel (for example, mycotoxin, microbiological, processing, oxidation, or contaminant tests). Those requirements must be separately established for the ingredient, supplier, lot, intended use, and current Iranian requirements.

No total/digestible/available, SID/AID, ME/AMEn, dry-matter/as-fed, or unit conversion is inferred. The report is not a laboratory method validation, safety assessment, Iranian legal conformity decision, manufacturing approval, or authorization to feed.
