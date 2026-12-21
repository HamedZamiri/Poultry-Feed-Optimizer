# Pseudocode

1. Load ingredient and formulation JSON.
2. Validate batch weight, ingredient identifiers, prices, nutrient profiles, and inclusion bounds.
3. Build the objective vector from ingredient prices.
4. Build the batch equality constraint.
5. Build minimum and maximum nutrient inequality rows.
6. Solve the LP with the HiGHS method.
7. Stop with an optimization error if no optimal solution is found.
8. Recalculate mass, inclusion bounds, nutrient values, and cost independently.
9. Stop if pre-manufacturing QC fails.
10. Simulate all nine manufacturing stages, stopping at the first failure.
11. Print a JSON report.
