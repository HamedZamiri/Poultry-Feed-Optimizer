# Pseudocode

1. Load ingredient and formulation JSON.
2. Validate nutrient metadata: every constraint declares a unit and basis; every ingredient declares matching nutrient_units and nutrient_basis. Reject missing metadata, unsupported bases, unit mismatches, and mixed as-fed/dry-matter values (no implicit conversion). Reject non-numeric, NaN, Infinity, boolean and missing values; require batch weight > 0, prices/bounds/nutrient values >= 0, max >= min, nutrient min <= max, unique ingredient names, complete nutrient profiles; reject inconsistent total minimums/maximums against the batch weight.
3. Build the objective vector from ingredient prices (raw-ingredient cost only).
4. Build the batch equality constraint.
5. Build minimum and maximum nutrient inequality rows (protein as fraction, energy in kcal/kg).
6. Solve the LP with the HiGHS method.
7. Stop with an optimization error if no optimal, finite solution is found.
8. Independent QC (own validation, no optimizer code): validate metadata, tolerance, batch weight, quantities (complete, finite, numeric) and all ingredient/nutrient data; then recompute quantities within bounds, total weight, nutrient values and cost.
9. On successful QC, include a copy of the exact validated ingredient quantities in validated_quantities_kg.
10. Manufacturing gate: require passed is True, exact ingredient-name match, quantities within the documented absolute tolerance (1e-9 kg), and matching batch weight.
11. Stop if the QC report is incomplete or supplied quantities differ from the QC-approved snapshot.
12. Simulate the nine stages in order; stop at the first failing stage.
13. Print a JSON report (software simulation; no equipment is controlled).
