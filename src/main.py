"""Command-line entry point for the poultry feed optimization demo."""
import json
from pathlib import Path
from src.manufacturing import ManufacturingError, simulate_manufacturing
from src.optimizer import InvalidInputError, OptimizationError, optimize_feed
from src.quality_control import QualityControlError, validate_formulation

ROOT = Path(__file__).resolve().parents[1]

def load_json(path: Path):
    """Load a UTF-8 JSON file."""
    try:
        with path.open("r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Could not load {path}: {exc}") from exc

def main() -> int:
    """Run optimization, independent QC, manufacturing simulation, and reporting."""
    try:
        ingredients = load_json(ROOT / "data" / "ingredients.json")
        formulation = load_json(ROOT / "data" / "formulation.json")
        result = optimize_feed(ingredients, formulation)
        qc = validate_formulation(ingredients, formulation, result.quantities)
        stages = simulate_manufacturing(result.quantities, qc)
    except (InvalidInputError, OptimizationError, QualityControlError, ManufacturingError, RuntimeError) as exc:
        print(f"ERROR: {exc}")
        return 1
    report = {"status": "success", "quantities_kg": result.quantities,
              "batch_weight_kg": result.batch_weight_kg, "ingredient_cost": result.total_cost,
              "nutrients": result.nutrient_values, "quality_control": qc,
              "manufacturing": stages, "solver_message": result.solver_message,
              "note": "Cost includes raw ingredients only; manufacturing is simulated."}
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
