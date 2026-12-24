import pytest

from src.operational_readiness import (
    OperationalReadinessError,
    build_operational_readiness_report,
)


def valid_inputs():
    return {
        "nutrient_result_type_counts": {
            "corn": {"measured": 4, "predicted": 1, "calculated": 0},
            "soy": {"measured": 5, "predicted": 0, "calculated": 1},
        },
        "price_freshness": {
            "evaluation_date": "2026-12-24",
            "maximum_age_days": 14,
            "selected_ingredients": {
                "corn": {"age_days": 2, "status": "within_configured_validity_window"},
                "soy": {"age_days": 3, "status": "within_configured_validity_window"},
            },
        },
        "sample_freshness": {
            "evaluation_date": "2026-12-24",
            "maximum_age_days": 90,
            "selected_ingredients": {
                "corn": {"sample_id": "corn-sample", "age_days": 53, "status": "within_configured_validity_window"},
                "soy": {"sample_id": "soy-sample", "age_days": 60, "status": "within_configured_validity_window"},
            },
        },
        "lot_traceability": {
            "status": "all_selected_samples_linked_intake_complete_and_human_accepted",
            "linked_selected_sample_count": 2,
        },
        "inventory_control": {
            "enabled": True,
            "status": "selected_samples_have_available_human_accepted_stock",
            "as_of_date": "2026-12-24",
        },
        "regulatory_statuses": {
            "corn": "not_assessed",
            "soy": "not_assessed",
        },
    }


def test_readiness_report_blocks_when_iranian_rules_are_not_assessed():
    report = build_operational_readiness_report(**valid_inputs())
    assert report["calculation_status"] == "completed"
    assert report["overall_status"] == "blocked_pending_required_evidence_or_verified_rules"
    assert report["feed_release_status"] == "not_authorized_by_software"
    regulatory = next(item for item in report["checks"] if item["check_id"] == "iranian_regulatory_assessment")
    assert regulatory["status"] == "blocked_not_fully_assessed"
    assert any(item["check_id"] == "iranian_regulatory_assessment" for item in report["blockers"])


def test_readiness_report_requires_human_review_even_if_evaluated_rules_conform():
    data = valid_inputs()
    data["regulatory_statuses"] = {
        "corn": "conforming_to_evaluated_rules",
        "soy": "conforming_to_evaluated_rules",
    }
    report = build_operational_readiness_report(**data)
    assert report["overall_status"] == "requires_human_technical_review"
    assert report["blockers"] == []
    assert report["human_review_required"] is True
    assert report["feed_release_status"] == "not_authorized_by_software"


def test_readiness_report_surfaces_stale_price_blockers():
    data = valid_inputs()
    data["price_freshness"]["selected_ingredients"]["soy"]["status"] = "stale"
    data["regulatory_statuses"] = {"corn": "conforming_to_evaluated_rules", "soy": "conforming_to_evaluated_rules"}
    report = build_operational_readiness_report(**data)
    price_check = next(item for item in report["checks"] if item["check_id"] == "supplier_price_freshness")
    assert price_check["status"] == "blocked"
    assert price_check["affected_ingredients"] == ["soy"]


def test_readiness_report_rejects_missing_price_detail():
    data = valid_inputs()
    data["price_freshness"]["selected_ingredients"] = {}
    with pytest.raises(OperationalReadinessError, match="non-empty mapping"):
        build_operational_readiness_report(**data)



def test_readiness_report_surfaces_stale_laboratory_samples():
    data = valid_inputs()
    data["sample_freshness"]["selected_ingredients"]["soy"]["status"] = "stale"
    data["regulatory_statuses"] = {
        "corn": "conforming_to_evaluated_rules",
        "soy": "conforming_to_evaluated_rules",
    }
    report = build_operational_readiness_report(**data)
    sample_check = next(item for item in report["checks"] if item["check_id"] == "laboratory_sample_freshness")
    assert sample_check["status"] == "blocked"
    assert sample_check["affected_ingredients"] == ["soy"]


def test_readiness_report_rejects_missing_sample_freshness_detail():
    data = valid_inputs()
    data["sample_freshness"]["selected_ingredients"] = {}
    with pytest.raises(OperationalReadinessError, match="non-empty mapping"):
        build_operational_readiness_report(**data)



def test_readiness_report_blocks_incomplete_profile_aware_nutrient_coverage():
    data = valid_inputs()
    data["nutrient_coverage"] = {
        "status": "incomplete_measured_coverage",
        "operational_coverage_gate": "blocked",
        "summary": {"not_covered_evidence_slots": 2},
        "profile": {"species": "broiler"},
        "phase": {"phase_id": "starter"},
    }
    report = build_operational_readiness_report(**data)
    coverage = next(item for item in report["checks"] if item["check_id"] == "profile_aware_nutrient_coverage")
    assert coverage["status"] == "blocked"
    assert coverage["blocking"] is True
    assert any(item["check_id"] == "profile_aware_nutrient_coverage" for item in report["blockers"])


def test_readiness_report_passes_complete_profile_aware_nutrient_coverage():
    data = valid_inputs()
    data["regulatory_statuses"] = {
        "corn": "conforming_to_evaluated_rules",
        "soy": "conforming_to_evaluated_rules",
    }
    data["nutrient_coverage"] = {
        "status": "complete_measured_coverage",
        "operational_coverage_gate": "satisfied",
        "summary": {"not_covered_evidence_slots": 0},
        "profile": {"species": "broiler"},
        "phase": {"phase_id": "starter"},
    }
    report = build_operational_readiness_report(**data)
    coverage = next(item for item in report["checks"] if item["check_id"] == "profile_aware_nutrient_coverage")
    assert coverage["status"] == "passed"
    assert report["overall_status"] == "requires_human_technical_review"
