"""Tests for operator-configurable ingredient lot intake review."""
import pytest

from src.ingredient_intake import IngredientIntakeError, build_lot_intake_review


def dossier():
    return {
        "schema_version": 1, "jurisdiction": "IR",
        "ingredient_id": "corn", "ingredient_class": "cereal_grain",
        "lot_id": "CORN-LOT-2026-001",
        "supplier": {"supplier_id": "SUP-01", "name": "Example supplier", "country": "IR"},
        "receipt_date": "2026-10-01",
        "sample": {"sample_id": "SAMPLE-001", "sampled_at": "2026-10-02",
                   "sampling_method": "Composite sampling", "sampler": "QA technician",
                   "sampling_plan_reference": "SOP-SAMPLE-01"},
        "laboratory_report": {"report_id": "LAB-001", "lab_name": "Example lab",
                              "report_date": "2026-10-06", "report_reference": "Report page 1",
                              "accreditation": {"status": "claimed"}},
        "results": [{"metric_id": "aflatoxin_b1", "value": 2.5, "unit": "ug/kg",
                     "analysis_method": "LC-MS/MS", "result_type": "measured",
                     "tested_at": "2026-10-05", "report_id": "LAB-001",
                     "sample_id": "SAMPLE-001", "basis": "as_received"}],
        "chain_of_custody": [{"event_type": "sampled", "occurred_at": "2026-10-02T09:00:00+03:30",
                              "actor": "QA technician", "location": "Supplier warehouse"}],
    }

def intake():
    return {
        "schema_version": 1,
        "receipt_id": "RECEIPT-001",
        "received_at": "2026-10-01T10:00:00+03:30",
        "reviewer": "QA reviewer",
        "required_documents": [
            {"document_type": "delivery_note", "requirement_reference": "SITE-SOP-REC-01"},
            {"document_type": "weighbridge_ticket", "requirement_reference": "SITE-SOP-REC-02"},
        ],
        "documents": [
            {"document_type": "delivery_note", "document_reference": "DN-001",
             "status": "verified", "issuer": "Supplier", "issued_at": "2026-10-01",
             "verified_by": "QA reviewer", "verified_at": "2026-10-01T09:00:00+03:30"},
            {"document_type": "weighbridge_ticket", "document_reference": "WB-001",
             "status": "verified", "issuer": "Weighbridge", "issued_at": "2026-10-01",
             "verified_by": "QA reviewer", "verified_at": "2026-10-01T09:05:00+03:30"},
        ],
        "required_quality_metrics": [
            {"metric_id": "aflatoxin_b1", "requirement_reference": "CUSTOMER-SPEC-01"}
        ],
        "physical_inspections": [
            {"check_id": "packaging_integrity", "requirement_reference": "SITE-SOP-REC-03",
             "result": "pass", "checked_by": "QA reviewer", "checked_at": "2026-10-01T09:10:00+03:30", "notes": "No visible damage"}
        ],
    }


def test_complete_intake_is_only_ready_for_authorized_human_decision():
    result = build_lot_intake_review(dossier(), intake())
    assert result["review_status"] == "complete_for_authorized_human_decision"
    assert result["safety_status"] == "not_assessed"
    assert result["regulatory_compliance_status"] == "not_assessed"
    assert result["release_status"] == "not_authorized_by_software"
    assert result["document_review"]["verified_count"] == 2
    assert result["laboratory_review"]["recorded_measured_count"] == 1


def test_missing_document_and_metric_hold_the_lot_for_review():
    data = intake()
    data["documents"] = data["documents"][:1]
    data["required_quality_metrics"].append({
        "metric_id": "deoxynivalenol_don", "requirement_reference": "CUSTOMER-SPEC-02"
    })
    result = build_lot_intake_review(dossier(), data)
    assert result["review_status"] == "hold_for_human_review"
    assert result["document_review"]["missing"] == ["weighbridge_ticket"]
    assert result["laboratory_review"]["missing"] == ["deoxynivalenol_don"]


def test_unverified_document_does_not_count_as_complete():
    data = intake()
    data["documents"][0]["status"] = "provided_unverified"
    data["documents"][0].pop("verified_by")
    data["documents"][0].pop("verified_at")
    result = build_lot_intake_review(dossier(), data)
    assert result["review_status"] == "hold_for_human_review"
    assert result["document_review"]["unverified"] == ["delivery_note"]


@pytest.mark.parametrize("inspection_result,expected", [
    ("fail", "failed"), ("not_checked", "not_checked")
])
def test_failed_or_unchecked_physical_inspection_holds_lot(inspection_result, expected):
    data = intake()
    data["physical_inspections"][0]["result"] = inspection_result
    result = build_lot_intake_review(dossier(), data)
    assert result["review_status"] == "hold_for_human_review"
    assert result["physical_inspection"][expected] == ["packaging_integrity"]


def test_non_measured_quality_result_does_not_satisfy_required_test():
    lot = dossier()
    lot["results"][0]["result_type"] = "predicted"
    result = build_lot_intake_review(lot, intake())
    assert result["review_status"] == "hold_for_human_review"
    assert result["laboratory_review"]["not_measured"] == ["aflatoxin_b1"]


def test_no_configured_requirements_holds_instead_of_implying_completeness():
    data = intake()
    data["required_documents"] = []
    data["documents"] = []
    data["required_quality_metrics"] = []
    data["physical_inspections"] = []
    result = build_lot_intake_review(dossier(), data)
    assert result["review_status"] == "hold_for_human_review"
    assert result["checklist_configuration_status"] == "not_configured"
    assert result["document_review"]["required_count"] == 0
    assert result["laboratory_review"]["required_metric_count"] == 0


@pytest.mark.parametrize("mutate,match", [
    (lambda x: x.update(received_at="2026-10-07T10:00:00"), "timezone-aware"),
    (lambda x: x.update(received_at="2026-10-02T10:00:00+03:30"), "must match dossier.receipt_date"),
    (lambda x: x["documents"][0].update(status="approved"), "provided_unverified or verified"),
    (lambda x: x["documents"][0].update(verified_at="2026-10-08T10:00:00+03:30"), "cannot be after received_at"),
    (lambda x: x["documents"][0].update(verified_at="2026-09-30T10:00:00+03:30"), "cannot precede issued_at"),
    (lambda x: x["required_quality_metrics"].append(x["required_quality_metrics"][0]), "Duplicate required metric_id"),
    (lambda x: x["required_documents"].append(x["required_documents"][0]), "Duplicate required document_type"),
])
def test_invalid_intake_review_is_rejected(mutate, match):
    data = intake()
    mutate(data)
    with pytest.raises(IngredientIntakeError, match=match):
        build_lot_intake_review(dossier(), data)


def test_completed_inspection_requires_auditable_actor_and_timestamp():
    data = intake()
    data["physical_inspections"][0].pop("checked_by")
    with pytest.raises(IngredientIntakeError, match="checked_by"):
        build_lot_intake_review(dossier(), data)
