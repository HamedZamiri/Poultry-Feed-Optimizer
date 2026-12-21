from copy import deepcopy

import pytest

from src.production_execution import ProductionExecutionError, build_production_execution_report
from tests.test_production_orders import catalog, formulation, order, sample_ledger
from src.production_orders import build_production_order_plan


def prepared():
    ledger = sample_ledger()
    plan = build_production_order_plan(order(), formulation(), catalog(), ledger)
    assert plan["status"] == "ready_for_reservation"
    ledger["events"].extend(deepcopy(plan["reservation_events"]))
    return plan, ledger


def execution(plan):
    reservations = plan["reservation_events"]
    return {
        "schema_version": 1,
        "execution_id": "EXEC-001",
        "order_id": plan["order_id"],
        "batch_id": "BATCH-001",
        "status": "completed",
        "operator": "Shift operator",
        "started_at": "2026-12-03T08:00:00+03:30",
        "ended_at": "2026-12-03T10:00:00+03:30",
        "weighments": [
            {
                "event_id": f"ISSUE-{index}",
                "reservation_id": item["reservation_id"],
                "ingredient_id": item["ingredient_id"],
                "lot_id": item["lot_id"],
                "location": item["location"],
                "actual_quantity_kg": 80 if index == 1 else 100,
                "measured_at": f"2026-12-03T{8+index:02d}:00:00+03:30",
                "scale_ticket_id": f"SCALE-{index}",
            }
            for index, item in enumerate(reservations, start=1)
        ],
        "finished_product_quantity_kg": 175,
        "recorded_process_loss_kg": 3,
    }


def test_execution_issues_actual_weighments_and_releases_unused_reservation():
    plan, ledger = prepared()
    before = deepcopy(ledger)
    record = execution(plan)
    report = build_production_execution_report(record, plan, ledger)
    assert report["status"] == "reconciled_pending_human_review"
    assert report["total_actual_ingredient_input_kg"] == 180
    assert report["finished_product_quantity_kg"] == 175
    assert report["mass_balance"]["unexplained_difference_kg"] == 2
    assert report["mass_balance"]["status"] == "requires_human_review"
    assert len(report["proposed_inventory_events"]) == 3
    assert sum(e["event_type"] == "issue" for e in report["proposed_inventory_events"]) == 2
    assert sum(e["event_type"] == "reservation_release" for e in report["proposed_inventory_events"]) == 1
    assert report["inventory_mutated"] is False
    assert ledger == before


def test_execution_rejects_issue_above_reservation():
    plan, ledger = prepared()
    record = execution(plan)
    record["weighments"][0]["actual_quantity_kg"] = 101
    with pytest.raises(ProductionExecutionError, match="exceeds reserved"):
        build_production_execution_report(record, plan, ledger)


def test_execution_rejects_reservation_from_another_order():
    plan, ledger = prepared()
    record = execution(plan)
    record["weighments"][0]["reservation_id"] = "RES-OTHER"
    with pytest.raises(ProductionExecutionError, match="outside this order"):
        build_production_execution_report(record, plan, ledger)


@pytest.mark.parametrize("field,value", [
    ("ingredient_id", "soy"),
    ("lot_id", "OTHER-LOT"),
    ("location", "Other silo"),
])
def test_execution_requires_exact_reservation_identity(field, value):
    plan, ledger = prepared()
    record = execution(plan)
    record["weighments"][0][field] = value
    with pytest.raises(ProductionExecutionError, match="does not match"):
        build_production_execution_report(record, plan, ledger)


def test_execution_rejects_duplicate_scale_ticket():
    plan, ledger = prepared()
    record = execution(plan)
    record["weighments"][1]["scale_ticket_id"] = record["weighments"][0]["scale_ticket_id"]
    with pytest.raises(ProductionExecutionError, match="Duplicate scale_ticket"):
        build_production_execution_report(record, plan, ledger)


def test_execution_rejects_weighment_outside_execution_interval():
    plan, ledger = prepared()
    record = execution(plan)
    record["weighments"][0]["measured_at"] = "2026-12-03T07:59:00+03:30"
    with pytest.raises(ProductionExecutionError, match="within the execution interval"):
        build_production_execution_report(record, plan, ledger)


def test_execution_rejects_naive_timestamps_and_negative_process_loss():
    plan, ledger = prepared()
    record = execution(plan)
    record["started_at"] = "2026-12-03T08:00:00"
    with pytest.raises(ProductionExecutionError, match="timezone-aware"):
        build_production_execution_report(record, plan, ledger)
    record = execution(plan)
    record["recorded_process_loss_kg"] = -1
    with pytest.raises(ProductionExecutionError, match="non-negative"):
        build_production_execution_report(record, plan, ledger)


def test_aborted_execution_without_weighments_releases_all_reservations():
    plan, ledger = prepared()
    record = execution(plan)
    record["status"] = "aborted"
    record["weighments"] = []
    record["finished_product_quantity_kg"] = 0
    report = build_production_execution_report(record, plan, ledger)
    assert report["execution_status"] == "aborted"
    assert report["finished_product_quantity_kg"] == 0
    assert len(report["proposed_inventory_events"]) == 2
    assert all(e["event_type"] == "reservation_release" for e in report["proposed_inventory_events"])


def test_execution_requires_the_order_reservations_to_exist_in_inventory_ledger():
    plan, ledger = prepared()
    ledger["events"] = [event for event in ledger["events"] if event["event_type"] != "reservation"]
    with pytest.raises(ProductionExecutionError, match="not persisted"):
        build_production_execution_report(execution(plan), plan, ledger)



def test_execution_rejects_reservation_persisted_for_a_different_order():
    plan, ledger = prepared()
    reservation = next(event for event in ledger["events"] if event.get("event_type") == "reservation")
    reservation["order_reference"] = "PO-OTHER"
    with pytest.raises(ProductionExecutionError, match="does not match"):
        build_production_execution_report(execution(plan), plan, ledger)


def test_execution_cannot_start_before_order_plan():
    plan, ledger = prepared()
    record = execution(plan)
    record["started_at"] = "2026-12-01T08:00:00+03:30"
    with pytest.raises(ProductionExecutionError, match="cannot precede"):
        build_production_execution_report(record, plan, ledger)
