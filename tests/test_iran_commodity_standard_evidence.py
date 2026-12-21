"""Edition-specific commodity standard evidence is never treated as active law."""
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_commodity_standard_evidence_is_non_enforceable_and_profile_has_no_rules():
    evidence = json.loads((ROOT / "data/historical/iran-commodity-standards-1445-800-evidence.json").read_text(encoding="utf-8"))
    profile = json.loads((ROOT / "data/iran_feed_regulations.json").read_text(encoding="utf-8"))
    assert evidence["legal_effect"] == "none"
    assert evidence["active_legal_rules_created"] == 0
    assert {item["standard_number"] for item in evidence["records"]} == {"1445", "800"}
    assert profile["rules"] == []
    assert all(item["status"] == "candidate_pending_primary_verification" for item in profile["documents"] if item["standard_number"] in {"1445", "800"})


def test_maize_evidence_preserves_as_fed_basis_and_units():
    evidence = json.loads((ROOT / "data/historical/iran-commodity-standards-1445-800-evidence.json").read_text(encoding="utf-8"))
    maize = next(item for item in evidence["records"] if item["standard_number"] == "1445")
    chemical = next(item for item in maize["evidence"] if item["topic"] == "chemical characteristics")
    assert chemical["basis"].startswith("as_fed")
    moisture = next(item for item in chemical["observations"] if item["metric"] == "moisture")
    assert moisture == {"metric": "moisture", "operator": "max", "value": 14, "unit": "%"}
    assert maize["revision"] == "3rd revision"
    assert maize["year"] == 2018


def test_soybean_meal_categories_and_processing_indicators_are_distinct():
    evidence = json.loads((ROOT / "data/historical/iran-commodity-standards-1445-800-evidence.json").read_text(encoding="utf-8"))
    soy = next(item for item in evidence["records"] if item["standard_number"] == "800")
    first_tier = next(item for item in soy["evidence"] if item["topic"] == "first-tier chemical criteria")
    protein = next(item for item in first_tier["observations"] if item["metric"] == "crude_protein")
    assert protein["reported_values"] == "with hull 42%; dehulled 46%"
    second_tier = next(item for item in soy["evidence"] if item["topic"] == "additional chemical criteria")
    assert {item["metric"] for item in second_tier["observations"]} == {
        "protein_solubility_in_KOH", "protein_dispersibility_index", "trypsin_inhibitor"
    }
    assert soy["year"] == 2015


def test_barley_standard_47_is_not_misclassified_as_feed_specification():
    profile = json.loads((ROOT / "data/iran_feed_regulations.json").read_text(encoding="utf-8"))
    barley = next(item for item in profile["documents"] if item["standard_number"] == "47")
    assert barley["document_type"] == "code_of_practice"
    assert "آیین کار تولید" in barley["title_fa"]
    assert "not a feed-grade barley specification" in barley["scope"]
    assert profile["rules"] == []


def test_mycotoxin_and_heavy_metal_evidence_stays_non_enforceable():
    evidence = json.loads((ROOT / "data/historical/iran-mycotoxin-heavy-metal-standard-evidence.json").read_text(encoding="utf-8"))
    profile = json.loads((ROOT / "data/iran_feed_regulations.json").read_text(encoding="utf-8"))
    assert evidence["legal_effect"] == "none"
    assert evidence["active_legal_rules_created"] == 0
    assert {item["standard_number"] for item in evidence["records"]} == {"5925", "12968", "6872"}
    assert profile["rules"] == []
    mycotoxin = next(item for item in evidence["records"] if item["standard_number"] == "5925")
    assert mycotoxin["revision"] == "1st revision"
    assert mycotoxin["year"] == 2020
    heavy_metals = next(item for item in evidence["records"] if item["standard_number"] == "12968")
    assert heavy_metals["revision"] == "1st revision"
    assert heavy_metals["year"] == 2021
    assert any("12% moisture" in item["observation"] for item in heavy_metals["scope_evidence"])


def test_6872_amendment_is_a_method_not_a_limit():
    evidence = json.loads((ROOT / "data/historical/iran-mycotoxin-heavy-metal-standard-evidence.json").read_text(encoding="utf-8"))
    method = next(item for item in evidence["records"] if item["standard_number"] == "6872")
    assert method["amendment"] == 1
    assert method["year"] == 2013
    assert all("maximum" not in item["topic"].lower() for item in method["scope_evidence"])
    profile = json.loads((ROOT / "data/iran_feed_regulations.json").read_text(encoding="utf-8"))
    assert profile["rules"] == []
