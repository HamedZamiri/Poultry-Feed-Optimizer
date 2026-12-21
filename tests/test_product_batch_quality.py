from copy import deepcopy

import pytest

from src.product_batch_quality import (
    ProductBatchQualityError,
    build_product_batch_disposition,
    build_product_batch_quality_report,
)
from tests.test_production_execution import prepared, execution
from src.production_execution import build_production_execution_report


def prepared_reports():
    plan, ledger = prepared()
    execution_record = execution(plan)
    execution_report = build_production_execution_report(execution_record, plan, ledger)
    return plan, execution_report


def sample_record(plan, execution_report):
    return {
        "schema_version": 1,
        "batch_id": execution_report["batch_id"],
        "order_id": plan["order_id"],
        "execution_id": execution_report["execution_id"],
        "sample_id": "FG-SAMPLE-001",
        "sampled_at": "2026-12-03",
        "sampler": "Quality technician",
        "sampling_method": "Site-approved sampling procedure",
        "sampling_plan_reference": "SAMPLING-PLAN-001",
        "specification_reference": "CUSTOMER-SPEC-001",
        "required_test_ids": ["moisture", "crude_protein", "salmonella"],
        "laboratory_report": {
            "report_id": "FG-LAB-001",
            "lab_name": "Example laboratory",
            "report_date": "2026-12-05",
        },
        "results": [
            {"test_id": "moisture", "value": 11.5, "unit": "%", "analysis_method": "Declared method A", "result_type": "measured", "tested_at": "2026-12-04", "report_id": "FG-LAB-001"},
            {"test_id": "crude_protein", "value": 18.2, "unit": "%", "analysis_method": "Declared method B", "result_type": "measured", "tested_at": "2026-12-04", "report_id": "FG-LAB-001"},
            {"test_id": "salmonella", "value": "not detected", "unit": "qualitative", "analysis_method": "Declared method C", "result_type": "measured", "tested_at": "2026-12-05", "report_id": "FG-LAB-001"},
        ],
    }


def disposition(report, decision="released_for_intended_use"):
    return {
        "schema_version": 1,
        "decision_id": "FG-DISP-001",
        "batch_id": report["batch_id"],
        "order_id": report["order_id"],
        "execution_id": report["execution_id"],
        "sample_id": report["sample_id"],
        "decision": decision,
        "decided_by": "Authorized quality manager",
        "authority_role": "Quality manager",
        "authorization_reference": "AUTH-REF-001",
        "decided_at": "2026-12-06T09:00:00+03:30",
        "reason": "Reviewed against the referenced product specification.",
        "evidence_references": [{"reference_type": "laboratory_report", "reference": "FG-LAB-001"}],
    }


def test_finished_batch_report_links_sample_tests_and_consumed_lots():
    plan, execution_report = prepared_reports()
    report = build_product_batch_quality_report(sample_record(plan, execution_report), execution_report, plan)
    assert report["quality_evidence_status"] == "evidence_complete_for_human_decision"
    assert report["safety_status"] == "not_assessed"
    assert report["product_release_status"] == "not_authorized_by_software"
    assert len(report["consumed_ingredient_lots"]) == 2
    assert {item["test_id"] for item in report["measured_results"]} == {"moisture", "crude_protein", "salmonella"}


def test_missing_required_test_keeps_batch_on_hold_and_blocks_release():
    plan, execution_report = prepared_reports()
    record = sample_record(plan, execution_report)
    record["results"].pop()
    report = build_product_batch_quality_report(record, execution_report, plan)
    assert report["quality_evidence_status"] == "incomplete_hold_for_human_review"
    assert report["missing_required_test_ids"] == ["salmonella"]
    with pytest.raises(ProductBatchQualityError, match="incomplete"):
        build_product_batch_disposition(report, disposition(report))


@pytest.mark.parametrize("field,value", [
    ("batch_id", "OTHER-BATCH"),
    ("execution_id", "OTHER-EXEC"),
    ("order_id", "OTHER-ORDER"),
])
def test_sample_must_match_exact_batch_execution_and_order(field, value):
    plan, execution_report = prepared_reports()
    record = sample_record(plan, execution_report)
    record[field] = value
    with pytest.raises(ProductBatchQualityError, match="does not match"):
        build_product_batch_quality_report(record, execution_report, plan)


def test_sampling_cannot_precede_production_completion():
    plan, execution_report = prepared_reports()
    record = sample_record(plan, execution_report)
    record["sampled_at"] = "2026-12-02"
    with pytest.raises(ProductBatchQualityError, match="cannot precede"):
        build_product_batch_quality_report(record, execution_report, plan)


def test_duplicate_or_unrequested_tests_are_rejected():
    plan, execution_report = prepared_reports()
    record = sample_record(plan, execution_report)
    record["results"].append(deepcopy(record["results"][0]))
    with pytest.raises(ProductBatchQualityError, match="Duplicate"):
        build_product_batch_quality_report(record, execution_report, plan)
    record = sample_record(plan, execution_report)
    record["results"][0]["test_id"] = "not-configured"
    with pytest.raises(ProductBatchQualityError, match="not in required_test_ids"):
        build_product_batch_quality_report(record, execution_report, plan)


def test_predicted_test_result_cannot_support_finished_product_decision():
    plan, execution_report = prepared_reports()
    record = sample_record(plan, execution_report)
    record["results"][0]["result_type"] = "predicted"
    with pytest.raises(ProductBatchQualityError, match="must be measured"):
        build_product_batch_quality_report(record, execution_report, plan)


def test_test_report_identity_and_test_date_are_validated():
    plan, execution_report = prepared_reports()
    record = sample_record(plan, execution_report)
    record["results"][0]["report_id"] = "OTHER-REPORT"
    with pytest.raises(ProductBatchQualityError, match="must match"):
        build_product_batch_quality_report(record, execution_report, plan)
    record = sample_record(plan, execution_report)
    record["results"][0]["tested_at"] = "2026-12-06"
    with pytest.raises(ProductBatchQualityError, match="no later than report_date"):
        build_product_batch_quality_report(record, execution_report, plan)


@pytest.mark.parametrize("decision", ["released_for_intended_use", "rejected", "hold"])
def test_human_batch_dispositions_are_recorded_without_software_release_authority(decision):
    plan, execution_report = prepared_reports()
    quality_report = build_product_batch_quality_report(sample_record(plan, execution_report), execution_report, plan)
    result = build_product_batch_disposition(quality_report, disposition(quality_report, decision))
    assert result["decision"] == decision
    assert result["authorization_status"] == "asserted_not_independently_verified"
    assert result["safety_status"] == "not_assessed"
    if decision == "released_for_intended_use":
        assert result["product_release_status"] == "human_recorded_release_for_intended_use"
    else:
        assert result["product_release_status"] == "blocked_by_human_disposition"


def test_disposition_identity_timestamp_and_evidence_are_strict():
    plan, execution_report = prepared_reports()
    quality_report = build_product_batch_quality_report(sample_record(plan, execution_report), execution_report, plan)
    record = disposition(quality_report)
    record["sample_id"] = "OTHER-SAMPLE"
    with pytest.raises(ProductBatchQualityError, match="does not match"):
        build_product_batch_disposition(quality_report, record)
    record = disposition(quality_report)
    record["decided_at"] = "2026-12-02T09:00:00+03:30"
    with pytest.raises(ProductBatchQualityError, match="cannot precede"):
        build_product_batch_disposition(quality_report, record)
    record = disposition(quality_report)
    record["evidence_references"] = []
    with pytest.raises(ProductBatchQualityError, match="non-empty"):
        build_product_batch_disposition(quality_report, record)


def test_non_completed_execution_cannot_be_sampled_as_finished_product():
    plan, execution_report = prepared_reports()
    execution_report["execution_status"] = "aborted"
    with pytest.raises(ProductBatchQualityError, match="completed production execution"):
        build_product_batch_quality_report(sample_record(plan, execution_report), execution_report, plan)



def test_consumed_lot_genealogy_sums_actual_issued_quantity_per_reservation():
    plan, execution_report = prepared_reports()
    report = build_product_batch_quality_report(sample_record(plan, execution_report), execution_report, plan)
    assert sum(item["issued_quantity_kg"] for item in report["consumed_ingredient_lots"]) == 180


def test_issue_event_must_identify_exact_execution_and_batch():
    plan, execution_report = prepared_reports()
    execution_report["proposed_inventory_events"][0]["reference"] = "production_execution:OTHER;batch:OTHER;scale_ticket:X"
    with pytest.raises(ProductBatchQualityError, match="does not identify this exact execution and batch"):
        build_product_batch_quality_report(sample_record(plan, execution_report), execution_report, plan)


def test_disposition_cannot_precede_laboratory_report_date():
    plan, execution_report = prepared_reports()
    quality_report = build_product_batch_quality_report(sample_record(plan, execution_report), execution_report, plan)
    record = disposition(quality_report)
    record["decided_at"] = "2026-12-04T09:00:00+03:30"
    with pytest.raises(ProductBatchQualityError, match="cannot precede the laboratory report date"):
        build_product_batch_disposition(quality_report, record)
