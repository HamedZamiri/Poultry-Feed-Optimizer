"""Tests for Iran-specific, source-gated regulatory compliance evaluation."""
import copy
import pytest

from src.feed_compliance import (
    FeedComplianceError,
    evaluate_ingredient_compliance,
    load_iran_regulatory_profile,
    validate_legal_rule,
)


def rule(**overrides):
    data = {
        "rule_id": "IR-5925-AFB1-TEST",
        "metric_id": "aflatoxin_b1",
        "operator": "max",
        "limit": 5.0,
        "unit": "ug/kg",
        "ingredient_classes": ["cereal_grain"],
        "animal_categories": ["broiler"],
        "feed_types": ["ingredient"],
        "source_document_id": "iran_standard_5925",
        "source_url": "https://standard.isiri.gov.ir/",
        "source_type": "official_primary",
        "verification_status": "verified_active",
        "source_revision": "Verified official edition",
        "source_clause": "Clause 4.2",
        "verified_on": "2026-01-01",
        "verified_by": "Qualified reviewer",
        "effective_from": "2026-01-01",
        "effective_to": None,
    }
    data.update(overrides)
    return data


def test_iran_profile_is_research_in_progress_and_does_not_activate_unverified_limits():
    profile = load_iran_regulatory_profile()
    assert profile["jurisdiction"]["country_code"] == "IR"
    assert profile["jurisdiction"]["profile_status"] == "research_in_progress"
    assert profile["rules"] == []
    assert any(item["standard_number"] == "5925" for item in profile["documents"])


def test_no_verified_rule_means_not_assessed_not_passed():
    result = evaluate_ingredient_compliance(
        indicators=[{"metric_id": "aflatoxin_b1", "value": 2.0, "unit": "ug/kg"}],
        ingredient_class="cereal_grain", animal_category="broiler",
        feed_type="ingredient", evaluation_date="2026-12-21",
    )
    assert result["overall_status"] == "not_assessed"
    assert result["rule_results"] == []


def test_verified_rule_can_be_evaluated_with_exact_scope_and_unit():
    result = evaluate_ingredient_compliance(
        indicators=[{"metric_id": "aflatoxin_b1", "value": 4.0, "unit": "ug/kg"}],
        ingredient_class="cereal_grain", animal_category="broiler",
        feed_type="ingredient", evaluation_date="2026-12-21", rules=[rule()],
    )
    assert result["overall_status"] == "conforming_to_evaluated_rules"
    assert result["rule_results"][0]["source_document_id"] == "iran_standard_5925"


def test_exceeding_verified_rule_is_nonconforming():
    result = evaluate_ingredient_compliance(
        indicators=[{"metric_id": "aflatoxin_b1", "value": 6.0, "unit": "ug/kg"}],
        ingredient_class="cereal_grain", animal_category="broiler",
        feed_type="ingredient", evaluation_date="2026-12-21", rules=[rule()],
    )
    assert result["overall_status"] == "nonconforming"


def test_rule_scope_mismatch_does_not_apply():
    result = evaluate_ingredient_compliance(
        indicators=[{"metric_id": "aflatoxin_b1", "value": 6.0, "unit": "ug/kg"}],
        ingredient_class="soybean_meal", animal_category="broiler",
        feed_type="ingredient", evaluation_date="2026-12-21", rules=[rule()],
    )
    assert result["overall_status"] == "not_assessed"


def test_rule_unit_mismatch_never_auto_converts():
    result = evaluate_ingredient_compliance(
        indicators=[{"metric_id": "aflatoxin_b1", "value": 6.0, "unit": "mg/kg"}],
        ingredient_class="cereal_grain", animal_category="broiler",
        feed_type="ingredient", evaluation_date="2026-12-21", rules=[rule()],
    )
    assert result["overall_status"] == "requires_review"
    assert result["rule_results"][0]["status"] == "unit_mismatch"


def test_missing_required_test_requires_review_not_pass():
    result = evaluate_ingredient_compliance(
        indicators=[], ingredient_class="cereal_grain", animal_category="broiler",
        feed_type="ingredient", evaluation_date="2026-12-21", rules=[rule()],
    )
    assert result["overall_status"] == "requires_review"
    assert result["rule_results"][0]["status"] == "missing_test"


@pytest.mark.parametrize("changes,match", [
    ({"verification_status": "candidate_pending_primary_verification"}, "verified_active"),
    ({"source_type": "secondary_news"}, "official_primary"),
    ({"source_url": "https://example.com/rule"}, "recognized Iranian official"),
    ({"source_revision": ""}, "source_revision"),
    ({"unit": " "}, "unit is required"),
    ({"effective_to": "2025-01-01"}, "cannot precede"),
    ({"operator": "approx"}, "operator"),
])
def test_unverified_or_malformed_rule_is_rejected(changes, match):
    with pytest.raises(FeedComplianceError, match=match):
        validate_legal_rule(rule(**changes))


def test_rule_effective_date_is_respected():
    result = evaluate_ingredient_compliance(
        indicators=[{"metric_id": "aflatoxin_b1", "value": 6.0, "unit": "ug/kg"}],
        ingredient_class="cereal_grain", animal_category="broiler",
        feed_type="ingredient", evaluation_date="2025-12-31", rules=[rule()],
    )
    assert result["overall_status"] == "not_assessed"


def test_duplicate_indicator_results_are_rejected():
    with pytest.raises(FeedComplianceError, match="Duplicate"):
        evaluate_ingredient_compliance(
            indicators=[
                {"metric_id": "aflatoxin_b1", "value": 1.0, "unit": "ug/kg"},
                {"metric_id": "aflatoxin_b1", "value": 2.0, "unit": "ug/kg"},
            ],
            ingredient_class="cereal_grain", animal_category="broiler",
            feed_type="ingredient", evaluation_date="2026-12-21", rules=[rule()],
        )
