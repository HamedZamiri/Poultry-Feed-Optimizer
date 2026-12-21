"""Source-attributed reference nutrient requirements for supported profiles."""
from __future__ import annotations

import json
from copy import deepcopy
from datetime import date
from pathlib import Path
from typing import Any, Mapping

from src.nutrient_requirements import NutrientRequirementError, validate_requirement


class ReferenceRequirementCatalogError(ValueError):
    """Raised when source-backed reference requirements are invalid."""


DEFAULT_REQUIREMENT_PATH = Path(__file__).resolve().parents[1] / "data" / "nutrient_requirements.json"


def validate_reference_catalog(catalog: Any) -> dict[str, Any]:
    if not isinstance(catalog, Mapping) or catalog.get("schema_version") != 1:
        raise ReferenceRequirementCatalogError("Unsupported or invalid nutrient reference catalogue.")
    profiles = catalog.get("profiles")
    if not isinstance(profiles, list) or not profiles:
        raise ReferenceRequirementCatalogError("Reference catalogue must contain profiles.")
    seen = set()
    for profile in profiles:
        if not isinstance(profile, Mapping):
            raise ReferenceRequirementCatalogError("Each reference profile must be an object.")
        profile_id = profile.get("profile_id")
        if not isinstance(profile_id, str) or not profile_id.strip() or profile_id in seen:
            raise ReferenceRequirementCatalogError("Reference profile IDs must be unique non-empty strings.")
        seen.add(profile_id)
        source = profile.get("source")
        if not isinstance(source, Mapping):
            raise ReferenceRequirementCatalogError(f"{profile_id}.source is required.")
        phases = profile.get("phase_requirements")
        if not isinstance(phases, Mapping) or not phases:
            raise ReferenceRequirementCatalogError(f"{profile_id}.phase_requirements is required.")
        for phase_id, requirements in phases.items():
            if not isinstance(phase_id, str) or not phase_id.strip() or not isinstance(requirements, list) or not requirements:
                raise ReferenceRequirementCatalogError(f"{profile_id} has an invalid requirement group.")
            ids = set()
            for raw in requirements:
                try:
                    clean = validate_requirement(raw)
                except NutrientRequirementError as exc:
                    raise ReferenceRequirementCatalogError(f"{profile_id}/{phase_id}: {exc}") from exc
                if clean.get("profile_id") != profile_id or clean.get("phase_id") != phase_id:
                    raise ReferenceRequirementCatalogError("Requirement profile/phase metadata does not match its group.")
                if clean["nutrient_id"] in ids:
                    raise ReferenceRequirementCatalogError(f"Duplicate nutrient '{clean['nutrient_id']}' in {phase_id}.")
                ids.add(clean["nutrient_id"])
        age_groups = profile.get("age_based_requirements", [])
        if not isinstance(age_groups, list):
            raise ReferenceRequirementCatalogError(f"{profile_id}.age_based_requirements must be a list.")
        previous_max = None
        for group in age_groups:
            if not isinstance(group, Mapping) or not isinstance(group.get("age_weeks"), Mapping):
                raise ReferenceRequirementCatalogError(f"{profile_id} has an invalid age-based group.")
            low, high = group["age_weeks"].get("min"), group["age_weeks"].get("max")
            if isinstance(low, bool) or not isinstance(low, (int, float)) or low <= 0:
                raise ReferenceRequirementCatalogError("Age-band minimum must be positive.")
            if high is not None and (isinstance(high, bool) or not isinstance(high, (int, float)) or high < low):
                raise ReferenceRequirementCatalogError("Age-band maximum is invalid.")
            if previous_max is not None and low <= previous_max:
                raise ReferenceRequirementCatalogError("Age-based requirement bands must not overlap.")
            previous_max = high
            requirements = group.get("requirements")
            if not isinstance(requirements, list) or not requirements:
                raise ReferenceRequirementCatalogError("Each age-based group needs requirements.")
            for raw in requirements:
                try:
                    validate_requirement(raw)
                except NutrientRequirementError as exc:
                    raise ReferenceRequirementCatalogError(f"{profile_id} age band: {exc}") from exc
    return deepcopy(dict(catalog))


def load_reference_catalog(path: str | Path | None = None) -> dict[str, Any]:
    source = Path(path) if path is not None else DEFAULT_REQUIREMENT_PATH
    try:
        with source.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ReferenceRequirementCatalogError(f"Could not load nutrient reference catalogue: {exc}") from exc
    return validate_reference_catalog(data)


def get_reference_requirements(
    profile_id: str,
    phase_id: str,
    *,
    catalog: Mapping[str, Any] | None = None,
    allow_provisional_basis: bool = False,
) -> list[dict[str, Any]]:
    """Return only the source-backed requirements for the exact profile/phase."""
    data = validate_reference_catalog(catalog) if catalog is not None else load_reference_catalog()
    for profile in data["profiles"]:
        if profile["profile_id"] == profile_id:
            if phase_id not in profile["phase_requirements"]:
                raise ReferenceRequirementCatalogError(f"No reference requirements for {profile_id}/{phase_id}.")
            requirements = deepcopy(profile["phase_requirements"][phase_id])
            provisional = [item["nutrient_id"] for item in requirements if item.get("basis_status") == "provisional"]
            if provisional and not allow_provisional_basis:
                raise ReferenceRequirementCatalogError(
                    "Source analytical basis is provisional for " + ", ".join(provisional) +
                    "; explicitly confirm the source-basis interpretation before using these values."
                )
            return requirements
    raise ReferenceRequirementCatalogError(f"No reference requirement profile '{profile_id}'.")


def get_age_based_reference_requirements(
    profile_id: str,
    phase_id: str,
    age_weeks: float,
    *,
    catalog: Mapping[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Resolve age-banded layer mineral intakes and bind them to a selected phase."""
    if isinstance(age_weeks, bool) or not isinstance(age_weeks, (int, float)) or age_weeks <= 0:
        raise ReferenceRequirementCatalogError("age_weeks must be a positive number.")
    data = validate_reference_catalog(catalog) if catalog is not None else load_reference_catalog()
    for profile in data["profiles"]:
        if profile["profile_id"] != profile_id:
            continue
        for group in profile.get("age_based_requirements", []):
            limits = group["age_weeks"]
            if age_weeks >= limits["min"] and (limits["max"] is None or age_weeks <= limits["max"]):
                result = []
                for raw in group["requirements"]:
                    item = deepcopy(raw)
                    item["profile_id"] = profile_id
                    item["phase_id"] = phase_id
                    result.append(validate_requirement(item))
                return result
        raise ReferenceRequirementCatalogError(f"No age-based reference requirements for {profile_id} at {age_weeks} weeks.")
    raise ReferenceRequirementCatalogError(f"No reference requirement profile '{profile_id}'.")
