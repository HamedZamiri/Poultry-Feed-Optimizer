# Pseudocode

1. Load ingredient and formulation JSON.
2. Optimizer validation: reject non-numeric, NaN, Infinity, boolean and missing values; require batch weight > 0, prices/bounds/nutrient values >= 0, max >= min, nutrient min <= max, unique ingredient names, complete nutrient profiles; reject inconsistent total minimums/maximums against the batch weight.
3. Build the objective vector from ingredient prices (raw-ingredient cost only).
4. Build the batch equality constraint.
5. Build minimum and maximum nutrient inequality rows (protein as fraction, energy in kcal/kg).
6. Solve the LP with the HiGHS method.
7. Stop with an optimization error if no optimal, finite solution is found.
8. Independent QC (own validation, no optimizer code): validate tolerance, batch weight, quantities (complete, finite, numeric) and all ingredient/nutrient data; then recompute quantities within bounds, total weight, nutrient values and cost, failing on the first violation.
9. Stop if QC fails; a failed QC never produces `passed = true`.
10. Manufacturing gate: require `passed is True`, finite non-negative quantities and consistent batch weight.
11. Simulate the nine stages in order; stop at the first failing stage.
12. Print a JSON report (software simulation; no equipment is controlled).
