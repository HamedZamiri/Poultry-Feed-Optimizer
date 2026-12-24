"""End-to-end tests for profile-aware feed formulation."""
import copy
import pytest

from src.formulation_pipeline import FormulationPipelineError, run_formulation_pipeline

SOURCE = {
    "publisher": "Example technical authority",
    "document_title": "Example poultry nutrition specification",
    "edition": "2026",
    "page_or_table": "Table 1",
    "url": "https://example.org/nutrition.pdf",
    "retrieved_date": "2026-12-21",
}


def requirement(profile_id, phase_id, *, daily=False, unit="g/kg", minimum=10.0):
    return {
        "nutrient_id": "lysine_sid",
        "profile_id": profile_id,
        "phase_id": phase_id,
        "measurement_basis": "daily_intake_per_bird" if daily else "diet_concentration",
        "unit": "mg/bird/day" if daily else unit,
        "basis": "per_bird_per_day" if daily else "as_fed",
        "analytical_form": "digestible",
        "digestibility_method": "SID",
        "energy_system": None,
        "min": 1000.0 if daily else minimum,
        "max": None,
        "source": copy.deepcopy(SOURCE),
    }


def analysis(value, unit="g/kg", laboratory_report_id=None):
    return {
        "value": value,
        "analysis_method": "Synthetic test method",
        "result_type": "measured",
        "laboratory_report_id": laboratory_report_id,
        "unit": unit,
        "basis": "as_fed",
        "analytical_form": "digestible",
        "digestibility_method": "SID",
        "energy_system": None,
        "source": copy.deepcopy(SOURCE),
    }


def ingredient(ingredient_id, name, price, value, unit="g/kg"):
    return {
        "ingredient_id": ingredient_id,
        "name": name,
        "ingredient_class": "cereal_grain",
        "price_per_kg": price,
        "price_currency": "USD",
        "price_as_of": "2026-12-01",
        "price_source": {
            "provider": "Example supplier",
            "reference": f"Quote-{ingredient_id}",
            "retrieved_at": "2026-12-02T10:00:00Z",
        },
        "inclusion_bounds_kg": {"min": 0, "max": 100},
        "samples": [{
            "sample_id": f"{ingredient_id}-sample-1",
            "sampled_at": "2026-11-01",
            "moisture_fraction": 0.12,
            "laboratory": "Example lab",
            "analysis_report": {
                "report_id": f"LAB-{ingredient_id}-001",
                "analysis_date": "2026-11-05",
                "report_reference": f"Synthetic report for {ingredient_id}",
                "report_uri": None,
            },
            "supplier": "Example supplier",
            "lot_id": f"LOT-{ingredient_id}",
            "nutrient_analyses": {"lysine_sid": analysis(value, unit, f"LAB-{ingredient_id}-001")},
        }],
    }


def catalogue(unit="g/kg", values=(5.0, 20.0)):
    return {
        "schema_version": 1,
        "ingredients": [
            ingredient("corn", "Corn", 1.0, values[0], unit),
            ingredient("soy", "Soybean Meal", 2.0, values[1], unit),
        ],
    }


def selection():
    return {"corn": "corn-sample-1", "soy": "soy-sample-1"}


def lot_dossier_for(catalog_data, ingredient_id):
    ingredient_record = next(
        item for item in catalog_data["ingredients"]
        if item["ingredient_id"] == ingredient_id
    )
    sample = ingredient_record["samples"][0]
    report = sample["analysis_report"]
    return {
        "schema_version": 1,
        "jurisdiction": "IR",
        "ingredient_id": ingredient_id,
        "ingredient_class": ingredient_record["ingredient_class"],
        "lot_id": sample["lot_id"],
        "supplier": {
            "supplier_id": f"SUP-{ingredient_id}",
            "name": sample["supplier"],
            "country": "IR",
        },
        "receipt_date": sample["sampled_at"],
        "sample": {
            "sample_id": sample["sample_id"],
            "sampled_at": sample["sampled_at"],
            "sampling_method": "Documented composite sampling",
            "sampler": "Synthetic test sampler",
            "sampling_plan_reference": "TEST-SAMPLING-SOP",
        },
        "laboratory_report": {
            "report_id": report["report_id"],
            "lab_name": sample["laboratory"],
            "report_date": report["analysis_date"],
            "report_reference": report["report_reference"],
            "report_uri": report["report_uri"],
            "accreditation": {"status": "not_provided"},
        },
        "results": [],
        "chain_of_custody": [],
    }


def test_broiler_pipeline_runs_optimizer_qc_and_all_manufacturing_stages():
    profile_id = "broiler_ross_as_hatched_2_0_3_5kg"
    report = run_formulation_pipeline(
        profile_id=profile_id,
        phase_id="starter",
        phase_observation={"age_days": 5},
        requirements=[requirement(profile_id, "starter")],
        ingredient_catalog=catalogue(),
        sample_selection=selection(),
        batch_weight_kg=100,
    )
    assert report["status"] == "success"
    assert report["nutrient_coverage"]["status"] == "complete_measured_coverage"
    assert report["nutrient_coverage"]["summary"]["total_required_evidence_slots"] == 2
    assert report["profile"]["species"] == "broiler"
    assert report["phase"]["phase_id"] == "starter"
    assert report["quality_control"]["passed"] is True
    assert len(report["manufacturing"]) == 9
    assert report["selected_ingredient_samples"]["corn"]["sample_id"] == "corn-sample-1"
    assert report["selected_ingredient_samples"]["corn"]["quality_indicators"] == []
    assert any("not evidence that the lot is safe" in warning for warning in report["selected_ingredient_samples"]["corn"]["quality_indicator_warnings"])
    assert report["regulatory_compliance"]["jurisdiction"] == "IR"
    assert report["regulatory_compliance"]["ingredient_results"]["corn"]["overall_status"] == "not_assessed"
    assert report["nutrients"]["lysine_sid"] == pytest.approx(10.0)
    assert report["formulation_analysis"]["nutrients"]["lysine_sid"]["achieved"] == pytest.approx(10.0)
    assert report["formulation_analysis"]["nutrients"]["lysine_sid"]["status"] == "within_constraints"
    assert sum(report["quantities_kg"].values()) == pytest.approx(100.0)


def lot_intake_record_for(catalog_data, ingredient_id):
    dossier = lot_dossier_for(catalog_data, ingredient_id)
    sample_id = dossier["sample"]["sample_id"]
    sampled_at = dossier["sample"]["sampled_at"]
    report = dossier["laboratory_report"]
    dossier["results"] = [{
        "metric_id": "aflatoxin_b1",
        "value": 2.5,
        "unit": "ug/kg",
        "analysis_method": "Validated LC-MS/MS method",
        "result_type": "measured",
        "tested_at": sampled_at,
        "report_id": report["report_id"],
        "sample_id": sample_id,
        "basis": "as_received",
    }]
    dossier["chain_of_custody"] = [
        {
            "event_type": "sampled",
            "occurred_at": f"{sampled_at}T09:00:00+03:30",
            "actor": "Synthetic QA sampler",
            "location": "Synthetic supplier warehouse",
            "seal_id": f"SEAL-{ingredient_id}",
        },
        {
            "event_type": "received_by_lab",
            "occurred_at": f"{sampled_at}T11:00:00+03:30",
            "actor": "Synthetic lab intake",
            "location": "Synthetic laboratory",
            "seal_id": f"SEAL-{ingredient_id}",
        },
    ]
    dossier["laboratory_report"]["accreditation"] = {
        "status": "independently_verified",
        "verified_by": "Synthetic test reviewer",
        "verification_reference": "Synthetic registry check",
        "verified_on": "2026-11-06",
    }
    intake_review = {
        "schema_version": 1,
        "receipt_id": f"RECEIPT-{ingredient_id}",
        "received_at": f"{dossier['receipt_date']}T10:00:00+03:30",
        "reviewer": "Synthetic intake reviewer",
        "required_documents": [],
        "documents": [],
        "required_quality_metrics": [{
            "metric_id": "aflatoxin_b1",
            "requirement_reference": "SYNTHETIC-TEST-CHECKLIST",
        }],
        "physical_inspections": [{
            "check_id": "packaging_integrity",
            "requirement_reference": "SYNTHETIC-TEST-CHECKLIST",
            "result": "pass",
            "checked_by": "Synthetic intake reviewer",
            "checked_at": f"{dossier['receipt_date']}T09:00:00+03:30",
        }],
    }
    return {"dossier": dossier, "intake_review": intake_review}




def add_synthetic_human_acceptance(record):
    dossier = record["dossier"]
    received_at = record["intake_review"]["received_at"]
    from datetime import datetime, timedelta
    received = datetime.fromisoformat(received_at)
    decided_at = (received + timedelta(hours=2)).isoformat()
    record["disposition"] = {
        "schema_version": 1,
        "decision_id": f"DECISION-{dossier['ingredient_id']}",
        "ingredient_id": dossier["ingredient_id"],
        "lot_id": dossier["lot_id"],
        "sample_id": dossier["sample"]["sample_id"],
        "receipt_id": record["intake_review"]["receipt_id"],
        "decision": "accepted_for_use",
        "decided_by": "Synthetic QA manager",
        "authority_role": "QA manager",
        "authorization_reference": "SYNTHETIC-AUTHORITY-MATRIX",
        "decided_at": decided_at,
        "reason": "Synthetic test acceptance after review.",
        "evidence_references": [
            {"reference_type": "laboratory_report", "reference": dossier["laboratory_report"]["report_id"]},
            {"reference_type": "site_procedure", "reference": "SYNTHETIC-RELEASE-SOP"},
        ],
    }
    return record


def test_pipeline_requires_human_acceptance_when_disposition_gate_enabled():
    profile_id = "broiler_ross_as_hatched_2_0_3_5kg"
    catalog_data = catalogue()
    intake_records = [
        add_synthetic_human_acceptance(lot_intake_record_for(catalog_data, "corn")),
        add_synthetic_human_acceptance(lot_intake_record_for(catalog_data, "soy")),
    ]
    report = run_formulation_pipeline(
        profile_id=profile_id,
        phase_id="starter",
        phase_observation={"age_days": 5},
        requirements=[requirement(profile_id, "starter")],
        ingredient_catalog=catalog_data,
        sample_selection=selection(),
        batch_weight_kg=100,
        lot_intake_reviews=intake_records,
        require_lot_intake_reviews=True,
        require_lot_dispositions=True,
    )
    assert report["status"] == "success"
    assert report["lot_traceability"]["status"] == "all_selected_samples_linked_intake_complete_and_human_accepted"
    assert all(
        item["human_disposition"]["decision"] == "accepted_for_use"
        for item in report["lot_traceability"]["links"]
    )
    assert all(
        item["human_disposition"]["release_status"] == "not_authorized_by_software"
        for item in report["lot_traceability"]["links"]
    )


@pytest.mark.parametrize("decision", ["rejected", "hold"])
def test_pipeline_blocks_non_acceptance_human_disposition(decision):
    profile_id = "broiler_ross_as_hatched_2_0_3_5kg"
    catalog_data = catalogue()
    intake_records = [
        add_synthetic_human_acceptance(lot_intake_record_for(catalog_data, "corn")),
        add_synthetic_human_acceptance(lot_intake_record_for(catalog_data, "soy")),
    ]
    intake_records[1]["disposition"]["decision"] = decision
    with pytest.raises(FormulationPipelineError, match="blocked formulation"):
        run_formulation_pipeline(
            profile_id=profile_id,
            phase_id="starter",
            phase_observation={"age_days": 5},
            requirements=[requirement(profile_id, "starter")],
            ingredient_catalog=catalog_data,
            sample_selection=selection(),
            batch_weight_kg=100,
            lot_intake_reviews=intake_records,
            require_lot_intake_reviews=True,
            require_lot_dispositions=True,
        )


def test_pipeline_requires_disposition_record_for_each_selected_sample():
    profile_id = "broiler_ross_as_hatched_2_0_3_5kg"
    catalog_data = catalogue()
    intake_records = [
        add_synthetic_human_acceptance(lot_intake_record_for(catalog_data, "corn")),
        lot_intake_record_for(catalog_data, "soy"),
    ]
    with pytest.raises(FormulationPipelineError, match="disposition is required"):
        run_formulation_pipeline(
            profile_id=profile_id,
            phase_id="starter",
            phase_observation={"age_days": 5},
            requirements=[requirement(profile_id, "starter")],
            ingredient_catalog=catalog_data,
            sample_selection=selection(),
            batch_weight_kg=100,
            lot_intake_reviews=intake_records,
            require_lot_intake_reviews=True,
            require_lot_dispositions=True,
        )


def test_disposition_gate_requires_intake_gate():
    profile_id = "broiler_ross_as_hatched_2_0_3_5kg"
    with pytest.raises(FormulationPipelineError, match="requires require_lot_intake_reviews"):
        run_formulation_pipeline(
            profile_id=profile_id,
            phase_id="starter",
            phase_observation={"age_days": 5},
            requirements=[requirement(profile_id, "starter")],
            ingredient_catalog=catalogue(),
            sample_selection=selection(),
            batch_weight_kg=100,
            require_lot_dispositions=True,
        )


def test_pipeline_requires_complete_intake_reviews_for_every_selected_sample():
    profile_id = "broiler_ross_as_hatched_2_0_3_5kg"
    catalog_data = catalogue()
    intake_records = [
        lot_intake_record_for(catalog_data, "corn"),
        lot_intake_record_for(catalog_data, "soy"),
    ]
    report = run_formulation_pipeline(
        profile_id=profile_id,
        phase_id="starter",
        phase_observation={"age_days": 5},
        requirements=[requirement(profile_id, "starter")],
        ingredient_catalog=catalog_data,
        sample_selection=selection(),
        batch_weight_kg=100,
        lot_intake_reviews=intake_records,
        require_lot_intake_reviews=True,
    )
    assert report["status"] == "success"
    assert report["lot_traceability"]["status"] == "all_selected_samples_linked_and_intake_complete"
    assert report["lot_traceability"]["linked_selected_sample_count"] == 2
    assert report["lot_traceability"]["human_disposition_required"] is True
    assert report["lot_traceability"]["release_status"] == "not_authorized_by_software"
    assert all(
        item["intake_review"]["review_status"] == "complete_for_authorized_human_decision"
        for item in report["lot_traceability"]["links"]
    )
    assert all(item["safety_status"] == "not_assessed" for item in report["lot_traceability"]["links"])


def test_pipeline_blocks_selected_sample_with_intake_hold():
    profile_id = "broiler_ross_as_hatched_2_0_3_5kg"
    catalog_data = catalogue()
    intake_records = [
        lot_intake_record_for(catalog_data, "corn"),
        lot_intake_record_for(catalog_data, "soy"),
    ]
    intake_records[1]["intake_review"]["required_documents"] = [{
        "document_type": "delivery_note",
        "requirement_reference": "SYNTHETIC-REQUIRED-DOCUMENT",
    }]
    with pytest.raises(FormulationPipelineError, match="on hold for human review"):
        run_formulation_pipeline(
            profile_id=profile_id,
            phase_id="starter",
            phase_observation={"age_days": 5},
            requirements=[requirement(profile_id, "starter")],
            ingredient_catalog=catalog_data,
            sample_selection=selection(),
            batch_weight_kg=100,
            lot_intake_reviews=intake_records,
            require_lot_intake_reviews=True,
        )


def test_pipeline_blocks_empty_unconfigured_intake_checklist():
    profile_id = "broiler_ross_as_hatched_2_0_3_5kg"
    catalog_data = catalogue()
    intake_records = [
        lot_intake_record_for(catalog_data, "corn"),
        lot_intake_record_for(catalog_data, "soy"),
    ]
    intake_records[0]["intake_review"]["required_quality_metrics"] = []
    intake_records[0]["intake_review"]["physical_inspections"] = []
    with pytest.raises(FormulationPipelineError, match="on hold for human review"):
        run_formulation_pipeline(
            profile_id=profile_id,
            phase_id="starter",
            phase_observation={"age_days": 5},
            requirements=[requirement(profile_id, "starter")],
            ingredient_catalog=catalog_data,
            sample_selection=selection(),
            batch_weight_kg=100,
            lot_intake_reviews=intake_records,
            require_lot_intake_reviews=True,
        )


def test_pipeline_blocks_if_any_selected_sample_has_no_intake_review():
    profile_id = "broiler_ross_as_hatched_2_0_3_5kg"
    catalog_data = catalogue()
    intake_records = [lot_intake_record_for(catalog_data, "corn")]
    with pytest.raises(FormulationPipelineError, match="lack matching intake reviews"):
        run_formulation_pipeline(
            profile_id=profile_id,
            phase_id="starter",
            phase_observation={"age_days": 5},
            requirements=[requirement(profile_id, "starter")],
            ingredient_catalog=catalog_data,
            sample_selection=selection(),
            batch_weight_kg=100,
            lot_intake_reviews=intake_records,
            require_lot_intake_reviews=True,
        )


def test_pipeline_rejects_separate_dossiers_when_intake_records_are_required():
    profile_id = "broiler_ross_as_hatched_2_0_3_5kg"
    with pytest.raises(FormulationPipelineError, match="Do not pass lot_dossiers"):
        run_formulation_pipeline(
            profile_id=profile_id,
            phase_id="starter",
            phase_observation={"age_days": 5},
            requirements=[requirement(profile_id, "starter")],
            ingredient_catalog=catalogue(),
            sample_selection=selection(),
            batch_weight_kg=100,
            lot_dossiers=[],
            require_lot_intake_reviews=True,
        )


def test_pipeline_rejects_conflicting_lot_gate_flags():
    profile_id = "broiler_ross_as_hatched_2_0_3_5kg"
    with pytest.raises(FormulationPipelineError, match="without require_lot_dossiers"):
        run_formulation_pipeline(
            profile_id=profile_id,
            phase_id="starter",
            phase_observation={"age_days": 5},
            requirements=[requirement(profile_id, "starter")],
            ingredient_catalog=catalogue(),
            sample_selection=selection(),
            batch_weight_kg=100,
            lot_dossiers=[],
            require_lot_dossiers=True,
            require_lot_intake_reviews=True,
        )


def test_pipeline_reports_lot_gate_disabled_by_default():
    profile_id = "broiler_ross_as_hatched_2_0_3_5kg"
    report = run_formulation_pipeline(
        profile_id=profile_id,
        phase_id="starter",
        phase_observation={"age_days": 5},
        requirements=[requirement(profile_id, "starter")],
        ingredient_catalog=catalogue(),
        sample_selection=selection(),
        batch_weight_kg=100,
    )
    assert report["lot_traceability"]["enabled"] is False
    assert report["lot_traceability"]["status"] == "not_required"


def test_pipeline_requires_boolean_lot_gate_flag():
    profile_id = "broiler_ross_as_hatched_2_0_3_5kg"
    with pytest.raises(FormulationPipelineError, match="must be a boolean"):
        run_formulation_pipeline(
            profile_id=profile_id,
            phase_id="starter",
            phase_observation={"age_days": 5},
            requirements=[requirement(profile_id, "starter")],
            ingredient_catalog=catalogue(),
            sample_selection=selection(),
            batch_weight_kg=100,
            require_lot_dossiers="false",
        )


def test_pipeline_requires_dossiers_when_lot_gate_is_enabled():
    profile_id = "broiler_ross_as_hatched_2_0_3_5kg"
    with pytest.raises(FormulationPipelineError, match="non-empty lot_dossiers"):
        run_formulation_pipeline(
            profile_id=profile_id,
            phase_id="starter",
            phase_observation={"age_days": 5},
            requirements=[requirement(profile_id, "starter")],
            ingredient_catalog=catalogue(),
            sample_selection=selection(),
            batch_weight_kg=100,
            require_lot_dossiers=True,
        )


def test_pipeline_blocks_optimization_until_every_selected_sample_has_a_dossier():
    profile_id = "broiler_ross_as_hatched_2_0_3_5kg"
    catalog_data = catalogue()
    dossiers = [lot_dossier_for(catalog_data, "corn")]
    with pytest.raises(FormulationPipelineError, match="selected samples lack matching dossiers"):
        run_formulation_pipeline(
            profile_id=profile_id,
            phase_id="starter",
            phase_observation={"age_days": 5},
            requirements=[requirement(profile_id, "starter")],
            ingredient_catalog=catalog_data,
            sample_selection=selection(),
            batch_weight_kg=100,
            lot_dossiers=dossiers,
            require_lot_dossiers=True,
        )


def test_pipeline_runs_with_all_selected_samples_linked_to_dossiers():
    profile_id = "broiler_ross_as_hatched_2_0_3_5kg"
    catalog_data = catalogue()
    dossiers = [
        lot_dossier_for(catalog_data, "corn"),
        lot_dossier_for(catalog_data, "soy"),
    ]
    report = run_formulation_pipeline(
        profile_id=profile_id,
        phase_id="starter",
        phase_observation={"age_days": 5},
        requirements=[requirement(profile_id, "starter")],
        ingredient_catalog=catalog_data,
        sample_selection=selection(),
        batch_weight_kg=100,
        lot_dossiers=dossiers,
        require_lot_dossiers=True,
    )
    assert report["status"] == "success"
    assert report["lot_traceability"]["enabled"] is True
    assert report["lot_traceability"]["status"] == "all_selected_samples_linked"
    assert report["lot_traceability"]["linked_selected_sample_count"] == 2
    assert {item["ingredient_id"] for item in report["lot_traceability"]["links"]} == {"corn", "soy"}
    assert all(item["safety_status"] == "not_assessed" for item in report["lot_traceability"]["links"])


def test_pipeline_rejects_lot_mismatch_before_optimization():
    profile_id = "broiler_ross_as_hatched_2_0_3_5kg"
    catalog_data = catalogue()
    dossiers = [
        lot_dossier_for(catalog_data, "corn"),
        lot_dossier_for(catalog_data, "soy"),
    ]
    dossiers[0]["lot_id"] = "UNRELATED-LOT"
    with pytest.raises(FormulationPipelineError, match="lot_id does not match"):
        run_formulation_pipeline(
            profile_id=profile_id,
            phase_id="starter",
            phase_observation={"age_days": 5},
            requirements=[requirement(profile_id, "starter")],
            ingredient_catalog=catalog_data,
            sample_selection=selection(),
            batch_weight_kg=100,
            lot_dossiers=dossiers,
            require_lot_dossiers=True,
        )


def test_layer_daily_intake_requires_explicit_feed_intake():
    profile_id = "layer_hyline_brown_conventional_2025"
    with pytest.raises(FormulationPipelineError, match="explicit feed_intake"):
        run_formulation_pipeline(
            profile_id=profile_id,
            phase_id="layer_3",
            phase_observation={"hen_day_production_pct": 90},
            requirements=[requirement(profile_id, "layer_3", daily=True)],
            ingredient_catalog=catalogue("mg/kg", (5000, 20000)),
            sample_selection=selection(),
            batch_weight_kg=100,
        )


def test_layer_daily_intake_is_converted_using_explicit_feed_intake():
    profile_id = "layer_hyline_brown_conventional_2025"
    report = run_formulation_pipeline(
        profile_id=profile_id,
        phase_id="layer_3",
        phase_observation={"hen_day_production_pct": 90},
        requirements=[requirement(profile_id, "layer_3", daily=True)],
        ingredient_catalog=catalogue("mg/kg", (5000, 20000)),
        sample_selection=selection(),
        batch_weight_kg=100,
        feed_intake={"value": 100, "unit": "g/bird/day", "basis": "as_fed"},
    )
    assert report["status"] == "success"
    assert report["profile"]["species"] == "layer"
    assert report["requirements"][0]["measurement_basis"] == "diet_concentration"
    assert report["requirements"][0]["unit"] == "mg/kg"
    assert report["requirements"][0]["conversion"]["feed_intake_kg_per_bird_day"] == pytest.approx(0.1)
    assert report["nutrients"]["lysine_sid"] == pytest.approx(10000.0)


def test_pipeline_rejects_observation_outside_selected_phase():
    profile_id = "broiler_ross_as_hatched_2_0_3_5kg"
    with pytest.raises(FormulationPipelineError, match="age_days"):
        run_formulation_pipeline(
            profile_id=profile_id,
            phase_id="starter",
            phase_observation={"age_days": 20},
            requirements=[requirement(profile_id, "starter")],
            ingredient_catalog=catalogue(),
            sample_selection=selection(),
            batch_weight_kg=100,
        )


def test_source_backed_layer_pipeline_requires_age_for_calcium_and_phosphorus():
    with pytest.raises(FormulationPipelineError, match="age_weeks"):
        run_formulation_pipeline(
            profile_id="layer_hyline_brown_conventional_2025",
            phase_id="layer_3",
            phase_observation={"hen_day_production_pct": 90, "peak_hen_day_production_pct": 98},
            ingredient_catalog={},
            sample_selection={},
            batch_weight_kg=100,
            feed_intake={"value": 110, "unit": "g/bird/day", "basis": "as_fed"},
        )


def test_source_backed_broiler_pipeline_requires_explicit_basis_confirmation():
    with pytest.raises(FormulationPipelineError, match="basis is provisional"):
        run_formulation_pipeline(
            profile_id="broiler_ross_as_hatched_2_0_3_5kg",
            phase_id="starter",
            phase_observation={"age_days": 5},
            ingredient_catalog={},
            sample_selection={},
            batch_weight_kg=100,
        )


def _source_backed_catalog(profile_id, phase_id, *, age_weeks=None, allow_provisional=False, feed_intake=None):
    from src.reference_requirements import (
        get_age_based_reference_requirements,
        get_reference_requirements,
    )
    from src.nutrient_requirements import convert_daily_intake_to_concentration

    requirements = get_reference_requirements(
        profile_id, phase_id, allow_provisional_basis=allow_provisional
    )
    if age_weeks is not None:
        requirements += get_age_based_reference_requirements(profile_id, phase_id, age_weeks)
    normalized = []
    for item in requirements:
        if item["measurement_basis"] == "daily_intake_per_bird":
            item = convert_daily_intake_to_concentration(
                item,
                feed_intake_value=feed_intake["value"],
                feed_intake_unit=feed_intake["unit"],
                feed_intake_basis=feed_intake["basis"],
            )
        normalized.append(item)

    nutrient_analyses = {}
    for item in normalized:
        low, high = item["min"], item["max"]
        value = (low + high) / 2 if low is not None and high is not None else (
            low if low is not None else high
        )
        nutrient_analyses[item["nutrient_id"]] = {
            "value": value,
            "analysis_method": "Synthetic test method",
            "result_type": "measured",
            "unit": item["unit"],
            "basis": item["basis"],
            "analytical_form": item["analytical_form"],
            "digestibility_method": item.get("digestibility_method"),
            "energy_system": item.get("energy_system"),
            "source": copy.deepcopy(item["source"]),
        }

    ingredients = []
    selection = {}
    for ingredient_id, name, price in (("feed_a", "Synthetic Feed A", 1.0), ("feed_b", "Synthetic Feed B", 1.2)):
        sample_id = f"{ingredient_id}-sample"
        report_id = f"SYNTHETIC-{ingredient_id}-001"
        linked_analyses = copy.deepcopy(nutrient_analyses)
        for analysis_record in linked_analyses.values():
            if analysis_record.get("result_type") == "measured":
                analysis_record["laboratory_report_id"] = report_id
        ingredients.append({
            "ingredient_id": ingredient_id,
            "name": name,
            "price_per_kg": price,
            "price_currency": "USD",
            "price_as_of": "2026-12-01",
            "price_source": {
                "provider": "Synthetic test supplier",
                "reference": f"Quote-{ingredient_id}",
                "retrieved_at": "2026-12-02T10:00:00Z",
            },
            "inclusion_bounds_kg": {"min": 0, "max": 100},
            "samples": [{
                "sample_id": sample_id,
                "sampled_at": "2026-11-01",
                "moisture_fraction": 0.12,
                "laboratory": "Synthetic test laboratory",
                "analysis_report": {
                    "report_id": report_id,
                    "analysis_date": "2026-11-05",
                    "report_reference": f"Synthetic test report for {ingredient_id}",
                    "report_uri": None,
                },
                "supplier": "Synthetic test supplier",
                "lot_id": f"LOT-{ingredient_id}",
                "nutrient_analyses": linked_analyses,
            }],
        })
        selection[ingredient_id] = sample_id
    return {"schema_version": 1, "ingredients": ingredients}, selection


def test_source_backed_ross_profile_runs_when_basis_is_explicitly_acknowledged():
    profile_id = "broiler_ross_as_hatched_2_0_3_5kg"
    catalog, samples = _source_backed_catalog(
        profile_id, "starter", allow_provisional=True
    )
    report = run_formulation_pipeline(
        profile_id=profile_id,
        phase_id="starter",
        phase_observation={"age_days": 5},
        ingredient_catalog=catalog,
        sample_selection=samples,
        batch_weight_kg=100,
        allow_provisional_reference_basis=True,
    )
    assert report["status"] == "success"
    assert report["profile"]["species"] == "broiler"
    assert report["quality_control"]["passed"] is True
    assert len(report["manufacturing"]) == 9
    assert len(report["requirements"]) == 18


def test_source_backed_hyline_layer_profile_runs_with_explicit_intake_and_age():
    profile_id = "layer_hyline_brown_conventional_2025"
    feed_intake = {"value": 100, "unit": "g/bird/day", "basis": "as_fed"}
    catalog, samples = _source_backed_catalog(
        profile_id, "layer_3", age_weeks=40, feed_intake=feed_intake
    )
    report = run_formulation_pipeline(
        profile_id=profile_id,
        phase_id="layer_3",
        phase_observation={
            "hen_day_production_pct": 90,
            "peak_hen_day_production_pct": 98,
            "age_weeks": 40,
        },
        ingredient_catalog=catalog,
        sample_selection=samples,
        batch_weight_kg=100,
        feed_intake=feed_intake,
    )
    assert report["status"] == "success"
    assert report["profile"]["species"] == "layer"
    assert report["quality_control"]["passed"] is True
    assert len(report["manufacturing"]) == 9
    assert len(report["requirements"]) == 16
    assert any(item["nutrient_id"] == "calcium_total" for item in report["requirements"])
    assert any(item["nutrient_id"] == "phosphorus_digestible" for item in report["requirements"])


def test_source_backed_hyline_rearing_profile_runs_with_explicit_basis_acknowledgement():
    profile_id = "layer_hyline_brown_conventional_2025"
    catalog, samples = _source_backed_catalog(
        profile_id, "starter_1", allow_provisional=True
    )
    report = run_formulation_pipeline(
        profile_id=profile_id,
        phase_id="starter_1",
        phase_observation={"body_weight_g": 190},
        ingredient_catalog=catalog,
        sample_selection=samples,
        batch_weight_kg=100,
        allow_provisional_reference_basis=True,
    )
    assert report["status"] == "success"
    assert report["profile"]["species"] == "layer"
    assert len(report["requirements"]) == 16
    assert report["quality_control"]["passed"] is True
    assert len(report["manufacturing"]) == 9


def inventory_ledger_for(catalog_data, decisions=("accepted_for_use", "accepted_for_use"), quantities=(1, 1000)):
    records = [
        add_synthetic_human_acceptance(lot_intake_record_for(catalog_data, ingredient_id))
        for ingredient_id in ("corn", "soy")
    ]
    for record, decision in zip(records, decisions):
        record["disposition"]["decision"] = decision
    events = []
    for record, quantity in zip(records, quantities):
        dossier = record["dossier"]
        ingredient_id = dossier["ingredient_id"]
        events.append({
            "event_id": f"RECEIPT-EVENT-{ingredient_id}",
            "event_type": "receipt",
            "occurred_at": f"{dossier['receipt_date']}T10:00:00+03:30",
            "actor": "Synthetic warehouse operator",
            "ingredient_id": ingredient_id,
            "lot_id": dossier["lot_id"],
            "receipt_id": record["intake_review"]["receipt_id"],
            "supplier_id": dossier["supplier"]["supplier_id"],
            "quantity_kg": quantity,
            "location": "Synthetic silo",
            "expiry_date": "2027-03-31",
        })
    for record in records:
        dossier = record["dossier"]
        ingredient_id = dossier["ingredient_id"]
        events.append({
            "event_id": f"DISPOSITION-EVENT-{ingredient_id}",
            "event_type": "disposition",
            "occurred_at": f"{dossier['receipt_date']}T12:01:00+03:30",
            "actor": "Synthetic QA manager",
            "ingredient_id": ingredient_id,
            "lot_id": dossier["lot_id"],
            "dossier": dossier,
            "intake_review": record["intake_review"],
            "disposition": record["disposition"],
        })
    return {"schema_version": 1, "events": events}


def test_inventory_gate_caps_optimizer_to_selected_lot_book_stock():
    profile_id = "broiler_ross_as_hatched_2_0_3_5kg"
    catalog_data = catalogue()
    report = run_formulation_pipeline(
        profile_id=profile_id,
        phase_id="starter",
        phase_observation={"age_days": 5},
        requirements=[requirement(profile_id, "starter")],
        ingredient_catalog=catalog_data,
        sample_selection=selection(),
        batch_weight_kg=100,
        inventory_ledger=inventory_ledger_for(catalog_data, quantities=(1, 1000)),
        inventory_as_of_date="2026-12-01",
        require_inventory_availability=True,
    )
    assert report["status"] == "success"
    assert report["inventory_control"]["status"] == "selected_samples_have_available_human_accepted_stock"
    assert report["inventory_control"]["ingredient_stock_caps_kg"]["corn"] == 1
    assert report["quantities_kg"]["Corn"] <= 1
    assert report["inventory_control"]["lots"][0]["sample_id"] == "corn-sample-1"


def test_inventory_disposition_must_use_the_same_catalogue_linked_lab_evidence():
    profile_id = "broiler_ross_as_hatched_2_0_3_5kg"
    catalog_data = catalogue()
    intake_records = [
        add_synthetic_human_acceptance(lot_intake_record_for(catalog_data, ingredient_id))
        for ingredient_id in ("corn", "soy")
    ]
    ledger = inventory_ledger_for(catalog_data)
    corn_disposition = next(
        event for event in ledger["events"]
        if event["event_type"] == "disposition" and event["ingredient_id"] == "corn"
    )
    corn_disposition["dossier"]["laboratory_report"]["report_id"] = "DIFFERENT-LAB-REPORT"
    for result in corn_disposition["dossier"]["results"]:
        result["report_id"] = "DIFFERENT-LAB-REPORT"

    with pytest.raises(FormulationPipelineError, match="could not be rebound"):
        run_formulation_pipeline(
            profile_id=profile_id,
            phase_id="starter",
            phase_observation={"age_days": 5},
            requirements=[requirement(profile_id, "starter")],
            ingredient_catalog=catalog_data,
            sample_selection=selection(),
            batch_weight_kg=100,
            lot_intake_reviews=intake_records,
            require_lot_intake_reviews=True,
            require_lot_dispositions=True,
            inventory_ledger=ledger,
            inventory_as_of_date="2026-12-01",
            require_inventory_availability=True,
        )


def test_inventory_disposition_must_match_the_selected_human_decision():
    profile_id = "broiler_ross_as_hatched_2_0_3_5kg"
    catalog_data = catalogue()
    intake_records = [
        add_synthetic_human_acceptance(lot_intake_record_for(catalog_data, ingredient_id))
        for ingredient_id in ("corn", "soy")
    ]
    ledger = inventory_ledger_for(catalog_data)
    corn_disposition = next(
        event for event in ledger["events"]
        if event["event_type"] == "disposition" and event["ingredient_id"] == "corn"
    )
    corn_disposition["disposition"]["decision_id"] = "A-DIFFERENT-DECISION"

    with pytest.raises(FormulationPipelineError, match="differs from the selected sample's accepted disposition"):
        run_formulation_pipeline(
            profile_id=profile_id,
            phase_id="starter",
            phase_observation={"age_days": 5},
            requirements=[requirement(profile_id, "starter")],
            ingredient_catalog=catalog_data,
            sample_selection=selection(),
            batch_weight_kg=100,
            lot_intake_reviews=intake_records,
            require_lot_intake_reviews=True,
            require_lot_dispositions=True,
            inventory_ledger=ledger,
            inventory_as_of_date="2026-12-01",
            require_inventory_availability=True,
        )


def test_inventory_gate_blocks_held_lot_before_optimizer():
    profile_id = "broiler_ross_as_hatched_2_0_3_5kg"
    catalog_data = catalogue()
    with pytest.raises(FormulationPipelineError, match="blocked corn/LOT-corn"):
        run_formulation_pipeline(
            profile_id=profile_id,
            phase_id="starter",
            phase_observation={"age_days": 5},
            requirements=[requirement(profile_id, "starter")],
            ingredient_catalog=catalog_data,
            sample_selection=selection(),
            batch_weight_kg=100,
            inventory_ledger=inventory_ledger_for(catalog_data, decisions=("hold", "accepted_for_use")),
            inventory_as_of_date="2026-12-01",
            require_inventory_availability=True,
        )


def test_inventory_gate_requires_explicit_ledger_and_as_of_date():
    profile_id = "broiler_ross_as_hatched_2_0_3_5kg"
    with pytest.raises(FormulationPipelineError, match="inventory_ledger object is required"):
        run_formulation_pipeline(
            profile_id=profile_id,
            phase_id="starter",
            phase_observation={"age_days": 5},
            requirements=[requirement(profile_id, "starter")],
            ingredient_catalog=catalogue(),
            sample_selection=selection(),
            batch_weight_kg=100,
            require_inventory_availability=True,
        )


def test_inventory_data_cannot_be_silently_supplied_when_gate_is_disabled():
    profile_id = "broiler_ross_as_hatched_2_0_3_5kg"
    with pytest.raises(FormulationPipelineError, match="require_inventory_availability=true"):
        run_formulation_pipeline(
            profile_id=profile_id,
            phase_id="starter",
            phase_observation={"age_days": 5},
            requirements=[requirement(profile_id, "starter")],
            ingredient_catalog=catalogue(),
            sample_selection=selection(),
            batch_weight_kg=100,
            inventory_ledger={"schema_version": 1, "events": []},
        )



def test_pipeline_includes_optional_price_and_availability_scenario_analysis():
    profile_id = "broiler_ross_as_hatched_2_0_3_5kg"
    report = run_formulation_pipeline(
        profile_id=profile_id,
        phase_id="starter",
        phase_observation={"age_days": 5},
        requirements=[requirement(profile_id, "starter")],
        ingredient_catalog=catalogue(),
        sample_selection=selection(),
        batch_weight_kg=100,
        what_if_scenarios=[
            {"scenario_id": "corn_price_up_10pct", "price_multipliers": {"Corn": 1.10}},
            {"scenario_id": "soy_availability_50kg", "max_inclusion_kg": {"Soybean Meal": 50}},
        ],
    )
    scenarios = report["scenario_analysis"]
    assert scenarios["status"] == "compared"
    assert scenarios["scenario_count"] == 3
    assert scenarios["scenarios"][0]["scenario_id"] == "baseline"
    assert scenarios["scenarios"][1]["scenario_id"] == "corn_price_up_10pct"
    assert scenarios["scenarios"][2]["scenario_id"] == "soy_availability_50kg"
    assert all(item["status"] == "feasible" for item in scenarios["scenarios"])
