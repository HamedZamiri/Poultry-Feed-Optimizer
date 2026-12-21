# Optimization Algorithm

## Objective
Minimize raw ingredient cost for a fixed batch:

minimize Z = sum(price_i * quantity_i)

## Constraints
- Batch mass: sum(quantity_i) = batch_weight.
- Nutrient minimum: sum(concentration_ij * quantity_i) >= batch_weight * minimum_j.
- Nutrient maximum: sum(concentration_ij * quantity_i) <= batch_weight * maximum_j.
- Ingredient bounds: minimum_i <= quantity_i <= maximum_i.

All ingredient quantities are continuous and non-negative. Mass-based nutrient concentrations use fractions (0.18 means 18%); energy is expressed in kcal/kg. Ingredient nutrient values and target constraints must use matching units and the same as-fed basis.

## Solver mapping
The implementation uses scipy.optimize.linprog with method='highs'. Equalities map to A_eq x = b_eq; inequalities map to A_ub x <= b_ub. Minimum constraints are multiplied by -1 before solving. Ingredient inclusion limits are variable bounds. Full solver precision is retained for validation; rounding is presentation-only.

## Scope
This is an educational least-cost model. Sample values are illustrative, not validated poultry nutrition recommendations. Cost includes raw ingredients only.
