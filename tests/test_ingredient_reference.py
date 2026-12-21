"""Tests for literature-only ingredient composition reference profiles."""
import copy
import pytest

from src.ingredient_reference import (
    IngredientReferenceError,
    compare_sample_to_reference,
    get_reference_profile,
    list_reference_profiles,
    load_reference_catalog,
    validate_reference_catalog,
)


def test_reference_catalog_contains_distinct_ingredient_and_region_profiles():
    profiles = list_reference_profiles()
    ids = {item["profile_id"] for item in profiles}
    assert "maize_grain_europe" in ids
    assert "maize_grain_north_africa_middle_east" in ids
    assert "soybean_meal_type48" in ids
    assert "soybean_meal_type50" in ids
    assert "soybean_meal_low_protein_44_46" in ids
    assert get_reference_profile("soybean_meal_type48")["reference_values"]["crude_protein"]["mean"] == pytest.approx(52.6)


def test_reference_profile_preserves_statistical_metadata_and_provenance():
    profile = get_reference_profile("maize_grain_europe")
    cp = profile["reference_values"]["crude_protein"]
    assert cp == {
        "mean": 9.4, "sd": 0.8, "min": 7.2, "max": 12.4,
        "sample_count": 11175, "unit": "%", "basis": "dry_matter", "estimate": False,
    }
    assert profile["source"]["publisher"] == "Feedipedia (INRAE, CIRAD, AFZ, FAO)"


def test_comparison_flags_outliers_without_rejecting_or_changing_sample():
    analyses = {
        "crude_protein": {"value": 12.5, "unit": "%", "basis": "dry_matter"},
        "dry_matter": {"value": 88.0, "unit": "%", "basis": "as_fed"},
    }
    result = compare_sample_to_reference("maize_grain_europe", analyses)
    statuses = {item["metric"]: item["status"] for item in result["comparisons"]}
    assert statuses["crude_protein"] == "outside_reference_range"
    assert statuses["dry_matter"] == "within_reference_range"
    assert result["optimizer_eligible"] is False
    assert len(result["warnings"]) == 1
    assert analyses["crude_protein"]["value"] == 12.5


def test_comparison_never_converts_incompatible_units_or_bases():
    result = compare_sample_to_reference(
        "maize_grain_europe",
        {"crude_protein": {"value": 9.4, "unit": "%", "basis": "as_fed"}},
    )
    item = next(x for x in result["comparisons"] if x["metric"] == "crude_protein")
    assert item["status"] == "not_comparable"
    assert item["expected_basis"] == "dry_matter"


def test_comparison_marks_unprovided_reference_metrics():
    result = compare_sample_to_reference("soybean_meal_type48", {})
    assert result["comparisons"]
    assert all(item["status"] == "not_provided" for item in result["comparisons"])


def test_reference_catalog_rejects_invalid_statistics():
    catalog = load_reference_catalog()
    bad = copy.deepcopy(catalog)
    bad["profiles"][0]["reference_values"]["crude_protein"]["min"] = 20
    with pytest.raises(IngredientReferenceError, match="statistical bounds"):
        validate_reference_catalog(bad)


def test_reference_catalog_rejects_invalid_sample_count():
    catalog = load_reference_catalog()
    bad = copy.deepcopy(catalog)
    bad["profiles"][0]["reference_values"]["crude_protein"]["sample_count"] = 0
    with pytest.raises(IngredientReferenceError, match="sample_count"):
        validate_reference_catalog(bad)


def test_unknown_reference_profile_is_rejected():
    with pytest.raises(IngredientReferenceError, match="Unknown ingredient reference profile"):
        get_reference_profile("generic_corn")
