"""Tests for profile-aware intake evidence gap reporting."""
import json

import pytest

from src.profiled_intake_readiness import (
    ProfiledIntakeReadinessError,
    build_profiled_intake_readiness_report,
)


SOURCE = {
    "publisher": "Example source", "document_title": "Example", "edition": "1",
    "page_or_table": "1", "url": "https://example.org", "retrieved_date": "2026-12-24",
}


def request():
    worksheet = {
        "schema_version_target": 1,
        "ingredients": [{
            "ingredient_id": "corn", "name": "Corn",
            "samples": [{
                "sample_id": "S-1",
                "analysis_report": {"report_id": "R-1"},
                "nutrient_analyses": {
                    "crude_protein": {
                        "value": 85, "analysis_method": "Kjeldahl", "result_type": "measured",
                        "laboratory_report_id": "R-1", "unit": "g/kg", "basis": "as_fed",
                        "analytical_form": "crude", "digestibility_method": None,
                        "energy_system": None, "source": SOURCE,
                    }
                },
            }],
        }],
    }
    profile_request = {
        "profile_id": "broiler_ross_as_hatched_2_0_3_5kg",
        "phase_id": "starter",
        "phase_observation": {"age_days": 5},
        "requirements": [{
            "nutrient_id": "crude_protein", "profile_id": "broiler_ross_as_hatched_2_0_3_5kg",
            "phase_id": "starter", "min": 20, "max": None,
            "unit": "g/kg", "basis": "as_fed", "analytical_form": "crude",
            "digestibility_method": None, "energy_system": None,
            "measurement_basis": "diet_concentration",
            "source": SOURCE,
        }],
    }
    return {"intake_worksheet": worksheet, "profile_request": profile_request}


def test_exact_measured_report_link_is_covered():
    report = build_profiled_intake_readiness_report(**request())
    assert report["status"] == "complete_measured_coverage"
    assert report["summary"]["measured_covered"] == 1
    assert report["ingredients"][0]["samples"][0]["nutrients"][0]["status"] == "measured_covered"


def test_missing_nutrient_is_reported_without_mutating_worksheet():
    raw = request()
    raw["intake_worksheet"]["ingredients"][0]["samples"][0]["nutrient_analyses"] = {}
    before = json.dumps(raw, sort_keys=True)
    report = build_profiled_intake_readiness_report(**raw)
    assert report["status"] == "evidence_gaps"
    assert report["summary"]["missing"] == 1
    assert json.dumps(raw, sort_keys=True) == before


def test_predicted_result_does_not_cover_slot():
    raw = request()
    raw["intake_worksheet"]["ingredients"][0]["samples"][0]["nutrient_analyses"]["crude_protein"]["result_type"] = "predicted"
    report = build_profiled_intake_readiness_report(**raw)
    assert report["summary"]["predicted_or_calculated"] == 1
    assert report["summary"]["measured_covered"] == 0


def test_semantic_metadata_mismatch_is_not_converted():
    raw = request()
    raw["intake_worksheet"]["ingredients"][0]["samples"][0]["nutrient_analyses"]["crude_protein"]["basis"] = "dry_matter"
    report = build_profiled_intake_readiness_report(**raw)
    assert report["summary"]["metadata_mismatch"] == 1


def test_report_id_must_match_exact_sample_report():
    raw = request()
    raw["intake_worksheet"]["ingredients"][0]["samples"][0]["nutrient_analyses"]["crude_protein"]["laboratory_report_id"] = "R-OTHER"
    report = build_profiled_intake_readiness_report(**raw)
    assert report["summary"]["report_link_mismatch"] == 1



def test_invalid_numeric_or_provenance_record_does_not_cover_slot():
    raw = request()
    analysis = raw["intake_worksheet"]["ingredients"][0]["samples"][0]["nutrient_analyses"]["crude_protein"]
    analysis["value"] = None
    report = build_profiled_intake_readiness_report(**raw)
    assert report["summary"]["invalid_result"] == 1
    assert report["summary"]["measured_covered"] == 0

def test_duplicate_worksheet_ingredient_ids_rejected():
    raw = request()
    raw["intake_worksheet"]["ingredients"].append(raw["intake_worksheet"]["ingredients"][0])
    with pytest.raises(ProfiledIntakeReadinessError):
        build_profiled_intake_readiness_report(**raw)


def test_cli_writes_new_report_and_refuses_overwrite(tmp_path):
    from src.profiled_intake_readiness_cli import main
    source = tmp_path / "request.json"
    output = tmp_path / "report.json"
    source.write_text(json.dumps(request()), encoding="utf-8")
    assert main([str(source), "--output", str(output)]) == 0
    assert main([str(source), "--output", str(output)]) == 1
