from copy import deepcopy

import pytest

from src.ingredient_inventory import IngredientInventoryError, evaluate_inventory_ledger

def base_dossier():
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


def base_intake():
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



def disposition(decision="accepted_for_use"):
    return {
        "schema_version": 1,
        "decision_id": "DECISION-001",
        "ingredient_id": "corn",
        "lot_id": "CORN-LOT-2026-001",
        "sample_id": "SAMPLE-001",
        "receipt_id": "RECEIPT-001",
        "decision": decision,
        "decided_by": "QA manager",
        "authority_role": "QA manager",
        "authorization_reference": "AUTH-MATRIX-01",
        "decided_at": "2026-10-01T10:30:00+03:30",
        "reason": "Reviewed receipt evidence and made a human decision.",
        "evidence_references": [
            {"reference_type": "laboratory_report", "reference": "LAB-001"}
        ],
    }


def receipt():
    return {
        "event_id": "EV-RECEIPT-001",
        "event_type": "receipt",
        "occurred_at": "2026-10-01T10:00:00+03:30",
        "actor": "Warehouse operator",
        "ingredient_id": "corn",
        "lot_id": "CORN-LOT-2026-001",
        "receipt_id": "RECEIPT-001",
        "supplier_id": "SUP-01",
        "quantity_kg": 1000,
        "location": "Silo A",
        "expiry_date": "2027-03-31",
    }


def disposition_event(decision="accepted_for_use"):
    return {
        "event_id": "EV-DISPOSITION-001",
        "event_type": "disposition",
        "occurred_at": "2026-10-01T10:31:00+03:30",
        "actor": "QA manager",
        "ingredient_id": "corn",
        "lot_id": "CORN-LOT-2026-001",
        "dossier": base_dossier(),
        "intake_review": base_intake(),
        "disposition": disposition(decision),
    }


def issue(quantity=125):
    return {
        "event_id": "EV-ISSUE-001",
        "event_type": "issue",
        "occurred_at": "2026-10-02T08:00:00+03:30",
        "actor": "Production operator",
        "ingredient_id": "corn",
        "lot_id": "CORN-LOT-2026-001",
        "quantity_kg": quantity,
        "reference": "PRODUCTION-BATCH-001",
    }


def ledger(*events):
    return {"schema_version": 1, "events": list(events)}


def test_receipt_starts_in_quarantine_until_human_disposition():
    report = evaluate_inventory_ledger(ledger(receipt()), as_of_date="2026-10-01")
    lot = report["lots"][0]
    assert lot["inventory_status"] == "quarantined_pending_human_disposition"
    assert lot["book_balance_kg"] == 1000
    assert lot["available_to_issue_kg"] == 0


def test_accepted_human_disposition_releases_stock_for_issue():
    report = evaluate_inventory_ledger(
        ledger(receipt(), disposition_event(), issue(125)),
        as_of_date="2026-10-02",
    )
    lot = report["lots"][0]
    assert lot["inventory_status"] == "available"
    assert lot["issued_quantity_kg"] == 125
    assert lot["book_balance_kg"] == 875
    assert lot["available_to_issue_kg"] == 875
    assert report["available_by_ingredient_kg"] == {"corn": 875}


@pytest.mark.parametrize("decision", ["rejected", "hold"])
def test_rejected_or_held_lot_never_becomes_available(decision):
    report = evaluate_inventory_ledger(
        ledger(receipt(), disposition_event(decision)),
        as_of_date="2026-10-01",
    )
    assert report["lots"][0]["inventory_status"] == "blocked_by_human_disposition"
    assert report["lots"][0]["available_to_issue_kg"] == 0


def test_issue_from_quarantine_is_rejected():
    with pytest.raises(IngredientInventoryError, match="quarantined"):
        evaluate_inventory_ledger(ledger(receipt(), issue()), as_of_date="2026-10-02")


@pytest.mark.parametrize("decision", ["rejected", "hold"])
def test_issue_from_rejected_or_held_lot_is_rejected(decision):
    with pytest.raises(IngredientInventoryError, match="blocked by human disposition"):
        evaluate_inventory_ledger(
            ledger(receipt(), disposition_event(decision), issue()),
            as_of_date="2026-10-02",
        )


def test_over_issue_is_rejected_without_negative_stock():
    with pytest.raises(IngredientInventoryError, match="Issue exceeds received stock"):
        evaluate_inventory_ledger(
            ledger(receipt(), disposition_event(), issue(1001)),
            as_of_date="2026-10-02",
        )


def test_expired_lot_is_not_available_on_evaluation_date():
    report = evaluate_inventory_ledger(
        ledger(receipt(), disposition_event()),
        as_of_date="2027-04-01",
    )
    assert report["lots"][0]["inventory_status"] == "expired"
    assert report["lots"][0]["available_to_issue_kg"] == 0


def test_issue_after_expiry_is_rejected():
    expired_issue = issue()
    expired_issue["occurred_at"] = "2027-04-01T08:00:00+03:30"
    with pytest.raises(IngredientInventoryError, match="expired at the issue event"):
        evaluate_inventory_ledger(
            ledger(receipt(), disposition_event(), expired_issue),
            as_of_date="2027-04-01",
        )


def test_inventory_receipt_must_match_dossier_supplier_and_receipt_identity():
    event = disposition_event()
    event["intake_review"]["receipt_id"] = "OTHER-RECEIPT"
    with pytest.raises(IngredientInventoryError, match="human disposition validation failed"):
        evaluate_inventory_ledger(ledger(receipt(), event), as_of_date="2026-10-01")


def test_decision_event_cannot_precede_recorded_human_decision():
    event = disposition_event()
    event["occurred_at"] = "2026-10-01T10:20:00+03:30"
    with pytest.raises(IngredientInventoryError, match="cannot precede the human decision"):
        evaluate_inventory_ledger(ledger(receipt(), event), as_of_date="2026-10-01")


def test_ledger_events_must_be_chronological():
    late_receipt = receipt()
    early_decision = disposition_event()
    early_decision["occurred_at"] = "2026-10-01T09:59:00+03:30"
    with pytest.raises(IngredientInventoryError, match="chronological"):
        evaluate_inventory_ledger(ledger(late_receipt, early_decision), as_of_date="2026-10-01")


@pytest.mark.parametrize("value", [0, -1, True, float("inf"), float("nan"), "100"])
def test_receipt_quantity_must_be_finite_positive_numeric(value):
    event = receipt()
    event["quantity_kg"] = value
    with pytest.raises(IngredientInventoryError, match="finite positive number"):
        evaluate_inventory_ledger(ledger(event), as_of_date="2026-10-01")


def test_duplicate_event_ids_are_rejected():
    first = receipt()
    second = deepcopy(first)
    second["lot_id"] = "OTHER-LOT"
    second["receipt_id"] = "OTHER-RECEIPT"
    with pytest.raises(IngredientInventoryError, match="Duplicate event_id"):
        evaluate_inventory_ledger(ledger(first, second), as_of_date="2026-10-01")


def test_unknown_lot_issue_is_rejected():
    event = issue()
    with pytest.raises(IngredientInventoryError, match="before its receipt"):
        evaluate_inventory_ledger(ledger(event), as_of_date="2026-10-02")


def test_events_after_as_of_date_are_rejected():
    event = receipt()
    event["occurred_at"] = "2026-10-02T10:00:00+03:30"
    with pytest.raises(IngredientInventoryError, match="after as_of_date"):
        evaluate_inventory_ledger(ledger(event), as_of_date="2026-10-01")

def test_fully_issued_lot_is_reported_as_depleted_not_available():
    report = evaluate_inventory_ledger(
        ledger(receipt(), disposition_event(), issue(1000)),
        as_of_date="2026-10-02",
    )
    assert report["lots"][0]["inventory_status"] == "depleted"
    assert report["lots"][0]["book_balance_kg"] == 0
    assert report["lots"][0]["available_to_issue_kg"] == 0
    assert report["depleted_lot_count"] == 1

def test_inventory_receipt_timestamp_must_match_intake_receipt_timestamp():
    event = disposition_event()
    event["intake_review"]["received_at"] = "2026-10-01T10:01:00+03:30"
    with pytest.raises(IngredientInventoryError, match="identity does not match inventory receipt"):
        evaluate_inventory_ledger(ledger(receipt(), event), as_of_date="2026-10-01")


def transfer_event(source="Silo A", destination="Warehouse B", quantity=400):
    return {
        "event_id": "EV-TRANSFER-001", "event_type": "transfer",
        "occurred_at": "2026-10-01T11:00:00+03:30", "actor": "Warehouse operator",
        "ingredient_id": "corn", "lot_id": "CORN-LOT-2026-001",
        "source_location": source, "destination_location": destination,
        "quantity_kg": quantity, "reference": "TRANSFER-001",
    }


def reservation_event(quantity=300):
    return {
        "event_id": "EV-RESERVATION-001", "event_type": "reservation",
        "occurred_at": "2026-10-01T11:00:00+03:30", "actor": "Production planner",
        "ingredient_id": "corn", "lot_id": "CORN-LOT-2026-001",
        "reservation_id": "RES-001", "location": "Silo A",
        "order_reference": "ORDER-001", "quantity_kg": quantity,
    }


def test_transfer_moves_stock_between_locations_without_changing_lot_total():
    report = evaluate_inventory_ledger(
        ledger(receipt(), disposition_event(), transfer_event()),
        as_of_date="2026-10-01",
    )
    lot = report["lots"][0]
    assert lot["location_balances_kg"] == {"Silo A": 600.0, "Warehouse B": 400.0}
    assert lot["book_balance_kg"] == 1000
    assert lot["available_to_issue_kg"] == 1000
    assert len(lot["transfer_events"]) == 1


def test_transfer_cannot_move_reserved_stock():
    with pytest.raises(IngredientInventoryError, match="transfer exceeds unreserved stock"):
        evaluate_inventory_ledger(
            ledger(receipt(), disposition_event(), reservation_event(700), transfer_event(quantity=400)),
            as_of_date="2026-10-01",
        )


def test_reservations_reduce_unreserved_availability_but_not_book_balance():
    report = evaluate_inventory_ledger(
        ledger(receipt(), disposition_event(), reservation_event(300)),
        as_of_date="2026-10-01",
    )
    lot = report["lots"][0]
    assert lot["book_balance_kg"] == 1000
    assert lot["reserved_quantity_kg"] == 300
    assert lot["available_to_issue_kg"] == 700


def test_reserved_issue_consumes_reservation_and_physical_stock():
    reserved_issue = issue(125)
    reserved_issue["reservation_id"] = "RES-001"
    report = evaluate_inventory_ledger(
        ledger(receipt(), disposition_event(), reservation_event(300), reserved_issue),
        as_of_date="2026-10-02",
    )
    lot = report["lots"][0]
    assert lot["book_balance_kg"] == 875
    assert lot["reserved_quantity_kg"] == 175
    assert lot["available_to_issue_kg"] == 700


def test_unreserved_issue_cannot_consume_reserved_quantity():
    with pytest.raises(IngredientInventoryError, match="Issue exceeds unreserved stock"):
        evaluate_inventory_ledger(
            ledger(receipt(), disposition_event(), reservation_event(900), issue(200)),
            as_of_date="2026-10-02",
        )


def test_reservation_release_restores_unreserved_availability():
    release = {
        "event_id": "EV-RELEASE-001", "event_type": "reservation_release",
        "occurred_at": "2026-10-01T11:30:00+03:30", "actor": "Production planner",
        "ingredient_id": "corn", "lot_id": "CORN-LOT-2026-001",
        "reservation_id": "RES-001", "quantity_kg": 100, "reference": "ORDER-CANCEL-001",
    }
    report = evaluate_inventory_ledger(
        ledger(receipt(), disposition_event(), reservation_event(300), release),
        as_of_date="2026-10-01",
    )
    assert report["lots"][0]["reserved_quantity_kg"] == 200
    assert report["lots"][0]["available_to_issue_kg"] == 800


def test_return_reverses_only_unreturned_quantity_of_original_issue():
    return_event = {
        "event_id": "EV-RETURN-001", "event_type": "return",
        "occurred_at": "2026-10-02T09:00:00+03:30", "actor": "Production operator",
        "ingredient_id": "corn", "lot_id": "CORN-LOT-2026-001",
        "issue_event_id": "EV-ISSUE-001", "quantity_kg": 25,
        "location": "Silo A", "reference": "PRODUCTION-RETURN-001",
    }
    report = evaluate_inventory_ledger(
        ledger(receipt(), disposition_event(), issue(125), return_event),
        as_of_date="2026-10-02",
    )
    lot = report["lots"][0]
    assert lot["book_balance_kg"] == 900
    assert lot["issued_quantity_kg"] == 125
    assert lot["available_to_issue_kg"] == 900
    assert lot["issue_events"][0]["returnable_kg"] == 100


def test_return_cannot_exceed_original_issue_remaining_quantity():
    return_event = {
        "event_id": "EV-RETURN-001", "event_type": "return",
        "occurred_at": "2026-10-02T09:00:00+03:30", "actor": "Production operator",
        "ingredient_id": "corn", "lot_id": "CORN-LOT-2026-001",
        "issue_event_id": "EV-ISSUE-001", "quantity_kg": 126,
        "location": "Silo A", "reference": "PRODUCTION-RETURN-001",
    }
    with pytest.raises(IngredientInventoryError, match="return exceeds"):
        evaluate_inventory_ledger(
            ledger(receipt(), disposition_event(), issue(125), return_event),
            as_of_date="2026-10-02",
        )


def test_adjustment_requires_auditable_approval_fields_and_changes_book_balance():
    adjustment = {
        "event_id": "EV-ADJUSTMENT-001", "event_type": "adjustment",
        "occurred_at": "2026-10-01T11:00:00+03:30", "actor": "Inventory controller",
        "ingredient_id": "corn", "lot_id": "CORN-LOT-2026-001",
        "direction": "increase", "quantity_kg": 50, "location": "Silo A",
        "reason": "Approved reconciliation after independent count",
        "approved_by": "Warehouse manager", "authorization_reference": "AUTH-INV-01",
        "source_reference": "COUNT-SHEET-001",
    }
    report = evaluate_inventory_ledger(
        ledger(receipt(), disposition_event(), adjustment),
        as_of_date="2026-10-01",
    )
    assert report["lots"][0]["book_balance_kg"] == 1050
    assert report["lots"][0]["available_to_issue_kg"] == 1050
    assert report["lots"][0]["adjustment_events"][0]["approved_by"] == "Warehouse manager"


def test_adjustment_cannot_reduce_reserved_stock():
    adjustment = {
        "event_id": "EV-ADJUSTMENT-001", "event_type": "adjustment",
        "occurred_at": "2026-10-01T11:30:00+03:30", "actor": "Inventory controller",
        "ingredient_id": "corn", "lot_id": "CORN-LOT-2026-001",
        "direction": "decrease", "quantity_kg": 800, "location": "Silo A",
        "reason": "Approved loss", "approved_by": "Warehouse manager",
        "authorization_reference": "AUTH-INV-01", "source_reference": "COUNT-SHEET-001",
    }
    with pytest.raises(IngredientInventoryError, match="reserved or unavailable"):
        evaluate_inventory_ledger(
            ledger(receipt(), disposition_event(), reservation_event(300), adjustment),
            as_of_date="2026-10-01",
        )


def test_fefo_planner_prioritizes_earliest_expiry_and_reports_shortfall():
    from src.ingredient_inventory import plan_fefo_allocations

    report = {
        "lots": [
            {"ingredient_id": "corn", "lot_id": "LATE", "sample_id": "S2", "inventory_status": "available", "available_to_issue_kg": 500, "expiry_date": "2027-06-30", "receipt_date": "2026-10-01"},
            {"ingredient_id": "corn", "lot_id": "EARLY", "sample_id": "S1", "inventory_status": "available", "available_to_issue_kg": 200, "expiry_date": "2027-01-31", "receipt_date": "2026-10-15"},
            {"ingredient_id": "corn", "lot_id": "BLOCKED", "sample_id": "S3", "inventory_status": "blocked_by_human_disposition", "available_to_issue_kg": 1000, "expiry_date": "2026-12-31", "receipt_date": "2026-09-01"},
        ]
    }
    plan = plan_fefo_allocations(report, ingredient_id="corn", required_kg=300)
    assert [item["lot_id"] for item in plan["allocations"]] == ["EARLY", "LATE"]
    assert [item["quantity_kg"] for item in plan["allocations"]] == [200, 100]
    assert plan["fully_allocated"] is True
    short = plan_fefo_allocations(report, ingredient_id="corn", required_kg=900)
    assert short["shortfall_kg"] == 200
    assert short["fully_allocated"] is False


def test_fully_reserved_lot_is_not_counted_as_available():
    report = evaluate_inventory_ledger(
        ledger(receipt(), disposition_event(), reservation_event(1000)),
        as_of_date="2026-10-01",
    )
    assert report["lots"][0]["inventory_status"] == "fully_reserved"
    assert report["lots"][0]["available_to_issue_kg"] == 0
    assert report["available_lot_count"] == 0
    assert report["fully_reserved_lot_count"] == 1


def test_issue_can_be_recorded_from_transferred_destination_location():
    destination_issue = issue(125)
    destination_issue["location"] = "Warehouse B"
    report = evaluate_inventory_ledger(
        ledger(receipt(), disposition_event(), transfer_event(), destination_issue),
        as_of_date="2026-10-02",
    )
    assert report["lots"][0]["location_balances_kg"] == {"Silo A": 600.0, "Warehouse B": 275.0}
    assert report["lots"][0]["book_balance_kg"] == 875
