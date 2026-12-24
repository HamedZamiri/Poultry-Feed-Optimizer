"""Tests for append-only laboratory transcription."""
from copy import deepcopy
import json

import pytest

from src.laboratory_transcription import (
    LaboratoryTranscriptionError,
    append_laboratory_transcription,
)


SOURCE = {
    "publisher": "Laboratory report", "document_title": "Certificate of analysis",
    "edition": "Original", "page_or_table": "1", "url": "https://example.org/report",
    "retrieved_date": "2026-12-24",
}


def catalogue():
    return {
        "schema_version": 1,
        "ingredients": [{
            "ingredient_id": "corn", "name": "Corn", "price_per_kg": 1.0,
            "price_currency": "IRR", "price_as_of": "2026-12-24",
            "price_source": {"provider": "Supplier", "reference": "quote-1", "retrieved_at": "2026-12-24"},
            "inclusion_bounds_kg": {"min": 0, "max": None},
            "samples": [{
                "sample_id": "sample-1", "sampled_at": "2026-12-20",
                "moisture_fraction": 0.12, "laboratory": "Lab A",
                "analysis_report": {
                    "report_id": "report-1", "analysis_date": "2026-12-22",
                    "report_reference": "certificate-1",
                },
                "nutrient_analyses": {
                    "crude_protein": {
                        "value": 85, "analysis_method": "Kjeldahl", "result_type": "measured",
                        "laboratory_report_id": "report-1", "unit": "g/kg", "basis": "as_fed",
                        "analytical_form": "crude", "digestibility_method": None,
                        "energy_system": None, "source": deepcopy(SOURCE),
                    }
                },
            }],
        }],
    }


def transcription():
    return {
        "transcription_id": "TX-001", "transcribed_by": "operator-1",
        "transcribed_at": "2026-12-24T10:00:00+03:30",
        "ingredient_id": "corn", "sample_id": "sample-1", "report_id": "report-1",
        "results": {
            "lysine_total": {
                "value": 2.8, "analysis_method": "Amino acid assay", "result_type": "measured",
                "laboratory_report_id": "report-1", "unit": "g/kg", "basis": "as_fed",
                "analytical_form": "total", "digestibility_method": None,
                "energy_system": None, "source": deepcopy(SOURCE),
            }
        },
    }


def test_appends_measured_result_and_returns_receipt():
    original = catalogue()
    receipt = append_laboratory_transcription(catalogue=original, transcription=transcription())
    sample = receipt["updated_catalogue"]["ingredients"][0]["samples"][0]
    assert sample["nutrient_analyses"]["lysine_total"]["value"] == 2.8
    assert receipt["appended_nutrient_ids"] == ["lysine_total"]
    assert receipt["integrity"]["algorithm"] == "sha256"
    assert len(receipt["integrity"]["input_catalogue_sha256"]) == 64
    assert len(receipt["integrity"]["transcription_sha256"]) == 64
    assert len(receipt["integrity"]["updated_catalogue_sha256"]) == 64
    assert receipt["integrity"]["input_catalogue_sha256"] != receipt["integrity"]["updated_catalogue_sha256"]
    assert "lysine_total" not in original["ingredients"][0]["samples"][0]["nutrient_analyses"]


def test_existing_nutrient_cannot_be_overwritten():
    raw = transcription()
    raw["results"] = {"crude_protein": raw["results"]["lysine_total"]}
    with pytest.raises(LaboratoryTranscriptionError, match="overwrite"):
        append_laboratory_transcription(catalogue=catalogue(), transcription=raw)


@pytest.mark.parametrize("field,value", [
    ("ingredient_id", "other"), ("sample_id", "other"), ("report_id", "other"),
])
def test_exact_target_identity_is_required(field, value):
    raw = transcription()
    raw[field] = value
    with pytest.raises(LaboratoryTranscriptionError):
        append_laboratory_transcription(catalogue=catalogue(), transcription=raw)


def test_predicted_result_is_not_accepted_as_lab_transcription():
    raw = transcription()
    raw["results"]["lysine_total"]["result_type"] = "predicted"
    with pytest.raises(LaboratoryTranscriptionError, match="measured"):
        append_laboratory_transcription(catalogue=catalogue(), transcription=raw)


def test_report_link_mismatch_is_rejected():
    raw = transcription()
    raw["results"]["lysine_total"]["laboratory_report_id"] = "wrong-report"
    with pytest.raises(LaboratoryTranscriptionError, match="laboratory_report_id"):
        append_laboratory_transcription(catalogue=catalogue(), transcription=raw)


def test_semantic_unit_mismatch_is_rejected():
    raw = transcription()
    raw["results"]["lysine_total"]["unit"] = "%"
    with pytest.raises(LaboratoryTranscriptionError, match="semantic validation"):
        append_laboratory_transcription(catalogue=catalogue(), transcription=raw)


def test_missing_provenance_is_rejected():
    raw = transcription()
    raw["results"]["lysine_total"]["source"] = {}
    with pytest.raises(LaboratoryTranscriptionError, match="provenance"):
        append_laboratory_transcription(catalogue=catalogue(), transcription=raw)


def test_non_finite_and_negative_values_are_rejected():
    for value in (float("nan"), float("inf"), -1, True):
        raw = transcription()
        raw["results"]["lysine_total"]["value"] = value
        with pytest.raises(LaboratoryTranscriptionError):
            append_laboratory_transcription(catalogue=catalogue(), transcription=raw)


def test_cli_writes_new_receipt_and_refuses_overwrite(tmp_path):
    from src.laboratory_transcription_cli import main
    cat = tmp_path / "catalogue.json"
    tx = tmp_path / "transcription.json"
    out = tmp_path / "receipt.json"
    cat.write_text(json.dumps(catalogue()), encoding="utf-8")
    tx.write_text(json.dumps(transcription()), encoding="utf-8")
    assert main([str(cat), str(tx), "--output", str(out)]) == 0
    saved = json.loads(out.read_text(encoding="utf-8"))
    assert saved["updated_catalogue"]["ingredients"][0]["samples"][0]["nutrient_analyses"]["lysine_total"]["value"] == 2.8
    assert main([str(cat), str(tx), "--output", str(out)]) == 1

    
def test_cli_rejects_duplicate_json_object_keys(tmp_path, capsys):
    from src.laboratory_transcription_cli import main
    cat = tmp_path / "catalogue.json"
    tx = tmp_path / "transcription.json"
    out = tmp_path / "receipt.json"
    cat.write_text('{"schema_version": 1, "schema_version": 1, "ingredients": []}', encoding="utf-8")
    tx.write_text(json.dumps(transcription()), encoding="utf-8")
    assert main([str(cat), str(tx), "--output", str(out)]) == 1
    assert "Duplicate JSON object key" in capsys.readouterr().err
    assert not out.exists()


def test_cli_rejects_nonstandard_json_numeric_constants(tmp_path, capsys):
    from src.laboratory_transcription_cli import main
    cat = tmp_path / "catalogue.json"
    tx = tmp_path / "transcription.json"
    out = tmp_path / "receipt.json"
    cat.write_text(json.dumps(catalogue()), encoding="utf-8")
    raw = json.dumps(transcription()).replace('"value": 2.8', '"value": NaN')
    tx.write_text(raw, encoding="utf-8")
    assert main([str(cat), str(tx), "--output", str(out)]) == 1
    assert "Non-standard JSON numeric constant" in capsys.readouterr().err
    assert not out.exists()


@pytest.mark.parametrize("target,field", [
    ("top", "transcribed_by_typo"),
    ("result", "analysis_methd"),
    ("source", "retrived_date"),
])
def test_unknown_fields_are_rejected_instead_of_silently_ignored(target, field):
    raw = transcription()
    if target == "top":
        raw[field] = "unexpected"
    elif target == "result":
        raw["results"]["lysine_total"][field] = "unexpected"
    else:
        raw["results"]["lysine_total"]["source"][field] = "unexpected"
    with pytest.raises(LaboratoryTranscriptionError, match="unsupported|fields mismatch"):
        append_laboratory_transcription(catalogue=catalogue(), transcription=raw)


def test_missing_nullable_semantic_field_is_rejected():
    raw = transcription()
    del raw["results"]["lysine_total"]["energy_system"]
    with pytest.raises(LaboratoryTranscriptionError, match="fields mismatch"):
        append_laboratory_transcription(catalogue=catalogue(), transcription=raw)


def test_canonical_input_fingerprints_ignore_json_key_order():
    import json
    from src.laboratory_transcription import _canonical_sha256
    left = {"a": 1, "b": {"x": 2, "y": 3}}
    right = json.loads(json.dumps(left, sort_keys=True))
    assert _canonical_sha256(left) == _canonical_sha256(right)


def test_receipt_fingerprints_change_when_transcription_value_changes():
    first = transcription()
    second = transcription()
    second["results"]["lysine_total"]["value"] = 2.9
    first_receipt = append_laboratory_transcription(catalogue=catalogue(), transcription=first)
    second_receipt = append_laboratory_transcription(catalogue=catalogue(), transcription=second)
    assert first_receipt["integrity"]["transcription_sha256"] != second_receipt["integrity"]["transcription_sha256"]
