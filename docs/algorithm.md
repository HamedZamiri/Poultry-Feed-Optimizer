# Optimization Algorithm

## Objective
Minimize raw ingredient cost for a fixed batch:

minimize Z = sum(price_i * quantity_i)

## Constraints
- Batch mass: sum(quantity_i) = batch_weight.
- Nutrient minimum: sum(concentration_ij * quantity_i) >= batch_weight * minimum_j.
- Nutrient maximum: sum(concentration_ij * quantity_i) <= batch_weight * maximum_j.
- Ingredient bounds: minimum_i <= quantity_i <= maximum_i.

## Nutrient units and analytical basis
Every nutrient constraint declares a non-empty `unit` and a `basis` (`as_fed` or `dry_matter`). Each ingredient declares `nutrient_units` (a nutrient-to-unit mapping) and `nutrient_basis`. The optimizer and independent QC reject missing metadata, unsupported bases, unit mismatches, and basis mismatches. No automatic conversion is performed. This prevents accidental mixing of as-fed and dry-matter values. The `fraction` unit is constrained to [0, 1]. Other units are compared literally; the application does not infer or convert e.g. kcal/kg and MJ/kg.

See [nutrient-units.md](nutrient-units.md) for the data contract.

## Input validation
Before the LP is built, every numeric value (batch weight, prices, inclusion bounds, nutrient concentrations, nutrient min/max) must be a real, finite number; NaN, Infinity, booleans, strings and missing values are rejected. Batch weight must be > 0; prices, bounds and nutrient values must be >= 0; an ingredient's max must be >= its min; a nutrient's min must be <= its max; nutrients declared with unit `fraction` must have limits within [0, 1]. Ingredient names must be unique, and every ingredient must provide every constrained nutrient. Sum of minimums above the batch weight, or (when all maxima are set) sum of maxima below it, is rejected before solving. Infeasible problems raise `OptimizationError`.

## Independent quality control
QC re-validates all inputs itself (it shares no code with the optimizer) and requires a finite, positive tolerance. It then recomputes from the raw data: (1) every quantity is finite and non-negative; (2) each quantity lies within its ingredient bounds; (3) total mass equals the batch weight; (4) each nutrient concentration, sum(concentration * quantity) / batch_weight, lies within its min/max; (5) ingredient cost = sum(price * quantity). A successful report includes a copy of the exact validated ingredient quantities under `validated_quantities_kg`.

## Manufacturing gate
The simulation requires `passed is True`, a complete finite non-negative quantity mapping, and the `validated_quantities_kg` snapshot from the QC report. Ingredient names must match exactly, and each amount must match within an absolute tolerance of 1e-9 kg (zero relative tolerance). The report's batch weight must also match the supplied quantities within 1e-6 kg. A report containing only a passing flag is rejected. The nine stages run in order and stop at the first failure.

## Solver mapping
The implementation uses scipy.optimize.linprog with method='highs'. Equalities map to A_eq x = b_eq; inequalities map to A_ub x <= b_ub. Minimum constraints are multiplied by -1 before solving. Ingredient inclusion limits are variable bounds. Full solver precision is retained for validation; rounding is presentation-only.

## Scope
This is an educational least-cost model. Sample values are illustrative, not validated poultry nutrition recommendations. Cost includes raw ingredients only.
