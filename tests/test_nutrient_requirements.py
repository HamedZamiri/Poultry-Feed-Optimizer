"""Tests for nutrient identity, analytical basis, provenance and layer intake conversion."""
import copy
import pytest

from src.nutrient_requirements import (
    NutrientRequirementError,
    convert_daily_intake_to_concentration,
    validate_requirement,
    build_optimizer_constraints,
)


SOURCE = {
    "publisher": "Example technical publisher",
    "document_title": "Example poultry nutrition guide",
    "edition": "2025",
    "page_or_table": "Table 1",
    "url": "https://example.org/poultry-guide.pdf",
    "retrieved_date": "2026-12-21",
}


def requirement(**overrides):
    data = {
        "nutrient_id": "lysine_sid",
        "analytical_form": "digestible",
        "digestibility_method": "SID",
        "measurement_basis": "diet_concentration",
        "basis": "as_fed",
        "unit": "g/kg",
        "min": 8.0,
        "max": None,
        "source": copy.deepcopy(SOURCE),
    }
    data.update(overrides)
    return data


def test_valid_sid_requirement_keeps_semantic_identity():
    clean = validate_requirement(requirement())
    assert clean["nutrient_id"] == "lysine_sid"
    assert clean["digestibility_method"] == "SID"
    assert clean["unit"] == "g/kg"


def test_total_and_sid_amino_acids_are_not_interchangeable():
    with pytest.raises(NutrientRequirementError, match="analytical_form"):
        validate_requirement(requirement(nutrient_id="lysine_total"))
    with pytest.raises(NutrientRequirementError, match="digestibility_method"):
        validate_requirement(requirement(digestibility_method="total"))


@pytest.mark.parametrize("nutrient_id,form,unit,energy_system", [
    ("calcium_total", "total", "g/kg", None),
    ("phosphorus_available", "available", "g/kg", None),
    ("phosphorus_digestible", "digestible", "g/kg", None),
    ("metabolizable_energy_amen", "metabolizable", "kcal/kg", "AMEn"),
])
def test_distinct_mineral_and_energy_identities(nutrient_id, form, unit, energy_system):
    data = requirement(
        nutrient_id=nutrient_id,
        analytical_form=form,
        digestibility_method=None,
        energy_system=energy_system,
        unit=unit,
        min=1.0,
    )
    assert validate_requirement(data)["nutrient_id"] == nutrient_id


def test_daily_intake_requirement_requires_per_bird_per_day_basis():
    data = requirement(
        measurement_basis="daily_intake_per_bird",
        basis="per_bird_per_day",
        unit="mg/bird/day",
        min=800,
    )
    assert validate_requirement(data)["basis"] == "per_bird_per_day"
    with pytest.raises(NutrientRequirementError, match="per_bird_per_day"):
        validate_requirement({**data, "basis": "as_fed"})


def test_layer_daily_intake_converts_to_concentration_with_explicit_feed_intake():
    data = requirement(
        measurement_basis="daily_intake_per_bird",
        basis="per_bird_per_day",
        unit="mg/bird/day",
        min=800,
        max=900,
    )
    converted = convert_daily_intake_to_concentration(
        data,
        feed_intake_value=110,
        feed_intake_unit="g/bird/day",
        feed_intake_basis="as_fed",
    )
    assert converted["unit"] == "mg/kg"
    assert converted["measurement_basis"] == "diet_concentration"
    assert converted["basis"] == "as_fed"
    assert converted["min"] == pytest.approx(800 / 0.110)
    assert converted["max"] == pytest.approx(900 / 0.110)
    assert converted["conversion"]["feed_intake_kg_per_bird_day"] == pytest.approx(0.110)


def test_daily_intake_conversion_supports_energy_units():
    data = requirement(
        nutrient_id="metabolizable_energy_amen",
        analytical_form="metabolizable",
        digestibility_method=None,
        energy_system="AMEn",
        measurement_basis="daily_intake_per_bird",
        basis="per_bird_per_day",
        unit="kcal/bird/day",
        min=300,
    )
    converted = convert_daily_intake_to_concentration(
        data,
        feed_intake_value=0.1,
        feed_intake_unit="kg/bird/day",
        feed_intake_basis="as_fed",
    )
    assert converted["unit"] == "kcal/kg"
    assert converted["min"] == pytest.approx(3000)


def test_daily_intake_conversion_preserves_dry_matter_basis_when_explicit():
    data = requirement(
        measurement_basis="daily_intake_per_bird",
        basis="per_bird_per_day",
        unit="g/bird/day",
        min=1.2,
    )
    converted = convert_daily_intake_to_concentration(
        data,
        feed_intake_value=100,
        feed_intake_unit="g/bird/day",
        feed_intake_basis="dry_matter",
    )
    assert converted["basis"] == "dry_matter"
    assert converted["unit"] == "g/kg"
    assert converted["min"] == pytest.approx(12)


@pytest.mark.parametrize("value,unit,basis", [
    (0, "g/bird/day", "as_fed"),
    (-1, "g/bird/day", "as_fed"),
    (100, "lb/bird/day", "as_fed"),
    (100, "g/bird/day", "wet_basis"),
])
def test_daily_intake_conversion_rejects_invalid_feed_intake(value, unit, basis):
    data = requirement(
        measurement_basis="daily_intake_per_bird",
        basis="per_bird_per_day",
        unit="mg/bird/day",
        min=800,
    )
    with pytest.raises(NutrientRequirementError):
        convert_daily_intake_to_concentration(
            data,
            feed_intake_value=value,
            feed_intake_unit=unit,
            feed_intake_basis=basis,
        )


def test_concentration_requirement_cannot_be_converted_as_daily_intake():
    with pytest.raises(NutrientRequirementError, match="Only daily_intake"):
        convert_daily_intake_to_concentration(
            requirement(),
            feed_intake_value=100,
            feed_intake_unit="g/bird/day",
            feed_intake_basis="as_fed",
        )


def test_requirement_requires_source_provenance():
    data = requirement()
    del data["source"]["publisher"]
    with pytest.raises(NutrientRequirementError, match="publisher"):
        validate_requirement(data)


def test_requirement_rejects_bad_source_date_and_non_https_url():
    data = requirement()
    data["source"]["retrieved_date"] = "21/12/2026"
    with pytest.raises(NutrientRequirementError, match="ISO"):
        validate_requirement(data)
    data = requirement()
    data["source"]["url"] = "http://example.org/file.pdf"
    with pytest.raises(NutrientRequirementError, match="HTTPS"):
        validate_requirement(data)


def test_requirement_rejects_invalid_limits():
    with pytest.raises(NutrientRequirementError, match="min cannot exceed max"):
        validate_requirement(requirement(min=9, max=8))
    with pytest.raises(NutrientRequirementError, match="fraction"):
        validate_requirement(requirement(unit="fraction", min=1.2))


def test_requirement_returns_defensive_copy():
    data = requirement()
    clean = validate_requirement(data)
    clean["source"]["publisher"] = "changed"
    assert data["source"]["publisher"] == "Example technical publisher"



def test_profile_scoped_requirements_build_optimizer_constraints():
    data = requirement(
        profile_id="broiler_ross_as_hatched_2_0_3_5kg",
        phase_id="starter",
    )
    constraints = build_optimizer_constraints(
        [data],
        profile_id="broiler_ross_as_hatched_2_0_3_5kg",
        phase_id="starter",
    )
    assert constraints["lysine_sid"]["min"] == 8.0
    assert constraints["lysine_sid"]["unit"] == "g/kg"
    assert constraints["lysine_sid"]["basis"] == "as_fed"
    assert constraints["lysine_sid"]["digestibility_method"] == "SID"
    assert constraints["lysine_sid"]["source"] == SOURCE


def test_optimizer_constraint_adapter_rejects_cross_profile_requirements():
    data = requirement(
        profile_id="layer_hyline_brown_conventional_2025",
        phase_id="starter_1",
    )
    with pytest.raises(NutrientRequirementError, match="profile_id does not match"):
        build_optimizer_constraints(
            [data],
            profile_id="broiler_ross_as_hatched_2_0_3_5kg",
            phase_id="starter",
        )


def test_optimizer_constraint_adapter_rejects_cross_phase_requirements():
    data = requirement(
        profile_id="broiler_ross_as_hatched_2_0_3_5kg",
        phase_id="grower",
    )
    with pytest.raises(NutrientRequirementError, match="phase_id does not match"):
        build_optimizer_constraints(
            [data],
            profile_id="broiler_ross_as_hatched_2_0_3_5kg",
            phase_id="starter",
        )


def test_optimizer_constraint_adapter_rejects_daily_intake_until_converted():
    data = requirement(
        profile_id="layer_hyline_brown_conventional_2025",
        phase_id="layer_2",
        measurement_basis="daily_intake_per_bird",
        basis="per_bird_per_day",
        unit="mg/bird/day",
        min=800,
    )
    with pytest.raises(NutrientRequirementError, match="convert it using explicit feed intake"):
        build_optimizer_constraints(
            [data],
            profile_id="layer_hyline_brown_conventional_2025",
            phase_id="layer_2",
        )


def test_optimizer_constraint_adapter_rejects_duplicate_nutrients():
    data = requirement(
        profile_id="broiler_ross_as_hatched_2_0_3_5kg",
        phase_id="starter",
    )
    with pytest.raises(NutrientRequirementError, match="Duplicate nutrient"):
        build_optimizer_constraints(
            [data, copy.deepcopy(data)],
            profile_id="broiler_ross_as_hatched_2_0_3_5kg",
            phase_id="starter",
        )


def test_optimizer_constraint_adapter_rejects_unknown_profile_phase_pair():
    data = requirement(
        profile_id="layer_hyline_brown_conventional_2025",
        phase_id="starter",
    )
    with pytest.raises(NutrientRequirementError, match="Unknown profile/phase"):
        build_optimizer_constraints(
            [data],
            profile_id="layer_hyline_brown_conventional_2025",
            phase_id="starter",
        )
