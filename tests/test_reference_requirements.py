"""Tests for source-attributed reference nutrient data."""
import copy
import pytest

from src.reference_requirements import (
    ReferenceRequirementCatalogError,
    get_age_based_reference_requirements,
    get_reference_requirements,
    load_reference_catalog,
    validate_reference_catalog,
)

LAYER = "layer_hyline_brown_conventional_2025"


def test_layer_production_requirements_load_for_each_source_phase():
    catalog = load_reference_catalog()
    for phase in ("peaking", "layer_2", "layer_3", "layer_4", "layer_5"):
        requirements = get_reference_requirements(LAYER, phase, catalog=catalog)
        assert len(requirements) == 13
        assert all(item["measurement_basis"] == "daily_intake_per_bird" for item in requirements)
        assert all(item["phase_id"] == phase for item in requirements)
        assert all(item["source"]["publisher"] == "Hy-Line International" for item in requirements)


def test_layer_sid_amino_acid_identity_and_energy_system_are_preserved():
    requirements = get_reference_requirements(LAYER, "peaking")
    by_id = {item["nutrient_id"]: item for item in requirements}
    assert by_id["lysine_sid"]["min"] == 830
    assert by_id["lysine_sid"]["digestibility_method"] == "SID"
    assert by_id["metabolizable_energy_me"]["min"] == 315
    assert by_id["metabolizable_energy_me"]["max"] == 330
    assert by_id["metabolizable_energy_me"]["energy_system"] == "ME"


def test_crude_protein_typical_value_is_not_an_optimizer_requirement():
    catalog = load_reference_catalog()
    profile = catalog["profiles"][0]
    assert profile["reference_only_by_phase"]["peaking"]["crude_protein_g_bird_day"] == 17.8
    assert "estimated typical value only" in profile["reference_only_by_phase"]["peaking"]["note"].lower()
    ids = {item["nutrient_id"] for item in get_reference_requirements(LAYER, "peaking")}
    assert "crude_protein" not in ids


@pytest.mark.parametrize("age,expected", [(18, 4.0), (33, 4.0), (34, 4.2), (50, 4.4), (70, 4.6), (80, 4.7)])
def test_age_based_layer_calcium_requirement_selection(age, expected):
    requirements = get_age_based_reference_requirements(LAYER, "layer_3", age)
    calcium = next(item for item in requirements if item["nutrient_id"] == "calcium_total")
    assert calcium["min"] == expected
    assert calcium["profile_id"] == LAYER
    assert calcium["phase_id"] == "layer_3"


def test_age_based_layer_phosphorus_forms_remain_separate():
    requirements = get_age_based_reference_requirements(LAYER, "layer_3", 40)
    values = {item["nutrient_id"]: item["min"] for item in requirements}
    assert values["phosphorus_available"] == 405
    assert values["phosphorus_digestible"] == 366


def test_age_based_requirements_reject_uncovered_or_invalid_ages():
    with pytest.raises(ReferenceRequirementCatalogError, match="No age-based"):
        get_age_based_reference_requirements(LAYER, "layer_3", 17)
    with pytest.raises(ReferenceRequirementCatalogError, match="positive"):
        get_age_based_reference_requirements(LAYER, "layer_3", 0)


def test_catalog_rejects_duplicate_nutrient_ids_in_phase_group():
    catalog = load_reference_catalog()
    broken = copy.deepcopy(catalog)
    broken["profiles"][0]["phase_requirements"]["peaking"].append(
        copy.deepcopy(broken["profiles"][0]["phase_requirements"]["peaking"][0])
    )
    with pytest.raises(ReferenceRequirementCatalogError, match="Duplicate nutrient"):
        validate_reference_catalog(broken)


def test_catalog_rejects_mismatched_phase_metadata():
    catalog = load_reference_catalog()
    broken = copy.deepcopy(catalog)
    broken["profiles"][0]["phase_requirements"]["peaking"][0]["phase_id"] = "layer_2"
    with pytest.raises(ReferenceRequirementCatalogError, match="does not match"):
        validate_reference_catalog(broken)


def test_reference_requirement_results_are_defensive_copies():
    requirements = get_reference_requirements(LAYER, "peaking")
    requirements[0]["min"] = -1
    assert get_reference_requirements(LAYER, "peaking")[0]["min"] >= 0


def test_ross_requirements_are_source_transcribed_but_basis_gated():
    broiler = "broiler_ross_as_hatched_2_0_3_5kg"
    with pytest.raises(ReferenceRequirementCatalogError, match="basis is provisional"):
        get_reference_requirements(broiler, "starter")
    requirements = get_reference_requirements(broiler, "starter", allow_provisional_basis=True)
    by_id = {item["nutrient_id"]: item for item in requirements}
    assert by_id["lysine_sid"]["min"] == pytest.approx(0.0132)
    assert by_id["lysine_sid"]["digestibility_method"] == "SID"
    assert by_id["metabolizable_energy_me"]["min"] == 2975
    assert by_id["metabolizable_energy_me"]["energy_system"] == "ME"
    assert by_id["calcium_total"]["min"] == pytest.approx(0.0095)
    assert by_id["phosphorus_available"]["min"] == pytest.approx(0.005)
    assert by_id["magnesium_total"]["max"] == pytest.approx(0.003)


def test_ross_crude_protein_is_reference_only_not_a_constraint():
    catalog = load_reference_catalog()
    broiler = next(p for p in catalog["profiles"] if p["profile_id"] == "broiler_ross_as_hatched_2_0_3_5kg")
    assert broiler["reference_only_by_phase"]["starter"]["crude_protein_fraction"] == pytest.approx(0.23)
    ids = {item["nutrient_id"] for item in get_reference_requirements(
        "broiler_ross_as_hatched_2_0_3_5kg", "starter", allow_provisional_basis=True
    )}
    assert "crude_protein" not in ids


@pytest.mark.parametrize("phase,lysine", [
    ("starter_1", 0.0107),
    ("starter_2", 0.0092),
    ("grower", 0.0082),
    ("developer", 0.0060),
    ("pre_lay", 0.0072),
])
def test_layer_rearing_phase_requirements_are_source_backed_and_basis_gated(phase, lysine):
    with pytest.raises(ReferenceRequirementCatalogError, match="basis is provisional"):
        get_reference_requirements(LAYER, phase)
    requirements = get_reference_requirements(LAYER, phase, allow_provisional_basis=True)
    by_id = {item["nutrient_id"]: item for item in requirements}
    assert by_id["lysine_sid"]["min"] == pytest.approx(lysine)
    assert by_id["lysine_sid"]["digestibility_method"] == "SID"
    assert by_id["metabolizable_energy_me"]["unit"] == "kcal/kg"
    assert "crude_protein" not in by_id


def test_layer_rearing_crude_protein_is_reference_only():
    profile = next(p for p in load_reference_catalog()["profiles"] if p["profile_id"] == LAYER)
    assert profile["reference_only_by_phase"]["starter_1"]["crude_protein_fraction"] == pytest.approx(0.20)
