import copy

import pytest

from src.ingredient_disposition import IngredientDispositionError, build_lot_disposition


def dossier():
    return {
        "schema_version": 1,
        "ingredient_id": "corn",
        "lot_id": "CORN-LOT-01",
        "supplier": {"supplier_id": "SUP-01", "name": "Synthetic supplier"},
        "sample": {"sample_id": "CORN-SAMPLE-01"},
    }


def intake_report():
    return {
        "schema_version": 1,
        "receipt_id": "RECEIPT-01",
        "ingredient_id": "corn",
        "lot_id": "CORN-LOT-01",
        "received_at": "2026-12-01T10:00:00+03:30",
        "review_status": "complete_for_authorized_human_decision",
    }


def disposition():
    return {
        "schema_version": 1,
        "decision_id": "DECISION-01",
        "ingredient_id": "corn",
        "lot_id": "CORN-LOT-01",
        "sample_id": "CORN-SAMPLE-01",
        "receipt_id": "RECEIPT-01",
        "decision": "accepted_for_use",
        "decided_by": "Synthetic QA manager",
        "authority_role": "QA manager",
        "authorization_reference": "SYNTHETIC-AUTHORITY-MATRIX-01",
        "decided_at": "2026-12-01T12:00:00+03:30",
        "reason": "Synthetic test decision after documented review.",
        "evidence_references": [
            {"reference_type": "laboratory_report", "reference": "LAB-REPORT-01"},
            {"reference_type": "site_procedure", "reference": "SOP-RELEASE-01"},
        ],
    }


def test_acceptance_is_recorded_but_not_software_release_or_safety_certification():
    report = build_lot_disposition(dossier(), intake_report(), disposition())
    assert report["decision"] == "accepted_for_use"
    assert report["software_use_status"] == "human_accepted_for_use"
    assert report["authorization_status"] == "asserted_not_independently_verified"
    assert report["safety_status"] == "not_assessed"
    assert report["regulatory_compliance_status"] == "not_assessed"
    assert report["release_status"] == "not_authorized_by_software"
    assert len(report["evidence_references"]) == 2


@pytest.mark.parametrize("decision", ["rejected", "hold"])
def test_rejection_and_hold_are_valid_auditable_dispositions(decision):
    record = disposition()
    record["decision"] = decision
    report = build_lot_disposition(dossier(), intake_report(), record)
    assert report["decision"] == decision
    assert report["software_use_status"] == "blocked_by_human_disposition"


def test_acceptance_is_blocked_when_intake_review_is_on_hold():
    intake = intake_report()
    intake["review_status"] = "hold_for_human_review"
    with pytest.raises(IngredientDispositionError, match="requires a complete intake review"):
        build_lot_disposition(dossier(), intake, disposition())


@pytest.mark.parametrize("field,value", [
    ("ingredient_id", "soy"),
    ("lot_id", "OTHER-LOT"),
    ("sample_id", "OTHER-SAMPLE"),
    ("receipt_id", "OTHER-RECEIPT"),
])
def test_disposition_must_match_exact_lot_and_receipt(field, value):
    record = disposition()
    record[field] = value
    with pytest.raises(IngredientDispositionError, match=f"disposition.{field} does not match"):
        build_lot_disposition(dossier(), intake_report(), record)


@pytest.mark.parametrize("field,value,match", [
    ("decided_by", "", "decided_by"),
    ("authority_role", "", "authority_role"),
    ("authorization_reference", "", "authorization_reference"),
    ("reason", "", "reason"),
    ("decided_at", "2026-12-01T12:00:00", "timezone-aware"),
    ("decided_at", "2026-12-01T09:00:00+03:30", "cannot precede"),
    ("evidence_references", [], "non-empty list"),
    ("decision", "approved", "must be accepted_for_use"),
])
def test_invalid_disposition_fields_are_rejected(field, value, match):
    record = disposition()
    record[field] = value
    with pytest.raises(IngredientDispositionError, match=match):
        build_lot_disposition(dossier(), intake_report(), record)


def test_duplicate_evidence_references_are_rejected():
    record = disposition()
    record["evidence_references"].append(copy.deepcopy(record["evidence_references"][0]))
    with pytest.raises(IngredientDispositionError, match="duplicates an evidence reference"):
        build_lot_disposition(dossier(), intake_report(), record)

def test_decision_timestamp_cannot_precede_latest_recorded_receipt_evidence():
    intake = intake_report()
    intake["document_review"] = {
        "items": [{
            "status": "verified",
            "verified_at": "2026-12-01T13:00:00+03:30",
        }]
    }
    with pytest.raises(IngredientDispositionError, match="cannot precede the latest recorded"):
        build_lot_disposition(dossier(), intake, disposition())
