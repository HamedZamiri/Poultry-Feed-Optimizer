"""Typed poultry nutrient requirements and explicit layer daily-intake conversion.

This module validates nutrient identity, analytical meaning, units, measurement
basis, and source provenance. It does not contain reference nutrient values.
"""
from __future__ import annotations

from copy import deepcopy
from datetime import date
import math
from typing import Any, Mapping


class NutrientRequirementError(ValueError):
    """Raised when a nutrient requirement or conversion input is invalid."""


# Nutrient IDs encode the analytical meaning; total and digestible values are
# intentionally separate IDs. SID means standardized ileal digestibility.
NUTRIENT_DEFINITIONS: dict[str, dict[str, str]] = {
    "crude_protein": {"family": "protein", "analytical_form": "crude"},
    "lysine_total": {"family": "amino_acid", "analytical_form": "total"},
    "methionine_total": {"family": "amino_acid", "analytical_form": "total"},
    "methionine_cystine_total": {"family": "amino_acid", "analytical_form": "total"},
    "threonine_total": {"family": "amino_acid", "analytical_form": "total"},
    "valine_total": {"family": "amino_acid", "analytical_form": "total"},
    "isoleucine_total": {"family": "amino_acid", "analytical_form": "total"},
    "arginine_total": {"family": "amino_acid", "analytical_form": "total"},
    "tryptophan_total": {"family": "amino_acid", "analytical_form": "total"},
    "lysine_sid": {"family": "amino_acid", "analytical_form": "digestible", "digestibility_method": "SID"},
    "methionine_sid": {"family": "amino_acid", "analytical_form": "digestible", "digestibility_method": "SID"},
    "methionine_cystine_sid": {"family": "amino_acid", "analytical_form": "digestible", "digestibility_method": "SID"},
    "threonine_sid": {"family": "amino_acid", "analytical_form": "digestible", "digestibility_method": "SID"},
    "valine_sid": {"family": "amino_acid", "analytical_form": "digestible", "digestibility_method": "SID"},
    "isoleucine_sid": {"family": "amino_acid", "analytical_form": "digestible", "digestibility_method": "SID"},
    "arginine_sid": {"family": "amino_acid", "analytical_form": "digestible", "digestibility_method": "SID"},
    "tryptophan_sid": {"family": "amino_acid", "analytical_form": "digestible", "digestibility_method": "SID"},
    "leucine_sid": {"family": "amino_acid", "analytical_form": "digestible", "digestibility_method": "SID"},
    "calcium_total": {"family": "mineral", "analytical_form": "total"},
    "phosphorus_total": {"family": "mineral", "analytical_form": "total"},
    "phosphorus_available": {"family": "mineral", "analytical_form": "available"},
    "phosphorus_digestible": {"family": "mineral", "analytical_form": "digestible"},
    "sodium_total": {"family": "mineral", "analytical_form": "total"},
    "chloride_total": {"family": "mineral", "analytical_form": "total"},
    "potassium_total": {"family": "mineral", "analytical_form": "total"},
    "magnesium_total": {"family": "mineral", "analytical_form": "total"},
    "linoleic_acid_total": {"family": "fatty_acid", "analytical_form": "total"},
    "choline_total": {"family": "other", "analytical_form": "total"},
    "metabolizable_energy_me": {"family": "energy", "analytical_form": "metabolizable", "energy_system": "ME"},
    "metabolizable_energy_amen": {"family": "energy", "analytical_form": "metabolizable", "energy_system": "AMEn"},
}

MASS_CONCENTRATION_UNITS = ("fraction", "g/kg", "mg/kg")
ENERGY_CONCENTRATION_UNITS = ("kcal/kg", "MJ/kg")
MASS_DAILY_UNITS = ("g/bird/day", "mg/bird/day")
ENERGY_DAILY_UNITS = ("kcal/bird/day", "MJ/bird/day")
FEED_INTAKE_UNITS = ("g/bird/day", "kg/bird/day")
ANALYTICAL_BASES = ("as_fed", "dry_matter")
MEASUREMENT_BASES = ("diet_concentration", "daily_intake_per_bird")


def _finite(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise NutrientRequirementError(f"{label} must be a finite number.")
    result = float(value)
    if not math.isfinite(result):
        raise NutrientRequirementError(f"{label} must be a finite number.")
    return result


def _validate_source(source: Any) -> dict[str, Any]:
    if not isinstance(source, Mapping):
        raise NutrientRequirementError("source must be an object with provenance metadata.")
    required = ("publisher", "document_title", "edition", "page_or_table", "url", "retrieved_date")
    for field in required:
        value = source.get(field)
        if not isinstance(value, str) or not value.strip():
            raise NutrientRequirementError(f"source.{field} is required.")
    if not source["url"].startswith("https://"):
        raise NutrientRequirementError("source.url must use HTTPS.")
    try:
        date.fromisoformat(source["retrieved_date"])
    except ValueError as exc:
        raise NutrientRequirementError("source.retrieved_date must use ISO YYYY-MM-DD format.") from exc
    return deepcopy(dict(source))


def validate_requirement(requirement: Any) -> dict[str, Any]:
    """Validate one semantically identified nutrient requirement."""
    if not isinstance(requirement, Mapping):
        raise NutrientRequirementError("Requirement must be an object.")
    nutrient_id = requirement.get("nutrient_id")
    if not isinstance(nutrient_id, str) or nutrient_id not in NUTRIENT_DEFINITIONS:
        raise NutrientRequirementError(f"Unknown nutrient_id '{nutrient_id}'.")
    definition = NUTRIENT_DEFINITIONS[nutrient_id]
    measurement = requirement.get("measurement_basis")
    if measurement not in MEASUREMENT_BASES:
        raise NutrientRequirementError("measurement_basis must be diet_concentration or daily_intake_per_bird.")
    unit = requirement.get("unit")
    if not isinstance(unit, str) or not unit.strip():
        raise NutrientRequirementError("unit must be a non-empty string.")
    if definition["family"] == "energy":
        allowed = ENERGY_CONCENTRATION_UNITS if measurement == "diet_concentration" else ENERGY_DAILY_UNITS
    else:
        allowed = MASS_CONCENTRATION_UNITS if measurement == "diet_concentration" else MASS_DAILY_UNITS
    if unit not in allowed:
        raise NutrientRequirementError(f"{nutrient_id} does not support unit '{unit}' for {measurement}.")
    analytical_form = requirement.get("analytical_form")
    if analytical_form != definition["analytical_form"]:
        raise NutrientRequirementError(f"{nutrient_id}.analytical_form must be '{definition['analytical_form']}'.")
    expected_method = definition.get("digestibility_method")
    method = requirement.get("digestibility_method")
    if expected_method is not None and method != expected_method:
        raise NutrientRequirementError(f"{nutrient_id}.digestibility_method must be '{expected_method}'.")
    if expected_method is None and method is not None:
        raise NutrientRequirementError(f"{nutrient_id} must not declare a digestibility_method.")
    expected_energy = definition.get("energy_system")
    energy_system = requirement.get("energy_system")
    if expected_energy is not None and energy_system != expected_energy:
        raise NutrientRequirementError(f"{nutrient_id}.energy_system must be '{expected_energy}'.")
    if expected_energy is None and energy_system is not None:
        raise NutrientRequirementError(f"{nutrient_id} must not declare an energy_system.")
    basis = requirement.get("basis")
    if measurement == "diet_concentration":
        if basis not in ANALYTICAL_BASES:
            raise NutrientRequirementError("Diet concentration requirements need basis as_fed or dry_matter.")
    elif basis != "per_bird_per_day":
        raise NutrientRequirementError("Daily-intake requirements need basis per_bird_per_day.")
    low_raw, high_raw = requirement.get("min"), requirement.get("max")
    if low_raw is None and high_raw is None:
        raise NutrientRequirementError("Requirement must define min and/or max.")
    low = None if low_raw is None else _finite(low_raw, f"{nutrient_id}.min")
    high = None if high_raw is None else _finite(high_raw, f"{nutrient_id}.max")
    if (low is not None and low < 0) or (high is not None and high < 0):
        raise NutrientRequirementError("Nutrient limits cannot be negative.")
    if low is not None and high is not None and low > high:
        raise NutrientRequirementError("min cannot exceed max.")
    if unit == "fraction" and any(value is not None and value > 1 for value in (low, high)):
        raise NutrientRequirementError("fraction limits must be within [0, 1].")
    result = deepcopy(dict(requirement))
    result["source"] = _validate_source(requirement.get("source"))
    return result


def convert_daily_intake_to_concentration(
    requirement: Mapping[str, Any],
    *,
    feed_intake_value: float,
    feed_intake_unit: str,
    feed_intake_basis: str,
) -> dict[str, Any]:
    """Convert per-bird daily nutrient intake to feed concentration.

    This operation only divides a daily nutrient amount by an explicitly
    supplied daily feed intake. It performs no nutrient chemistry conversion.
    The feed-intake analytical basis is carried through unchanged.
    """
    clean = validate_requirement(requirement)
    if clean["measurement_basis"] != "daily_intake_per_bird":
        raise NutrientRequirementError("Only daily_intake_per_bird requirements can be converted.")
    if feed_intake_unit not in FEED_INTAKE_UNITS:
        raise NutrientRequirementError(f"feed_intake_unit must be one of {FEED_INTAKE_UNITS}.")
    if feed_intake_basis not in ANALYTICAL_BASES:
        raise NutrientRequirementError("feed_intake_basis must be as_fed or dry_matter.")
    intake = _finite(feed_intake_value, "feed_intake_value")
    if intake <= 0:
        raise NutrientRequirementError("feed_intake_value must be greater than zero.")
    feed_kg_per_bird_day = intake / 1000.0 if feed_intake_unit == "g/bird/day" else intake
    output_unit = clean["unit"].replace("/bird/day", "/kg")
    converted = deepcopy(clean)
    for bound in ("min", "max"):
        if clean[bound] is not None:
            converted[bound] = clean[bound] / feed_kg_per_bird_day
    converted["unit"] = output_unit
    converted["measurement_basis"] = "diet_concentration"
    converted["basis"] = feed_intake_basis
    converted["conversion"] = {
        "method": "daily_nutrient_intake_divided_by_daily_feed_intake",
        "feed_intake_value": intake,
        "feed_intake_unit": feed_intake_unit,
        "feed_intake_basis": feed_intake_basis,
        "feed_intake_kg_per_bird_day": feed_kg_per_bird_day,
    }
    return validate_requirement(converted)


def build_optimizer_constraints(
    requirements: list[Mapping[str, Any]],
    *,
    profile_id: str,
    phase_id: str,
) -> dict[str, dict[str, Any]]:
    """Build optimizer-ready constraints for one explicitly selected profile phase.

    Each requirement must carry the same profile_id and phase_id. Daily-intake
    requirements are rejected until converted with an explicit feed-intake
    assumption. Semantic nutrient IDs become optimizer nutrient keys, while
    provenance and analytical metadata remain attached to each constraint.
    """
    if not isinstance(requirements, list) or not requirements:
        raise NutrientRequirementError("requirements must be a non-empty list.")
    if not isinstance(profile_id, str) or not profile_id.strip():
        raise NutrientRequirementError("profile_id must be a non-empty string.")
    if not isinstance(phase_id, str) or not phase_id.strip():
        raise NutrientRequirementError("phase_id must be a non-empty string.")

    # Resolve the pair together so a phase from another species/profile cannot
    # be accidentally attached to this requirement set.
    from src.species_profiles import ProfileCatalogError, get_phase
    try:
        get_phase(profile_id, phase_id)
    except ProfileCatalogError as exc:
        raise NutrientRequirementError(
            f"Unknown profile/phase selection '{profile_id}' / '{phase_id}'."
        ) from exc

    constraints: dict[str, dict[str, Any]] = {}
    for index, raw in enumerate(requirements):
        clean = validate_requirement(raw)
        if clean.get("profile_id") != profile_id:
            raise NutrientRequirementError(
                f"Requirement {index} profile_id does not match selected profile '{profile_id}'."
            )
        if clean.get("phase_id") != phase_id:
            raise NutrientRequirementError(
                f"Requirement {index} phase_id does not match selected phase '{phase_id}'."
            )
        if clean["measurement_basis"] != "diet_concentration":
            raise NutrientRequirementError(
                f"Requirement '{clean['nutrient_id']}' is a daily intake; convert it using explicit feed intake first."
            )
        nutrient_id = clean["nutrient_id"]
        if nutrient_id in constraints:
            raise NutrientRequirementError(f"Duplicate nutrient requirement '{nutrient_id}'.")
        constraints[nutrient_id] = {
            "min": clean["min"],
            "max": clean["max"],
            "unit": clean["unit"],
            "basis": clean["basis"],
            "analytical_form": clean["analytical_form"],
            "digestibility_method": clean.get("digestibility_method"),
            "energy_system": clean.get("energy_system"),
            "profile_id": profile_id,
            "phase_id": phase_id,
            "source": deepcopy(clean["source"]),
        }
    return constraints
