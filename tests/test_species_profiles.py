"""Tests for independent broiler and layer profile catalogue selection."""
import copy
import json

import pytest

from src.species_profiles import (
    ProfileCatalogError,
    get_phase,
    get_profile,
    list_profiles,
    load_profile_catalog,
    validate_catalog,
    validate_phase_observation,
)


def test_catalog_loads_two_independent_species_profiles():
    profiles = list_profiles()
    assert {profile["species"] for profile in profiles} == {"broiler", "layer"}
    assert len(profiles) == 2
    assert list_profiles(species="broiler")[0]["profile_id"] == "broiler_ross_as_hatched_2_0_3_5kg"
    assert list_profiles(species="layer")[0]["profile_id"] == "layer_hyline_brown_conventional_2025"


def test_profile_metadata_and_sources_are_explicit():
    broiler = get_profile("broiler_ross_as_hatched_2_0_3_5kg")
    layer = get_profile("layer_hyline_brown_conventional_2025")
    assert broiler["genetic_line"] == "Ross"
    assert broiler["target_live_weight_kg"] == {"min": 2.0, "max": 3.5}
    assert layer["genetic_line"] == "Hy-Line Brown"
    assert layer["production_system"] == "conventional"
    assert broiler["reference"]["url"].startswith("https://")
    assert layer["reference"]["edition"] == "December 2025"


def test_broiler_phases_are_age_based_and_non_overlapping():
    profile = get_profile("broiler_ross_as_hatched_2_0_3_5kg")
    phases = profile["phases"]
    assert [phase["phase_id"] for phase in phases] == ["starter", "grower", "finisher_1", "finisher_2"]
    for first, second in zip(phases, phases[1:]):
        assert first["age_days"]["max"] + 1 == second["age_days"]["min"]


def test_layer_rearing_phases_are_body_weight_based():
    profile = get_profile("layer_hyline_brown_conventional_2025")
    rearing = [phase for phase in profile["phases"] if phase["phase_type"] == "layer_rearing"]
    assert [phase["phase_id"] for phase in rearing] == [
        "starter_1", "starter_2", "grower", "developer", "pre_lay"
    ]
    assert all(phase["selection_basis"] == "body_weight_g" for phase in rearing)


def test_layer_production_phases_use_hen_day_production():
    profile = get_profile("layer_hyline_brown_conventional_2025")
    production = [phase for phase in profile["phases"] if phase["phase_type"] == "layer_production"]
    assert [phase["phase_id"] for phase in production] == [
        "peaking", "layer_2", "layer_3", "layer_4", "layer_5"
    ]
    assert all(phase["selection_basis"] == "hen_day_production_pct" for phase in production)


def test_get_phase_is_scoped_to_profile():
    assert get_phase("broiler_ross_as_hatched_2_0_3_5kg", "starter")["phase_type"] == "broiler_growth"
    with pytest.raises(ProfileCatalogError, match="Unknown phase"):
        get_phase("layer_hyline_brown_conventional_2025", "starter")


def test_catalog_rejects_duplicate_profile_ids():
    catalog = load_profile_catalog()
    broken = copy.deepcopy(catalog)
    broken["profiles"].append(copy.deepcopy(broken["profiles"][0]))
    with pytest.raises(ProfileCatalogError, match="unique"):
        validate_catalog(broken)


def test_catalog_rejects_species_phase_mismatch():
    catalog = load_profile_catalog()
    broken = copy.deepcopy(catalog)
    broken["profiles"][0]["phases"][0]["phase_type"] = "layer_rearing"
    with pytest.raises(ProfileCatalogError, match="does not match species"):
        validate_catalog(broken)


def test_catalog_rejects_missing_source_provenance():
    catalog = load_profile_catalog()
    broken = copy.deepcopy(catalog)
    del broken["profiles"][1]["reference"]["publisher"]
    with pytest.raises(ProfileCatalogError, match="publisher"):
        validate_catalog(broken)


def test_broiler_phase_observation_validation():
    phase = get_phase("broiler_ross_as_hatched_2_0_3_5kg", "grower")
    validate_phase_observation(phase, {"age_days": 18})
    with pytest.raises(ProfileCatalogError, match="outside"):
        validate_phase_observation(phase, {"age_days": 25})


def test_layer_rearing_phase_observation_validation():
    phase = get_phase("layer_hyline_brown_conventional_2025", "starter_2")
    validate_phase_observation(phase, {"body_weight_g": 470})
    with pytest.raises(ProfileCatalogError, match="outside"):
        validate_phase_observation(phase, {"body_weight_g": 600})


def test_layer_production_phase_observation_validation():
    phase = get_phase("layer_hyline_brown_conventional_2025", "layer_3")
    validate_phase_observation(phase, {"hen_day_production_pct": 90})
    with pytest.raises(ProfileCatalogError, match="outside"):
        validate_phase_observation(phase, {"hen_day_production_pct": 94})


def test_layer_peaking_phase_requires_only_percentage_range_validation():
    phase = get_phase("layer_hyline_brown_conventional_2025", "peaking")
    validate_phase_observation(phase, {"hen_day_production_pct": 97, "peak_hen_day_production_pct": 98})
    with pytest.raises(ProfileCatalogError, match="2 percentage points"):
        validate_phase_observation(phase, {"hen_day_production_pct": 95, "peak_hen_day_production_pct": 98})
    with pytest.raises(ProfileCatalogError, match="must be in"):
        validate_phase_observation(phase, {"hen_day_production_pct": 101, "peak_hen_day_production_pct": 98})


def test_layer_2_phase_uses_peak_relative_upper_threshold():
    phase = get_phase("layer_hyline_brown_conventional_2025", "layer_2")
    validate_phase_observation(phase, {"hen_day_production_pct": 94, "peak_hen_day_production_pct": 98})
    with pytest.raises(ProfileCatalogError, match="outside Layer 2"):
        validate_phase_observation(phase, {"hen_day_production_pct": 97, "peak_hen_day_production_pct": 98})
    with pytest.raises(ProfileCatalogError, match="outside Layer 2"):
        validate_phase_observation(phase, {"hen_day_production_pct": 90, "peak_hen_day_production_pct": 98})


def test_profile_and_catalog_returns_are_defensive_copies():
    profile = get_profile("broiler_ross_as_hatched_2_0_3_5kg")
    profile["phases"][0]["label"] = "corrupted"
    assert get_phase("broiler_ross_as_hatched_2_0_3_5kg", "starter")["label"] == "Starter"


def test_catalog_rejects_unknown_species_filter():
    with pytest.raises(ProfileCatalogError, match="Unsupported species"):
        list_profiles(species="turkey")


def test_catalog_file_is_valid_json():
    with open("data/species_profiles.json", encoding="utf-8") as handle:
        payload = json.load(handle)
    assert payload["schema_version"] == 1
    assert len(payload["profiles"]) == 2


def test_layer_economical_performance_phase_ranges_match_december_2025_guide():
    layer = "layer_hyline_brown_conventional_2025"
    layer3 = get_phase(layer, "layer_3")
    layer4 = get_phase(layer, "layer_4")
    layer5 = get_phase(layer, "layer_5")
    validate_phase_observation(layer3, {"hen_day_production_pct": 90})
    validate_phase_observation(layer4, {"hen_day_production_pct": 85})
    validate_phase_observation(layer5, {"hen_day_production_pct": 82.5})
    with pytest.raises(ProfileCatalogError, match="outside"):
        validate_phase_observation(layer3, {"hen_day_production_pct": 87})
    with pytest.raises(ProfileCatalogError, match="outside"):
        validate_phase_observation(layer4, {"hen_day_production_pct": 82})


def test_pre_lay_phase_enforces_minimum_age_and_first_egg_restriction():
    phase = get_phase("layer_hyline_brown_conventional_2025", "pre_lay")
    validate_phase_observation(
        phase, {"body_weight_g": 1400, "age_weeks": 16, "first_egg_occurred": False}
    )
    with pytest.raises(ProfileCatalogError, match="before 15 weeks"):
        validate_phase_observation(
            phase, {"body_weight_g": 1400, "age_weeks": 14, "first_egg_occurred": False}
        )
    with pytest.raises(ProfileCatalogError, match="after the first egg"):
        validate_phase_observation(
            phase, {"body_weight_g": 1400, "age_weeks": 16, "first_egg_occurred": True}
        )
    with pytest.raises(ProfileCatalogError, match="explicitly true or false"):
        validate_phase_observation(phase, {"body_weight_g": 1400, "age_weeks": 16})
