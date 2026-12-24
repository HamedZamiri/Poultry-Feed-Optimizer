"""Tests for lot-level traceability dossier validation."""
import copy
import hashlib
import json
import pytest

from src.ingredient_lot import (
    IngredientLotError,
    validate_ingredient_lot_dossier,
    verify_laboratory_report_file,
)
from src.ingredient_lot_cli import main


def dossier():
    return {
        "schema_version": 1,
        "jurisdiction": "IR",
        "ingredient_id": "corn",
        "ingredient_class": "cereal_grain",
        "lot_id": "CORN-LOT-2026-001",
        "supplier": {"supplier_id": "SUP-01", "name": "Example supplier", "country": "IR"},
        "receipt_date": "2026-10-01",
        "sample": {
            "sample_id": "SAMPLE-001", "sampled_at": "2026-10-02",
            "sampling_method": "Composite sampling per documented plan",
            "sampler": "Quality technician",
            "sampling_plan_reference": "SOP-SAMPLING-01",
        },
        "laboratory_report": {
            "report_id": "LAB-001", "lab_name": "Example laboratory",
            "report_date": "2026-10-06", "report_reference": "Report page 1",
            "report_uri": "https://example.org/report.pdf",
            "accreditation": {"status": "claimed", "body": "Example accreditation body"},
        },
        "results": [{
            "metric_id": "aflatoxin_b1", "value": 2.5, "unit": "ug/kg",
            "analysis_method": "Validated LC-MS/MS method", "result_type": "measured",
            "tested_at": "2026-10-05", "report_id": "LAB-001",
            "sample_id": "SAMPLE-001", "basis": "as_received",
        }],
        "chain_of_custody": [
            {"event_type": "sampled", "occurred_at": "2026-10-02T09:00:00+03:30",
             "actor": "Quality technician", "location": "Supplier warehouse", "seal_id": "SEAL-01"},
            {"event_type": "received_by_lab", "occurred_at": "2026-10-03T11:30:00+03:30",
             "actor": "Lab intake", "location": "Example laboratory", "seal_id": "SEAL-01"},
        ],
    }


def test_valid_lot_dossier_preserves_traceability_and_never_certifies_safety():
    result = validate_ingredient_lot_dossier(dossier())
    assert result["lot_id"] == "CORN-LOT-2026-001"
    assert result["results"][0]["sample_id"] == "SAMPLE-001"
    assert result["results"][0]["basis"] == "as_received"
    assert result["review_status"] == "ready_for_human_review"
    assert result["safety_status"] == "not_assessed"
    assert any("not been independently verified" in warning for warning in result["warnings"])


@pytest.mark.parametrize("mutate,match", [
    (lambda x: x.update(schema_version=2), "schema_version 1"),
    (lambda x: x.update(jurisdiction="EU"), "must be IR"),
    (lambda x: x["laboratory_report"].update(report_date="2026-10-01"), "cannot precede sample"),
    (lambda x: x["results"][0].update(sample_id="OTHER"), "sample_id must match"),
    (lambda x: x["results"][0].update(report_id="OTHER"), "report_id must match"),
    (lambda x: x["results"][0].update(basis="as_fed"), "basis must be"),
    (lambda x: x["chain_of_custody"].reverse(), "chronological"),
    (lambda x: x["laboratory_report"]["accreditation"].update(status="verified"), "accreditation.status"),
])
def test_invalid_lot_dossier_is_rejected(mutate, match):
    data = dossier()
    mutate(data)
    with pytest.raises(IngredientLotError, match=match):
        validate_ingredient_lot_dossier(data)


def test_independent_accreditation_verification_requires_audit_fields():
    data = dossier()
    data["laboratory_report"]["accreditation"] = {"status": "independently_verified"}
    with pytest.raises(IngredientLotError, match="verified_by"):
        validate_ingredient_lot_dossier(data)
    data["laboratory_report"]["accreditation"].update({
        "verified_by": "Reviewer", "verification_reference": "Registry lookup",
        "verified_on": "2026-10-07",
    })
    result = validate_ingredient_lot_dossier(data)
    assert result["laboratory_report"]["accreditation"]["status"] == "independently_verified"


def test_empty_results_and_custody_are_warnings_not_passes():
    data = dossier()
    data["results"] = []
    data["chain_of_custody"] = []
    result = validate_ingredient_lot_dossier(data)
    assert result["safety_status"] == "not_assessed"
    assert any("not assessed for safety" in warning for warning in result["warnings"])
    assert any("No chain-of-custody" in warning for warning in result["warnings"])


def test_result_unit_and_ingredient_class_are_checked_against_registry():
    data = dossier()
    data["results"][0]["unit"] = "mg/kg"
    with pytest.raises(IngredientLotError, match="exactly 'ug/kg'"):
        validate_ingredient_lot_dossier(data)
    data = dossier()
    data["ingredient_class"] = "added_fat_oil"
    with pytest.raises(IngredientLotError, match="not registered"):
        validate_ingredient_lot_dossier(data)


def test_accreditation_claim_is_not_mistaken_for_verification():
    data = dossier()
    data["laboratory_report"]["accreditation"] = {"status": "claimed"}
    result = validate_ingredient_lot_dossier(data)
    assert result["laboratory_report"]["accreditation"]["status"] == "claimed"
    assert result["safety_status"] == "not_assessed"


def test_supplier_side_sampling_before_receipt_is_allowed():
    data = dossier()
    data["sample"]["sampled_at"] = "2026-09-30"
    data["laboratory_report"]["report_date"] = "2026-10-02"
    data["results"][0]["tested_at"] = "2026-10-01"
    result = validate_ingredient_lot_dossier(data)
    assert result["sample"]["sampled_at"] == "2026-09-30"
    assert result["receipt_date"] == "2026-10-01"



def test_lab_report_file_sha256_and_size_are_verified(tmp_path):
    report_file = tmp_path / "certificate.pdf"
    report_bytes = b"%PDF-1.7\\nverified report bytes\\n"
    report_file.write_bytes(report_bytes)
    data = dossier()
    data["laboratory_report"]["document_integrity"] = {
        "sha256": hashlib.sha256(report_bytes).hexdigest(),
        "byte_size": len(report_bytes),
        "original_filename": "certificate.pdf",
        "captured_at": "2026-10-07T10:00:00+03:30",
        "captured_by": "QA reviewer",
    }

    result = verify_laboratory_report_file(data, report_file)
    assert result["document_integrity_status"] == "sha256_and_size_match"
    assert result["document_integrity_verification"]["byte_size"] == len(report_bytes)
    assert result["document_integrity_verification"]["verification_scope"] == "byte_integrity_only_not_issuer_authentication"


def test_lab_report_file_tampering_is_rejected(tmp_path):
    report_file = tmp_path / "certificate.pdf"
    report_file.write_bytes(b"original report")
    data = dossier()
    data["laboratory_report"]["document_integrity"] = {
        "sha256": hashlib.sha256(b"original report").hexdigest(),
        "byte_size": len(b"original report"),
        "original_filename": "certificate.pdf",
        "captured_at": "2026-10-07T10:00:00+03:30",
        "captured_by": "QA reviewer",
    }
    report_file.write_bytes(b"modified report")
    with pytest.raises(IngredientLotError, match="SHA-256 mismatch"):
        verify_laboratory_report_file(data, report_file)


def test_lab_report_file_size_mismatch_is_rejected(tmp_path):
    report_file = tmp_path / "certificate.pdf"
    report_file.write_bytes(b"report")
    data = dossier()
    data["laboratory_report"]["document_integrity"] = {
        "sha256": hashlib.sha256(b"report").hexdigest(),
        "byte_size": 999,
        "original_filename": "certificate.pdf",
        "captured_at": "2026-10-07T10:00:00+03:30",
        "captured_by": "QA reviewer",
    }
    with pytest.raises(IngredientLotError, match="byte size mismatch"):
        verify_laboratory_report_file(data, report_file)


def test_lab_report_file_cannot_be_verified_without_recorded_digest(tmp_path):
    report_file = tmp_path / "certificate.pdf"
    report_file.write_bytes(b"report")
    with pytest.raises(IngredientLotError, match="document_integrity is not recorded"):
        verify_laboratory_report_file(dossier(), report_file)


def test_lab_report_integrity_metadata_requires_valid_digest_and_audit_fields():
    data = dossier()
    data["laboratory_report"]["document_integrity"] = {
        "sha256": "not-a-digest",
        "byte_size": 20,
        "original_filename": "certificate.pdf",
        "captured_at": "2026-10-07T10:00:00+03:30",
        "captured_by": "QA reviewer",
    }
    with pytest.raises(IngredientLotError, match="64-character hexadecimal"):
        validate_ingredient_lot_dossier(data)


def test_lot_cli_verifies_local_report_file(tmp_path):
    report_file = tmp_path / "certificate.pdf"
    report_bytes = b"real report bytes"
    report_file.write_bytes(report_bytes)
    data = dossier()
    data["laboratory_report"]["document_integrity"] = {
        "sha256": hashlib.sha256(report_bytes).hexdigest(),
        "byte_size": len(report_bytes),
        "original_filename": "certificate.pdf",
        "captured_at": "2026-10-07T10:00:00+03:30",
        "captured_by": "QA reviewer",
    }
    dossier_path = tmp_path / "dossier.json"
    output_path = tmp_path / "report.json"
    dossier_path.write_text(json.dumps(data), encoding="utf-8")
    assert main([
        str(dossier_path),
        "--report-file", str(report_file),
        "--output", str(output_path),
    ]) == 0
    report = json.loads(output_path.read_text(encoding="utf-8"))
    assert report["document_integrity_status"] == "sha256_and_size_match"
