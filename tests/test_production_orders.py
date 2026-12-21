from copy import deepcopy

import pytest

from src.production_orders import ProductionOrderError, build_production_order_plan


def dossier(lot_id, receipt_id, supplier_id, sample_id="CORN-SAMPLE"):
    return {
        "schema_version": 1, "jurisdiction": "IR",
        "ingredient_id": "corn", "ingredient_class": "cereal_grain", "lot_id": lot_id,
        "supplier": {"supplier_id": supplier_id, "name": "Synthetic supplier", "country": "IR"},
        "receipt_date": "2026-12-01",
        "sample": {"sample_id": sample_id, "sampled_at": "2026-12-01", "sampling_method": "Composite",
                   "sampler": "QA", "sampling_plan_reference": "SOP-1"},
        "laboratory_report": {"report_id": f"LAB-{lot_id}", "lab_name": "Synthetic lab",
                              "report_date": "2026-12-01", "report_reference": f"Report {lot_id}",
                              "accreditation": {"status": "claimed"}},
        "results": [{"metric_id": "aflatoxin_b1", "value": 1, "unit": "ug/kg",
                     "analysis_method": "HPLC", "result_type": "measured", "tested_at": "2026-12-01",
                     "report_id": f"LAB-{lot_id}", "sample_id": sample_id, "basis": "as_received"}],
        "chain_of_custody": [{"event_type": "sampled", "occurred_at": "2026-12-01T09:00:00+03:30",
                              "actor": "QA", "location": "Supplier"}],
    }


def accepted_disposition(lot_id, receipt_id, sample_id="CORN-SAMPLE"):
    return {
        "schema_version": 1, "decision_id": f"DEC-{lot_id}", "ingredient_id": "corn",
        "lot_id": lot_id, "sample_id": sample_id, "receipt_id": receipt_id,
        "decision": "accepted_for_use", "decided_by": "QA manager", "authority_role": "QA manager",
        "authorization_reference": "AUTH-01", "decided_at": "2026-12-01T10:30:00+03:30",
        "reason": "Synthetic test decision",
        "evidence_references": [{"reference_type": "lab_report", "reference": f"LAB-{lot_id}"}],
    }


def lot_events(lot_id, receipt_id, supplier_id, quantity, expiry):
    d = dossier(lot_id, receipt_id, supplier_id)
    intake = {
        "schema_version": 1, "receipt_id": receipt_id, "received_at": "2026-12-01T10:00:00+03:30",
        "reviewer": "QA reviewer",
        "required_documents": [{"document_type": "delivery_note", "requirement_reference": "SOP-DN"}],
        "documents": [{"document_type": "delivery_note", "document_reference": f"DN-{lot_id}",
                       "status": "verified", "issuer": "Supplier", "issued_at": "2026-12-01",
                       "verified_by": "QA reviewer", "verified_at": "2026-12-01T09:30:00+03:30"}],
        "required_quality_metrics": [{"metric_id": "aflatoxin_b1", "requirement_reference": "SITE-SPEC"}],
        "physical_inspections": [{"check_id": "packaging", "requirement_reference": "SOP-PACK",
                                  "result": "pass", "checked_by": "QA reviewer",
                                  "checked_at": "2026-12-01T09:40:00+03:30"}],
    }
    return [
        {"event_id": f"REC-{lot_id}", "event_type": "receipt", "occurred_at": "2026-12-01T10:00:00+03:30",
         "actor": "Warehouse", "ingredient_id": "corn", "lot_id": lot_id, "receipt_id": receipt_id,
         "supplier_id": supplier_id, "quantity_kg": quantity, "location": "Silo A", "expiry_date": expiry},
        {"event_id": f"DISP-{lot_id}", "event_type": "disposition", "occurred_at": "2026-12-01T10:31:00+03:30",
         "actor": "QA manager", "ingredient_id": "corn", "lot_id": lot_id, "dossier": d,
         "intake_review": intake, "disposition": accepted_disposition(lot_id, receipt_id)},
    ]


def sample_ledger():
    late = lot_events("LOT-LATE", "REC-LATE", "SUP-LATE", 150, "2027-05-01")
    early = lot_events("LOT-EARLY", "REC-EARLY", "SUP-EARLY", 100, "2027-02-01")
    # Keep the append-only ledger globally chronological across both lots.
    return {"schema_version": 1, "events": [late[0], early[0], late[1], early[1]]}


def formulation():
    return {
        "status": "success", "batch_weight_kg": 100, "price_currency": "IRR",
        "quantities_kg": {"Corn": 100},
        "selected_ingredient_samples": {"corn": {"sample_id": "CORN-SAMPLE", "lot_id": "LOT-OLD"}},
        "quality_control": {"passed": True},
    }


def catalog():
    return {"schema_version": 1, "ingredients": [{"ingredient_id": "corn", "name": "Corn"}]}


def order(weight=200):
    return {"schema_version": 1, "order_id": "PO-001", "target_batch_weight_kg": weight,
            "planned_at": "2026-12-02T08:00:00+03:30", "due_date": "2026-12-03",
            "created_by": "Production planner"}


def test_order_scales_recipe_and_allocates_earliest_expiry_first():
    result = build_production_order_plan(order(), formulation(), catalog(), sample_ledger())
    assert result["status"] == "ready_for_reservation"
    assert result["formulation_scale_factor"] == 2
    assert result["material_requirements"][0]["required_quantity_kg"] == 200
    allocations = result["allocations"]["corn"]
    assert allocations[0]["lot_id"] == "LOT-EARLY"
    assert allocations[0]["quantity_kg"] == 100
    assert allocations[1]["lot_id"] == "LOT-LATE"
    assert allocations[1]["quantity_kg"] == 100
    assert result["inventory_mutated"] is False
    assert len(result["reservation_events"]) == 2


def test_order_with_insufficient_exact_sample_stock_is_blocked_without_partial_reservations():
    report = formulation()
    report["selected_ingredient_samples"]["corn"]["sample_id"] = "OTHER-SAMPLE"
    result = build_production_order_plan(order(), report, catalog(), sample_ledger())
    assert result["status"] == "blocked_insufficient_inventory"
    assert result["shortages"][0]["shortfall_kg"] == 200
    assert result["reservation_events"] == []


def test_order_requires_successful_formulation_and_passing_qc():
    report = formulation()
    report["quality_control"]["passed"] = False
    with pytest.raises(ProductionOrderError, match="QC-passed"):
        build_production_order_plan(order(), report, catalog(), sample_ledger())


@pytest.mark.parametrize("weight", [0, -1, True, float("inf"), "200"])
def test_order_rejects_invalid_batch_weight(weight):
    with pytest.raises(ProductionOrderError, match="target_batch_weight_kg"):
        build_production_order_plan(order(weight), formulation(), catalog(), sample_ledger())


def test_order_rejects_naive_planned_timestamp():
    raw = order()
    raw["planned_at"] = "2026-12-02T08:00:00"
    with pytest.raises(ProductionOrderError, match="timezone-aware"):
        build_production_order_plan(raw, formulation(), catalog(), sample_ledger())


def test_order_rejects_due_date_before_planned_date():
    raw = order()
    raw["due_date"] = "2026-12-01"
    with pytest.raises(ProductionOrderError, match="on or after"):
        build_production_order_plan(raw, formulation(), catalog(), sample_ledger())
