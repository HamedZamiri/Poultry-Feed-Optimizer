# Poultry-Feed-Optimizer

Least-cost poultry feed formulation and manufacturing workflow simulation using linear programming.

## Features
- Least-cost formulation using SciPy's HiGHS linear programming solver.
- Extensible nutrient minimum and maximum constraints.
- Independent, source-attributed broiler and layer profile catalogue with species-specific phase selection and validation.
- Ingredient inclusion bounds and fixed batch mass.
- Strict input validation: NaN, Infinity, booleans, strings and missing values are rejected with explicit errors.
- Independent quality-control recalculation (batch weight, ingredient bounds, nutrients, cost) that does not reuse optimizer code or trust its output.
- Nine-stage software manufacturing simulation: starts only after a successful QC, requires the exact QC-approved ingredient quantities, rejects invalid quantities, and stops at the first failing stage.
- Automated tests with pytest and a GitHub Actions workflow (`.github/workflows/tests.yml`) that runs them on every push and pull request.

## Requirements
Python 3.10+ and the dependencies in requirements.txt.

## Run
Install dependencies with: python -m pip install -r requirements.txt
Run the application with: python -m src.main
Run tests with: pytest -q

## Error handling
- `InvalidInputError` (optimizer) and `InvalidQCInputError` (QC; also a `ValueError`) signal malformed input.
- `OptimizationError` signals an infeasible or failed LP; `QualityControlError` signals a failed QC check; `ManufacturingError` signals a QC gate or stage failure (its `.log` shows where the simulation stopped).
- `python -m src.main` prints `ERROR: ...` and exits with code 1 on any of these.

## Sample data notice
Ingredient prices, nutrient values, and formulation limits in data/ are illustrative educational values only. They are not validated poultry nutrition recommendations. Nutrient values now carry explicit units and analytical basis. The sample uses as-fed values; protein is stored as a fraction and energy in kcal/kg. The objective cost includes raw ingredients only, not industrial processing costs.

## Independent species profiles
Separate broiler and commercial layer reference profiles are available in `data/species_profiles.json`, with validation and phase-selection helpers in `src/species_profiles.py`. Broiler phases are age-based; layer rearing phases use body-weight checkpoints; layer production phases use hen-day production and peak-relative transitions. This catalogue selects reference phases only and does not yet inject nutrient constraints into the optimizer. See [docs/species-profiles.md](docs/species-profiles.md) for sources, scope, and the required daily-feed-intake conversion for layer production diets. The typed nutrient requirement contract and explicit layer daily-intake conversion are documented in [docs/nutrient-requirements.md](docs/nutrient-requirements.md); it preserves analytical identity, units, basis, and requirement-level source provenance without inserting unverified nutrient values. The versioned ingredient catalogue supports multiple dated laboratory samples and explicit sample/lot selection; its validated analysis matrix can be mapped to the generic LP without silently substituting data. The existing generic sample formulation remains an educational legacy example and is not represented as a species-specific diet.

## Nutrient units and analytical basis
Every formulation nutrient must declare a non-empty `unit` and a `basis` (`as_fed` or `dry_matter`). Each ingredient must declare matching `nutrient_units` and `nutrient_basis`. Unit and basis mismatches are rejected. No automatic conversion is performed; mixing dry-matter and as-fed values requires moisture data and an explicit conversion outside this version. See [docs/nutrient-units.md](docs/nutrient-units.md).

## Manufacturing scope
Receiving, grinding, batching, mixing, conditioning, pelleting, cooling, quality control, and packaging are simulated in software. The manufacturing gate requires the quantity snapshot returned by a successful QC check and compares each ingredient amount using an absolute tolerance of 1e-9 kg. The application does not control machinery or perform physical measurements.

## Reference
You, J., Ellis, J. L., Tulpan, D., & Malpass, M. C. (2024). Review: Recent advances and future technologies in poultry feed manufacturing. World's Poultry Science Journal, 80(3), 643-655. https://doi.org/10.1080/00439339.2024.2323536

The cited review provides background context. The specific implementation and sample optimization model are independent educational work and are not attributed to the article's authors.
