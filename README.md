# Poultry-Feed-Optimizer

Least-cost poultry feed formulation and manufacturing workflow simulation using linear programming.

## Features
- Least-cost formulation using SciPy's HiGHS linear programming solver.
- Extensible nutrient minimum and maximum constraints.
- Ingredient inclusion bounds and fixed batch mass.
- Independent quality-control recalculation before manufacturing.
- Nine-stage software manufacturing simulation with fail-fast behavior.
- Automated tests with pytest.

## Requirements
Python 3.10+ and the dependencies in requirements.txt.

## Run
Install dependencies with: python -m pip install -r requirements.txt
Run the application with: python -m src.main
Run tests with: pytest -q

## Sample data notice
Ingredient prices, nutrient values, and formulation limits in data/ are illustrative educational values only. They are not validated poultry nutrition recommendations. Nutrient values are on an as-fed basis; protein is stored as a fraction and energy in kcal/kg. The objective cost includes raw ingredients only, not industrial processing costs.

## Manufacturing scope
Receiving, grinding, batching, mixing, conditioning, pelleting, cooling, quality control, and packaging are simulated in software. The application does not control machinery or perform physical measurements.

## Reference
You, J., Ellis, J. L., Tulpan, D., & Malpass, M. C. (2024). Review: Recent advances and future technologies in poultry feed manufacturing. World's Poultry Science Journal, 80(3), 643-655. https://doi.org/10.1080/00439339.2024.2323536

The cited review provides background context. The specific implementation and sample optimization model are independent educational work and are not attributed to the article's authors.
