# Formulation what-if scenarios

The module src/formulation_scenarios.py re-solves the same linear program under explicit, user-supplied assumptions.

## Supported scenario inputs

Each scenario has a unique scenario_id and may include:

- price_multipliers: multiply selected ingredient prices (for example 1.10 means +10%).
- price_overrides: set an absolute price per kg for selected ingredients.
- max_inclusion_kg: impose a lower availability cap for selected ingredients.

A scenario cannot set both a multiplier and absolute override for the same ingredient. Availability caps may only reduce the configured maximum inclusion and cannot fall below the configured minimum. The function always includes a baseline result.

## Output

Each feasible scenario reports re-optimized ingredient quantities, total cost, cost per kg, change against baseline, ingredient quantity changes, and achieved nutrient values. Infeasible scenarios are reported explicitly and do not invalidate other scenarios. The lowest-cost feasible scenario is identified.

All scenarios preserve the baseline nutrient constraints, nutrient metadata, analytical basis, selected ingredient analyses, and batch weight. The module does not change or mutate caller input.

## Interpretation and limitations

Scenarios are deterministic mathematical what-if analyses, not supplier-price forecasts or verified availability. The user must supply realistic prices and stock caps in the same currency and per-kg basis as the baseline. This module does not compare different currencies, dates, nutrient targets, ingredient samples, or biological outcomes. It does not certify safety, Iranian legal compliance, lot release, or bird performance.


## JSON files

The optional pipeline argument can be supplied directly in the same JSON request accepted by `src/profile_main.py`. A reusable input shape is documented in [the scenario schema](../schemas/formulation-scenarios.schema.json), with illustrative ingredient names and values in [the example](../examples/formulation-scenarios.example.json). Replace all illustrative values with the selected catalogue names and current, source-attributed prices/availability before use.
