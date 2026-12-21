# Formulation what-if scenarios

The module `src/formulation_scenarios.py` re-solves the same linear program under explicit, user-supplied assumptions.

## Add scenarios to the formulation request

The CLI reads the entire JSON object and forwards its top-level keys to `run_formulation_pipeline`. Therefore, scenarios belong in the **root object** of the same JSON file used for the normal formulation—not in a separate array passed as the whole file.

Add a `what_if_scenarios` property alongside `profile_id`, `phase_id`, `ingredient_catalog`, and the other normal request properties:

```json
{
  "profile_id": "broiler_ross_as_hatched_2_0_3_5kg",
  "phase_id": "starter",
  "phase_observation": {
    "age_days": 5
  },
  "ingredient_catalog": {},
  "sample_selection": {},
  "batch_weight_kg": 1000,
  "what_if_scenarios": [
    {
      "scenario_id": "corn_price_up_10pct",
      "price_multipliers": {
        "Corn": 1.10
      }
    },
    {
      "scenario_id": "soybean_meal_quote_update",
      "price_overrides": {
        "Soybean Meal": 0.42
      }
    },
    {
      "scenario_id": "soybean_meal_stock_limited",
      "max_inclusion_kg": {
        "Soybean Meal": 350.0
      }
    }
  ]
}
```

The empty catalogue and selection objects are placeholders to show placement only; this fragment is not a runnable formulation request. Use the complete structure and real data from your existing request file. The repository example at [formulation-scenarios.example.json](../examples/formulation-scenarios.example.json) contains the ready-to-copy top-level property.

## Supported scenario inputs

Each item in `what_if_scenarios` has a unique `scenario_id` and may include:

- `price_multipliers`: multiply selected ingredient prices (for example 1.10 means +10%).
- `price_overrides`: set an absolute price per kg for selected ingredients.
- `max_inclusion_kg`: impose a lower availability cap for selected ingredients.

A scenario cannot set both a multiplier and absolute override for the same ingredient. Availability caps may only reduce the configured maximum inclusion and cannot fall below the configured minimum. The function always includes a baseline result.

## Output

Each feasible scenario reports re-optimized ingredient quantities, total cost, cost per kg, change against baseline, ingredient quantity changes, and achieved nutrient values. Infeasible scenarios are reported explicitly and do not invalidate other scenarios. The lowest-cost feasible scenario is identified.

All scenarios preserve the baseline nutrient constraints, nutrient metadata, analytical basis, selected ingredient analyses, and batch weight. The module does not change or mutate caller input.

## Run

After adding the property to the normal request file, run the same command as before:

```powershell
python -m src.profile_main .\\examples\\my-formulation.json --output .\\reports\\my-formulation-report.json
```

The report includes `scenario_analysis`. If `what_if_scenarios` is omitted, the normal formulation runs as before and `scenario_analysis` is `null`.

## Interpretation and limitations

Scenarios are deterministic mathematical what-if analyses, not supplier-price forecasts or verified availability. The user must supply realistic prices and stock caps in the same currency and per-kg basis as the baseline. This module does not compare different currencies, dates, nutrient targets, ingredient samples, or biological outcomes. It does not certify safety, Iranian legal compliance, lot release, or bird performance.

All ingredient names must exactly match the names in the selected ingredient matrix/catalogue. Replace every illustrative name and value with the actual catalogue name and a current, source-attributed price/availability assumption before use. The example price values are not market quotes or recommendations.
