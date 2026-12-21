"""Validated catalogue and phase selection for species-specific nutrition profiles."""
from __future__ import annotations

import json
import math
from copy import deepcopy
from pathlib import Path
from typing import Any, Mapping

class ProfileCatalogError(ValueError):
    """Raised when a species profile catalogue or selection is invalid."""

DEFAULT_CATALOG_PATH = Path(__file__).resolve().parents[1] / "data" / "species_profiles.json"
SUPPORTED_SPECIES = ("broiler", "layer")
SUPPORTED_PHASE_TYPES = ("broiler_growth", "layer_rearing", "layer_production")


def _finite_number(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ProfileCatalogError(f"{label} must be a finite number.")
    result = float(value)
    if not math.isfinite(result):
        raise ProfileCatalogError(f"{label} must be a finite number.")
    return result


def validate_catalog(catalog: Any) -> dict[str, Any]:
    """Validate profile identity, source provenance, and phase metadata."""
    if not isinstance(catalog, Mapping):
        raise ProfileCatalogError("Catalog must be an object.")
    if catalog.get("schema_version") != 1:
        raise ProfileCatalogError("Unsupported species profile schema_version.")
    profiles = catalog.get("profiles")
    if not isinstance(profiles, list) or not profiles:
        raise ProfileCatalogError("Catalog must contain a non-empty profiles list.")
    seen_profiles: set[str] = set()
    for profile in profiles:
        if not isinstance(profile, Mapping):
            raise ProfileCatalogError("Each profile must be an object.")
        profile_id = profile.get("profile_id")
        if not isinstance(profile_id, str) or not profile_id.strip() or profile_id in seen_profiles:
            raise ProfileCatalogError("Profile IDs must be unique non-empty strings.")
        seen_profiles.add(profile_id)
        species = profile.get("species")
        if species not in SUPPORTED_SPECIES:
            raise ProfileCatalogError(f"{profile_id}.species must be one of {SUPPORTED_SPECIES}.")
        expected_purpose = "meat" if species == "broiler" else "egg"
        if profile.get("production_purpose") != expected_purpose:
            raise ProfileCatalogError(f"{profile_id} has a species/production-purpose mismatch.")
        for field in ("genetic_line", "bird_type", "production_system"):
            if not isinstance(profile.get(field), str) or not profile[field].strip():
                raise ProfileCatalogError(f"{profile_id}.{field} must be a non-empty string.")
        reference = profile.get("reference")
        if not isinstance(reference, Mapping):
            raise ProfileCatalogError(f"{profile_id}.reference must be an object.")
        for field in ("publisher", "document_title", "edition", "url", "retrieved_date"):
            if not isinstance(reference.get(field), str) or not reference[field].strip():
                raise ProfileCatalogError(f"{profile_id}.reference.{field} is required.")
        if not reference["url"].startswith("https://"):
            raise ProfileCatalogError(f"{profile_id}.reference.url must use HTTPS.")
        weight = profile.get("target_live_weight_kg")
        if species == "broiler":
            if not isinstance(weight, Mapping):
                raise ProfileCatalogError(f"{profile_id} requires a target live-weight range.")
            low = _finite_number(weight.get("min"), f"{profile_id}.target_live_weight_kg.min")
            high = _finite_number(weight.get("max"), f"{profile_id}.target_live_weight_kg.max")
            if low <= 0 or high < low:
                raise ProfileCatalogError(f"{profile_id} has an invalid target live-weight range.")
        elif weight is not None:
            raise ProfileCatalogError(f"{profile_id}: layer profiles must not use a broiler target-weight range.")
        phases = profile.get("phases")
        if not isinstance(phases, list) or not phases:
            raise ProfileCatalogError(f"{profile_id} must contain at least one phase.")
        seen_phases: set[str] = set()
        for phase in phases:
            if not isinstance(phase, Mapping):
                raise ProfileCatalogError(f"{profile_id} phases must be objects.")
            phase_id = phase.get("phase_id")
            if not isinstance(phase_id, str) or not phase_id.strip() or phase_id in seen_phases:
                raise ProfileCatalogError(f"{profile_id} phase IDs must be unique non-empty strings.")
            seen_phases.add(phase_id)
            if not isinstance(phase.get("label"), str) or not phase["label"].strip():
                raise ProfileCatalogError(f"{profile_id}.{phase_id}.label is required.")
            phase_type = phase.get("phase_type")
            if phase_type not in SUPPORTED_PHASE_TYPES:
                raise ProfileCatalogError(f"{profile_id}.{phase_id} has an unsupported phase_type.")
            expected_type = {"broiler": "broiler_growth", "layer": ("layer_rearing", "layer_production")}[species]
            if phase_type not in (expected_type if isinstance(expected_type, tuple) else (expected_type,)):
                raise ProfileCatalogError(f"{profile_id}.{phase_id} phase type does not match species.")
            basis = phase.get("selection_basis")
            if basis == "age_days":
                age = phase.get("age_days")
                if not isinstance(age, Mapping):
                    raise ProfileCatalogError(f"{profile_id}.{phase_id}.age_days is required.")
                start = _finite_number(age.get("min"), f"{profile_id}.{phase_id}.age_days.min")
                end = age.get("max")
                if start < 0 or (end is not None and _finite_number(end, f"{profile_id}.{phase_id}.age_days.max") < start):
                    raise ProfileCatalogError(f"{profile_id}.{phase_id} has an invalid age range.")
            elif basis == "body_weight_g":
                target = phase.get("target_body_weight_g")
                if not isinstance(target, Mapping):
                    raise ProfileCatalogError(f"{profile_id}.{phase_id}.target_body_weight_g is required.")
                low = _finite_number(target.get("min"), f"{profile_id}.{phase_id}.target_body_weight_g.min")
                high = _finite_number(target.get("max"), f"{profile_id}.{phase_id}.target_body_weight_g.max")
                if low <= 0 or high < low:
                    raise ProfileCatalogError(f"{profile_id}.{phase_id} has an invalid body-weight range.")
                minimum_age = phase.get("minimum_age_weeks")
                if minimum_age is not None and _finite_number(minimum_age, f"{profile_id}.{phase_id}.minimum_age_weeks") <= 0:
                    raise ProfileCatalogError(f"{profile_id}.{phase_id}.minimum_age_weeks must be positive.")
                if "must_be_before_first_egg" in phase and not isinstance(phase["must_be_before_first_egg"], bool):
                    raise ProfileCatalogError(f"{profile_id}.{phase_id}.must_be_before_first_egg must be boolean.")
            elif basis == "hen_day_production_pct":
                if phase_type != "layer_production" or not isinstance(phase.get("trigger"), str):
                    raise ProfileCatalogError(f"{profile_id}.{phase_id} requires a production trigger.")
                pct = phase.get("hen_day_production_pct")
                if not isinstance(pct, Mapping):
                    raise ProfileCatalogError(f"{profile_id}.{phase_id}.hen_day_production_pct is required.")
                for bound in ("min", "max"):
                    value = pct.get(bound)
                    if value is not None and not 0 <= _finite_number(value, f"{profile_id}.{phase_id}.{bound}") <= 100:
                        raise ProfileCatalogError(f"{profile_id}.{phase_id} production percentage must be in [0, 100].")
            else:
                raise ProfileCatalogError(f"{profile_id}.{phase_id} has an unsupported selection_basis.")
    return deepcopy(dict(catalog))


def load_profile_catalog(path: str | Path | None = None) -> dict[str, Any]:
    """Load and validate the JSON species profile catalogue."""
    source = Path(path) if path is not None else DEFAULT_CATALOG_PATH
    try:
        with source.open("r", encoding="utf-8") as handle:
            catalog = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ProfileCatalogError(f"Could not load profile catalogue {source}: {exc}") from exc
    return validate_catalog(catalog)


def list_profiles(*, species: str | None = None, catalog: Mapping[str, Any] | None = None) -> list[dict[str, Any]]:
    """Return profile summaries, optionally filtered by species."""
    data = validate_catalog(catalog) if catalog is not None else load_profile_catalog()
    if species is not None and species not in SUPPORTED_SPECIES:
        raise ProfileCatalogError(f"Unsupported species '{species}'.")
    return [deepcopy(profile) for profile in data["profiles"] if species is None or profile["species"] == species]


def get_profile(profile_id: str, *, catalog: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Return one profile by its stable ID."""
    if not isinstance(profile_id, str) or not profile_id.strip():
        raise ProfileCatalogError("profile_id must be a non-empty string.")
    data = validate_catalog(catalog) if catalog is not None else load_profile_catalog()
    for profile in data["profiles"]:
        if profile["profile_id"] == profile_id:
            return deepcopy(profile)
    raise ProfileCatalogError(f"Unknown profile_id '{profile_id}'.")


def get_phase(profile_id: str, phase_id: str, *, catalog: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Return a phase only within the explicitly selected profile."""
    profile = get_profile(profile_id, catalog=catalog)
    for phase in profile["phases"]:
        if phase["phase_id"] == phase_id:
            return deepcopy(phase)
    raise ProfileCatalogError(f"Unknown phase_id '{phase_id}' for profile '{profile_id}'.")


def validate_phase_observation(phase: Mapping[str, Any], observation: Mapping[str, Any]) -> None:
    """Check a supplied observation against the selected phase's selection range.

    Observations are required for the selected phase's own selection basis.
    This checks phase selection only; it does not calculate nutrient requirements.
    """
    if not isinstance(phase, Mapping) or not isinstance(observation, Mapping):
        raise ProfileCatalogError("phase and observation must be objects.")
    basis = phase.get("selection_basis")
    if basis == "age_days":
        value = _finite_number(observation.get("age_days"), "age_days")
        limits = phase["age_days"]
        if value < limits["min"] or (limits["max"] is not None and value > limits["max"]):
            raise ProfileCatalogError(f"age_days is outside the selected phase '{phase['phase_id']}'.")
    elif basis == "body_weight_g":
        value = _finite_number(observation.get("body_weight_g"), "body_weight_g")
        limits = phase["target_body_weight_g"]
        if not limits["min"] <= value <= limits["max"]:
            raise ProfileCatalogError(f"body_weight_g is outside the target range for phase '{phase['phase_id']}'.")
        if phase.get("minimum_age_weeks") is not None:
            age_weeks = _finite_number(observation.get("age_weeks"), "age_weeks")
            if age_weeks < phase["minimum_age_weeks"]:
                raise ProfileCatalogError(
                    f"Phase '{phase['phase_id']}' must not be used before {phase['minimum_age_weeks']} weeks."
                )
        if phase.get("must_be_before_first_egg"):
            first_egg = observation.get("first_egg_occurred")
            if not isinstance(first_egg, bool):
                raise ProfileCatalogError("first_egg_occurred must be explicitly true or false for this phase.")
            if first_egg:
                raise ProfileCatalogError("Pre-Lay must not continue after the first egg.")
    elif basis == "hen_day_production_pct":
        value = _finite_number(observation.get("hen_day_production_pct"), "hen_day_production_pct")
        if not 0 <= value <= 100:
            raise ProfileCatalogError("hen_day_production_pct must be in [0, 100].")
        limits = phase["hen_day_production_pct"]
        if phase["phase_id"] in ("peaking", "layer_2"):
            peak = _finite_number(observation.get("peak_hen_day_production_pct"), "peak_hen_day_production_pct")
            if not 0 <= peak <= 100 or value > peak:
                raise ProfileCatalogError("peak_hen_day_production_pct must be in [0, 100] and not below current production.")
            if phase["phase_id"] == "peaking" and value < peak - 2:
                raise ProfileCatalogError("Current production is more than 2 percentage points below peak; peaking phase has ended.")
            if phase["phase_id"] == "layer_2" and (value < 92 or value > peak - 2):
                raise ProfileCatalogError("Production is outside Layer 2: from 2 percentage points below peak down to 92%.")
        else:
            if limits["min"] is not None and value < limits["min"]:
                raise ProfileCatalogError(f"hen_day_production_pct is outside the selected phase '{phase['phase_id']}'.")
            if limits["max"] is not None and value > limits["max"]:
                raise ProfileCatalogError(f"hen_day_production_pct is outside the selected phase '{phase['phase_id']}'.")
    else:
        raise ProfileCatalogError(f"Unsupported selection_basis '{basis}'.")
