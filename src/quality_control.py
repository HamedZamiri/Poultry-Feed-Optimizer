"""Independent validation of optimized feed formulations."""
from typing import Any

class QualityControlError(Exception):
    """Raised when a formulation fails independent quality checks."""

def validate_formulation(ingredients: list[dict[str, Any]], formulation: dict[str, Any],
                         quantities: dict[str, float], *, tolerance: float = 1e-6) -> dict[str, Any]:
    """Recalculate batch weight, ingredient bounds, nutrients, and ingredient cost."""
    if tolerance <= 0:
        raise ValueError("tolerance must be positive.")
    batch = float(formulation["batch_weight_kg"])
    by_name = {item["name"]: item for item in ingredients}
    if set(quantities) != set(by_name):
        raise QualityControlError("Quantity keys do not match ingredient list.")
    for name, item in by_name.items():
        amount = float(quantities[name])
        if amount < -tolerance:
            raise QualityControlError(f"{name} quantity is negative.")
        lower, upper = float(item.get("min_kg", 0)), item.get("max_kg")
        if amount < lower - tolerance or (upper is not None and amount > float(upper) + tolerance):
            raise QualityControlError(f"{name} is outside inclusion bounds.")
    total_weight = sum(float(v) for v in quantities.values())
    if abs(total_weight - batch) > tolerance:
        raise QualityControlError(f"Batch weight mismatch: expected {batch}, got {total_weight}.")
    nutrient_values = {}
    for nutrient, spec in formulation["nutrients"].items():
        value = sum(float(quantities[name]) * float(item["nutrients"][nutrient])
                    for name, item in by_name.items()) / batch
        nutrient_values[nutrient] = value
        if spec.get("min") is not None and value < float(spec["min"]) - tolerance:
            raise QualityControlError(f"{nutrient} is below its minimum.")
        if spec.get("max") is not None and value > float(spec["max"]) + tolerance:
            raise QualityControlError(f"{nutrient} exceeds its maximum.")
    cost = sum(float(quantities[name]) * float(item["price_per_kg"]) for name, item in by_name.items())
    return {"passed": True, "batch_weight_kg": total_weight, "nutrient_values": nutrient_values,
            "ingredient_cost": cost, "checks": ["batch_weight", "ingredient_bounds", "nutrient_constraints", "ingredient_cost"]}
