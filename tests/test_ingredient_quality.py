"""Tests for traceable ingredient safety and quality indicators."""
import copy
import pytest

from src.ingredient_catalog import IngredientCatalogError, build_selected_ingredient_matrix, validate_catalog
from src.ingredient_quality import IngredientQualityError, validate_quality_indicators


def indicator(metric_id="aflatoxin_b1", value=2.5, unit="ug/kg", report_id="LAB-2026-001"):
    return {
        "metric_id": metric_id,
        "value": value,
        "unit": unit,
        "analysis_method": "Validated LC-MS/MS laboratory method",
        "result_type": "measured",
        "tested_at": "2026-11-05",
        "report_id": report_id,
    }


def test_mycotoxin_result_is_validated_and_report_linked():
    result = validate_quality_indicators(
        [indicator()], ingredient_class="cereal_grain", report_id="LAB-2026-001"
    )
    assert result["indicators"][0]["metric_id"] == "aflatoxin_b1"
    assert result["indicators"][0]["value"] == pytest.approx(2.5)
    assert result["warnings"] == []


@pytest.mark.parametrize("record,match", [
    (indicator(unit="mg/kg"), "exactly 'ug/kg'"),
    (indicator(report_id="OTHER-REPORT"), "must match"),
    (indicator(value=float("nan")), "finite non-negative"),
    (indicator(value=True), "finite non-negative"),
    (indicator(value=-1), "finite non-negative"),
])
def test_indicator_rejects_bad_value_unit_or_report(record, match):
    with pytest.raises(IngredientQualityError, match=match):
        validate_quality_indicators([record], ingredient_class="cereal_grain", report_id="LAB-2026-001")


def test_indicator_rejects_incompatible_ingredient_class():
    with pytest.raises(IngredientQualityError, match="not registered"):
        validate_quality_indicators(
            [indicator()], ingredient_class="added_fat_oil", report_id="LAB-2026-001"
        )


def test_soy_processing_indicator_requires_matching_class_and_exact_unit():
    result = validate_quality_indicators(
        [indicator("urease_delta_ph", 0.08, "delta_pH")],
        ingredient_class="soybean_meal",
        report_id="LAB-2026-001",
    )
    assert result["indicators"][0]["unit"] == "delta_pH"


def test_empty_indicator_panel_warns_but_does_not_claim_safety():
    result = validate_quality_indicators([], ingredient_class="cereal_grain", report_id="LAB-2026-001")
    assert result["indicators"] == []
    assert any("not evidence that the lot is safe" in item for item in result["warnings"])


def test_duplicate_indicator_ids_are_rejected():
    with pytest.raises(IngredientQualityError, match="Duplicate"):
        validate_quality_indicators(
            [indicator(), indicator(value=3.0)],
            ingredient_class="cereal_grain",
            report_id="LAB-2026-001",
        )


def _catalogue_with_quality_result():
    from tests.test_ingredient_catalog import catalog
    data = catalog()
    corn = data["ingredients"][0]
    corn["ingredient_class"] = "cereal_grain"
    corn["samples"][0]["quality_indicators"] = [indicator()]
    return data


def test_catalogue_preserves_quality_results_but_keeps_them_out_of_lp_matrix():
    data = _catalogue_with_quality_result()
    clean = validate_catalog(data)
    sample = clean["ingredients"][0]["samples"][0]
    assert sample["quality_indicators"][0]["metric_id"] == "aflatoxin_b1"
    matrix, metadata = build_selected_ingredient_matrix(
        data,
        {"corn": "corn-2026-10", "soybean_meal": "sbm-2026-10"},
        {
            "lysine_sid": {
                "min": 8.0, "max": None, "unit": "g/kg", "basis": "as_fed",
                "analytical_form": "digestible", "digestibility_method": "SID", "energy_system": None,
            }
        },
    )
    assert "quality_indicators" not in matrix[0]
    assert metadata["corn"]["quality_indicators"][0]["metric_id"] == "aflatoxin_b1"


def test_catalogue_rejects_quality_indicator_linked_to_different_report():
    data = _catalogue_with_quality_result()
    data["ingredients"][0]["samples"][0]["quality_indicators"][0]["report_id"] = "OTHER"
    with pytest.raises(IngredientCatalogError, match="must match"):
        validate_catalog(data)
