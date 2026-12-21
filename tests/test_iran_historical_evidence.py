"""Historical Iranian aflatoxin evidence stays separate from enforceable rules."""
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_historical_evidence_is_explicitly_non_legal_and_never_activated():
    evidence = json.loads((ROOT / "data/historical/iran-aflatoxin-5925-secondary-evidence.json").read_text(encoding="utf-8"))
    profile = json.loads((ROOT / "data/iran_feed_regulations.json").read_text(encoding="utf-8"))
    assert evidence["legal_effect"] == "none"
    assert evidence["status"] == "historical_secondary_research_only"
    assert evidence["records"]
    assert profile["rules"] == []
    assert all(record["source_id"] in {source["source_id"] for source in evidence["sources"]} for record in evidence["records"])


def test_historical_limits_preserve_source_units_and_nonnegative_values():
    evidence = json.loads((ROOT / "data/historical/iran-aflatoxin-5925-secondary-evidence.json").read_text(encoding="utf-8"))
    for record in evidence["records"]:
        assert record["limits"]
        for limit in record["limits"]:
            assert limit["unit"] in {"ng/g", "ppb"}
            assert isinstance(limit["value"], (int, float))
            assert limit["value"] >= 0


def test_maize_historical_discrepancy_is_documented_not_resolved_by_guess():
    evidence = json.loads((ROOT / "data/historical/iran-aflatoxin-5925-secondary-evidence.json").read_text(encoding="utf-8"))
    conflict = next(item for item in evidence["known_discrepancies"] if item["discrepancy_id"] == "maize_total_aflatoxins_2011_vs_2015")
    assert "official edition/revision" in conflict["resolution"]
