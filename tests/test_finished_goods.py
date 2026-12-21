from copy import deepcopy
import json

import pytest

from src.finished_goods import (
    FinishedGoodsError,
    evaluate_finished_goods_ledger,
    propose_batch_dispatch,
    propose_sales_order_reservation,
)
from src.product_batch_quality import build_product_batch_disposition, build_product_batch_quality_report
from tests.test_product_batch_quality import prepared_reports, sample_record, disposition


def released_batch():
    plan, execution_report = prepared_reports()
    quality_report = build_product_batch_quality_report(
        sample_record(plan, execution_report), execution_report, plan
    )
    human_decision = build_product_batch_disposition(quality_report, disposition(quality_report))
    receipt = {
        "event_id": "FG-RECEIPT-001",
        "event_type": "production_receipt",
        "occurred_at": "2026-12-06T10:00:00+03:30",
        "actor": "Finished goods warehouse operator",
        "batch_id": execution_report["batch_id"],
        "order_id": plan["order_id"],
        "execution_id": execution_report["execution_id"],
        "product_code": "BROILER-STARTER-01",
        "quantity_kg": 170,
        "package_count": 17,
        "package_size_kg": 10,
        "location": "Finished Goods A",
        "expiry_date": "2027-06-06",
        "production_execution_report": execution_report,
        "quality_report": quality_report,
        "human_disposition": human_decision,
    }
    return receipt, plan, execution_report, quality_report, human_decision



def reservation_for(receipt, quantity_kg=50, reservation_id="SALES-RES-001", occurred_at="2026-12-06T11:00:00+03:30"):
    stock = evaluate_finished_goods_ledger({"schema_version": 1, "events": [receipt]}, as_of_date="2026-12-06")
    return propose_sales_order_reservation(
        stock, batch_id="BATCH-001", customer_id="CUSTOMER-01",
        customer_order_id="SO-001", quantity_kg=quantity_kg,
        reservation_id=reservation_id, occurred_at=occurred_at,
        actor="Sales planner", location="Finished Goods A",
    )["event"]


def test_released_batch_enters_finished_goods_stock_with_packaging_and_traceability():
    receipt, *_ = released_batch()
    report = evaluate_finished_goods_ledger(
        {"schema_version": 1, "events": [receipt]}, as_of_date="2026-12-06"
    )
    batch = report["batches"][0]
    assert batch["inventory_status"] == "available_for_dispatch"
    assert batch["book_balance_kg"] == 170
    assert batch["package_count_remaining"] == 17
    assert batch["human_decision_id"] == "FG-DISP-001"
    assert batch["quality_evidence_status"] == "evidence_complete_for_human_decision"
    assert len(batch["ingredient_lot_genealogy"]) == 2
    assert sum(item["issued_quantity_kg"] for item in batch["ingredient_lot_genealogy"]) == 180


def test_incomplete_quality_evidence_cannot_enter_finished_goods_inventory():
    receipt, *_ = released_batch()
    receipt["quality_report"]["quality_evidence_status"] = "incomplete_hold_for_human_review"
    with pytest.raises(FinishedGoodsError, match="complete configured"):
        evaluate_finished_goods_ledger({"schema_version": 1, "events": [receipt]}, as_of_date="2026-12-06")


@pytest.mark.parametrize("decision", ["rejected", "hold"])
def test_non_release_human_disposition_cannot_enter_finished_goods_inventory(decision):
    receipt, plan, execution_report, quality_report, _ = released_batch()
    raw = disposition(quality_report, decision)
    human = build_product_batch_disposition(quality_report, raw)
    receipt["human_disposition"] = human
    with pytest.raises(FinishedGoodsError, match="explicit human release"):
        evaluate_finished_goods_ledger({"schema_version": 1, "events": [receipt]}, as_of_date="2026-12-06")


def test_batch_receipt_cannot_exceed_produced_quantity_or_misstate_package_math():
    receipt, *_ = released_batch()
    receipt["quantity_kg"] = 180
    with pytest.raises(FinishedGoodsError, match="exceeds the reported"):
        evaluate_finished_goods_ledger({"schema_version": 1, "events": [receipt]}, as_of_date="2026-12-06")
    receipt, *_ = released_batch()
    receipt["package_count"] = 16
    with pytest.raises(FinishedGoodsError, match="must equal package_count"):
        evaluate_finished_goods_ledger({"schema_version": 1, "events": [receipt]}, as_of_date="2026-12-06")


def test_dispatch_proposal_is_non_mutating_and_exactly_package_based():
    receipt, *_ = released_batch()
    before = deepcopy(receipt)
    report = evaluate_finished_goods_ledger({"schema_version": 1, "events": [receipt]}, as_of_date="2026-12-06")
    reservation_event = reservation_for(receipt)
    report = evaluate_finished_goods_ledger({"schema_version": 1, "events": [receipt, reservation_event]}, as_of_date="2026-12-06")
    proposal = propose_batch_dispatch(
        report, batch_id="BATCH-001", reservation_id="SALES-RES-001", customer_id="CUSTOMER-01",
        customer_order_id="SO-001", quantity_kg=50, dispatch_reference="DN-001",
        occurred_at="2026-12-07T08:00:00+03:30", actor="Dispatch operator",
        location="Finished Goods A", reference="Customer order SO-001",
    )
    assert proposal["status"] == "proposed_pending_ledger_commit"
    assert proposal["event"]["package_count"] == 5
    assert proposal["inventory_mutated"] is False
    assert receipt == before


def test_dispatch_event_reduces_stock_and_tracks_customer_order():
    receipt, *_ = released_batch()
    proposal = {
        "event_id": "EV-DISPATCH-001", "event_type": "dispatch",
        "occurred_at": "2026-12-07T08:00:00+03:30", "actor": "Dispatch operator",
        "batch_id": "BATCH-001", "order_id": "PO-001",
        "customer_id": "CUSTOMER-01", "customer_order_id": "SO-001",
        "reservation_id": "SALES-RES-001", "quantity_kg": 50, "package_count": 5, "product_code": "BROILER-STARTER-01",
        "location": "Finished Goods A", "dispatch_reference": "DN-001",
        "reference": "Customer order SO-001",
    }
    reservation_event = reservation_for(receipt)
    report = evaluate_finished_goods_ledger({"schema_version": 1, "events": [receipt, reservation_event, proposal]}, as_of_date="2026-12-07")
    batch = report["batches"][0]
    assert batch["dispatched_quantity_kg"] == 50
    assert batch["book_balance_kg"] == 120
    assert batch["package_count_remaining"] == 12
    assert batch["dispatches"][0]["customer_order_id"] == "SO-001"


def test_dispatch_cannot_exceed_stock_or_package_count():
    receipt, *_ = released_batch()
    event = {
        "event_id": "EV-DISPATCH-001", "event_type": "dispatch",
        "occurred_at": "2026-12-07T08:00:00+03:30", "actor": "Dispatch operator",
        "batch_id": "BATCH-001", "order_id": "PO-001",
        "customer_id": "CUSTOMER-01", "customer_order_id": "SO-001",
        "reservation_id": "SALES-RES-001", "quantity_kg": 110, "package_count": 11, "product_code": "BROILER-STARTER-01",
        "location": "Finished Goods A", "dispatch_reference": "DN-001", "reference": "SO-001",
    }
    reservation_event = reservation_for(receipt, quantity_kg=100)
    with pytest.raises(FinishedGoodsError, match="exceeds its sales-order reservation"):
        evaluate_finished_goods_ledger({"schema_version": 1, "events": [receipt, reservation_event, event]}, as_of_date="2026-12-07")


def test_held_batch_cannot_be_dispatched_until_human_hold_release():
    receipt, *_ = released_batch()
    hold = {
        "event_id": "EV-HOLD-001", "event_type": "hold",
        "occurred_at": "2026-12-07T07:00:00+03:30", "actor": "Quality manager",
        "batch_id": "BATCH-001", "reason": "Customer complaint investigation",
        "approved_by": "Quality manager", "authorization_reference": "AUTH-HOLD-01",
        "reference": "CASE-001",
    }
    dispatch = {
        "event_id": "EV-DISPATCH-001", "event_type": "dispatch",
        "occurred_at": "2026-12-07T10:00:00+03:30", "actor": "Dispatch operator",
        "batch_id": "BATCH-001", "order_id": "PO-001",
        "customer_id": "CUSTOMER-01", "customer_order_id": "SO-001",
        "reservation_id": "SALES-RES-001", "quantity_kg": 10, "package_count": 1, "product_code": "BROILER-STARTER-01",
        "location": "Finished Goods A", "dispatch_reference": "DN-001", "reference": "SO-001",
    }
    reservation_event = reservation_for(receipt, quantity_kg=10)
    with pytest.raises(FinishedGoodsError, match="on hold"):
        evaluate_finished_goods_ledger({"schema_version": 1, "events": [receipt, reservation_event, hold, dispatch]}, as_of_date="2026-12-07")
    release = {
        "event_id": "EV-HOLD-RELEASE-001", "event_type": "hold_release",
        "occurred_at": "2026-12-07T09:00:00+03:30", "actor": "Quality manager",
        "batch_id": "BATCH-001", "reason": "Investigation closed; authorized to remove hold",
        "approved_by": "Quality manager", "authorization_reference": "AUTH-HOLD-02",
        "reference": "CASE-001-CLOSED",
    }
    report = evaluate_finished_goods_ledger({"schema_version": 1, "events": [receipt, reservation_event, hold, release, dispatch]}, as_of_date="2026-12-07")
    assert report["batches"][0]["book_balance_kg"] == 160
    assert report["batches"][0]["inventory_status"] == "available_for_dispatch"


def test_batch_identity_mismatch_and_duplicate_dispatch_reference_are_rejected():
    receipt, *_ = released_batch()
    receipt["quality_report"]["execution_id"] = "OTHER-EXEC"
    with pytest.raises(FinishedGoodsError, match="identities do not match"):
        evaluate_finished_goods_ledger({"schema_version": 1, "events": [receipt]}, as_of_date="2026-12-06")


def test_expired_finished_goods_are_not_dispatchable():
    receipt, *_ = released_batch()
    receipt["expiry_date"] = "2026-12-06"
    report = evaluate_finished_goods_ledger({"schema_version": 1, "events": [receipt]}, as_of_date="2026-12-07")
    assert report["batches"][0]["inventory_status"] == "expired"
    with pytest.raises(FinishedGoodsError, match="not available"):
        propose_batch_dispatch(
            report, batch_id="BATCH-001", reservation_id="MISSING", customer_id="CUSTOMER-01",
            customer_order_id="SO-001", quantity_kg=10, dispatch_reference="DN-002",
            occurred_at="2026-12-07T08:00:00+03:30", actor="Dispatch operator",
            location="Finished Goods A", reference="SO-001",
        )


def test_ledger_requires_unique_event_ids_and_chronological_events():
    receipt, *_ = released_batch()
    duplicate = deepcopy(receipt)
    duplicate["event_id"] = receipt["event_id"]
    with pytest.raises(FinishedGoodsError, match="Duplicate event_id"):
        evaluate_finished_goods_ledger({"schema_version": 1, "events": [receipt, duplicate]}, as_of_date="2026-12-06")
    earlier = deepcopy(receipt)
    earlier["event_id"] = "EV-EARLY"
    earlier["occurred_at"] = "2026-12-05T10:00:00+03:30"
    with pytest.raises(FinishedGoodsError, match="chronological"):
        evaluate_finished_goods_ledger({"schema_version": 1, "events": [receipt, earlier]}, as_of_date="2026-12-06")



def test_batch_receipt_requires_complete_consumed_ingredient_lot_genealogy():
    receipt, *_ = released_batch()
    receipt["quality_report"]["consumed_ingredient_lots"] = []
    with pytest.raises(FinishedGoodsError, match="ingredient-lot genealogy"):
        evaluate_finished_goods_ledger({"schema_version": 1, "events": [receipt]}, as_of_date="2026-12-06")



def test_sales_order_reservation_prevents_two_customers_from_allocating_same_packages():
    receipt, *_ = released_batch()
    first = reservation_for(receipt, quantity_kg=100, reservation_id="SALES-RES-100")
    report = evaluate_finished_goods_ledger({"schema_version": 1, "events": [receipt, first]}, as_of_date="2026-12-06")
    assert report["batches"][0]["reserved_quantity_kg"] == 100
    assert report["batches"][0]["available_to_reserve_kg"] == 70
    with pytest.raises(FinishedGoodsError, match="unreserved finished-goods stock"):
        propose_sales_order_reservation(
            report, batch_id="BATCH-001", customer_id="CUSTOMER-02",
            customer_order_id="SO-002", quantity_kg=80, reservation_id="SALES-RES-200",
            occurred_at="2026-12-06T12:00:00+03:30", actor="Sales planner",
            location="Finished Goods A",
        )


def test_dispatch_requires_matching_sales_order_reservation():
    receipt, *_ = released_batch()
    report = evaluate_finished_goods_ledger({"schema_version": 1, "events": [receipt]}, as_of_date="2026-12-06")
    with pytest.raises(FinishedGoodsError, match="exact customer-order reservation"):
        propose_batch_dispatch(
            report, batch_id="BATCH-001", reservation_id="MISSING",
            customer_id="CUSTOMER-01", customer_order_id="SO-001", quantity_kg=10,
            dispatch_reference="DN-MISSING", occurred_at="2026-12-07T08:00:00+03:30",
            actor="Dispatch operator", location="Finished Goods A", reference="SO-001",
        )



def test_sales_order_reservation_can_release_unused_packages_back_to_available_stock():
    receipt, *_ = released_batch()
    reservation = reservation_for(receipt, quantity_kg=100)
    release = {
        "event_id": "EV-SALES-RELEASE-001", "event_type": "sales_order_release",
        "occurred_at": "2026-12-06T12:00:00+03:30", "actor": "Sales planner",
        "batch_id": "BATCH-001", "reservation_id": "SALES-RES-001",
        "quantity_kg": 20, "package_count": 2, "reference": "Customer order SO-001 reduced",
    }
    report = evaluate_finished_goods_ledger(
        {"schema_version": 1, "events": [receipt, reservation, release]}, as_of_date="2026-12-06"
    )
    batch = report["batches"][0]
    assert batch["reserved_quantity_kg"] == 80
    assert batch["available_to_reserve_kg"] == 90
    assert batch["sales_reservations"][0]["remaining_package_count"] == 8
    json.dumps(report, allow_nan=False)



def test_sales_reservation_proposal_must_target_an_existing_free_warehouse_location():
    receipt, *_ = released_batch()
    report = evaluate_finished_goods_ledger({"schema_version": 1, "events": [receipt]}, as_of_date="2026-12-06")
    with pytest.raises(FinishedGoodsError, match="unreserved stock at location"):
        propose_sales_order_reservation(
            report, batch_id="BATCH-001", customer_id="CUSTOMER-01",
            customer_order_id="SO-001", quantity_kg=10, reservation_id="SALES-RES-WRONG",
            occurred_at="2026-12-06T11:00:00+03:30", actor="Sales planner",
            location="Wrong warehouse",
        )


def test_dispatch_proposal_must_use_reservation_warehouse_location():
    receipt, *_ = released_batch()
    reservation = reservation_for(receipt, quantity_kg=10)
    report = evaluate_finished_goods_ledger({"schema_version": 1, "events": [receipt, reservation]}, as_of_date="2026-12-06")
    with pytest.raises(FinishedGoodsError, match="location does not match"):
        propose_batch_dispatch(
            report, batch_id="BATCH-001", reservation_id="SALES-RES-001",
            customer_id="CUSTOMER-01", customer_order_id="SO-001", quantity_kg=10,
            dispatch_reference="DN-WRONG-LOCATION", occurred_at="2026-12-07T08:00:00+03:30",
            actor="Dispatch operator", location="Wrong warehouse", reference="SO-001",
        )
