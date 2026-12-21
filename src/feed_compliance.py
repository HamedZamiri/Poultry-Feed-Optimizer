"""Jurisdiction-aware compliance evaluation; only verified active rules are enforceable."""
from __future__ import annotations

from datetime import date
import json
import math
import numbers
from pathlib import Path
from typing import Any, Mapping

_PROFILE_PATH = Path(__file__).resolve().parents[1] / "data" / "iran_feed_regulations.json"
_ALLOWED_OPERATORS = {"max", "min", "range"}


class FeedComplianceError(ValueError):
    """Raised when a legal rule or compliance request is malformed."""


def load_iran_regulatory_profile() -> dict[str, Any]:
    try:
        profile = json.loads(_PROFILE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise FeedComplianceError(f"Could not load Iran regulatory profile: {exc}") from exc
    if profile.get("jurisdiction", {}).get("country_code") != "IR":
        raise FeedComplianceError("Regulatory profile jurisdiction must be IR.")
    return profile


def _iso_date(value: Any, label: str) -> date:
    if not isinstance(value, str):
        raise FeedComplianceError(f"{label} must be an ISO date.")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise FeedComplianceError(f"{label} must be an ISO date.") from exc


def _number(value: Any, label: str) -> float:
    if isinstance(value, bool) or not isinstance(value, numbers.Real):
        raise FeedComplianceError(f"{label} must be a finite number.")
    result = float(value)
    if not math.isfinite(result):
        raise FeedComplianceError(f"{label} must be a finite number.")
    return result


def validate_legal_rule(rule: Any) -> dict[str, Any]:
    """Validate a rule before it can be used; drafts and secondary sources are not enforceable."""
    if not isinstance(rule, Mapping):
        raise FeedComplianceError("Each legal rule must be an object.")
    required = ("rule_id", "metric_id", "operator", "unit", "ingredient_classes",
                "animal_categories", "feed_types", "source_document_id", "source_url",
                "source_type", "verification_status", "source_revision", "source_clause", "verified_on", "verified_by", "effective_from")
    missing = [key for key in required if key not in rule]
    if missing:
        raise FeedComplianceError(f"Legal rule is missing required fields: {', '.join(missing)}.")
    if rule["operator"] not in _ALLOWED_OPERATORS:
        raise FeedComplianceError("Legal rule operator must be max, min, or range.")
    if not isinstance(rule["unit"], str) or not rule["unit"].strip():
        raise FeedComplianceError("Legal rule unit is required.")
    for key in ("ingredient_classes", "animal_categories", "feed_types"):
        if not isinstance(rule[key], list) or not rule[key] or not all(isinstance(x, str) and x for x in rule[key]):
            raise FeedComplianceError(f"Legal rule {key} must be a non-empty list of strings.")
    if not isinstance(rule["source_url"], str) or not rule["source_url"].startswith("https://"):
        raise FeedComplianceError("Legal rule source_url must be HTTPS.")
    if rule["source_type"] != "official_primary":
        raise FeedComplianceError("Only official_primary sources can support an enforceable rule.")
    from urllib.parse import urlparse
    allowed_hosts = {"standard.isiri.gov.ir", "inso.gov.ir", "isiri.gov.ir", "ivo.ir", "maj.ir", "dotic.ir", "rrk.ir"}
    if urlparse(rule["source_url"]).hostname not in allowed_hosts:
        raise FeedComplianceError("source_url must belong to a recognized Iranian official authority domain.")
    for field in ("source_revision", "source_clause", "verified_by"):
        if not isinstance(rule[field], str) or not rule[field].strip():
            raise FeedComplianceError(str(field) + " is required for a verified legal rule.")
    _iso_date(rule["verified_on"], "verified_on")
    if rule["verification_status"] != "verified_active":
        raise FeedComplianceError("Only verified_active legal rules can be evaluated.")
    start = _iso_date(rule["effective_from"], "effective_from")
    end = None if rule.get("effective_to") is None else _iso_date(rule["effective_to"], "effective_to")
    if end is not None and end < start:
        raise FeedComplianceError("effective_to cannot precede effective_from.")
    if rule["operator"] == "max":
        limit = _number(rule.get("limit"), "limit")
        if limit < 0:
            raise FeedComplianceError("limit cannot be negative.")
    elif rule["operator"] == "min":
        limit = _number(rule.get("limit"), "limit")
        if limit < 0:
            raise FeedComplianceError("limit cannot be negative.")
    else:
        lower = _number(rule.get("lower_limit"), "lower_limit")
        upper = _number(rule.get("upper_limit"), "upper_limit")
        if lower < 0 or upper < lower:
            raise FeedComplianceError("range limits must be non-negative and ordered.")
    if not isinstance(rule["rule_id"], str) or not rule["rule_id"].strip():
        raise FeedComplianceError("rule_id is required.")
    if not isinstance(rule["metric_id"], str) or not rule["metric_id"].strip():
        raise FeedComplianceError("metric_id is required.")
    if not isinstance(rule["source_document_id"], str) or not rule["source_document_id"].strip():
        raise FeedComplianceError("source_document_id is required.")
    return dict(rule)


def evaluate_ingredient_compliance(
    *,
    indicators: list[Mapping[str, Any]],
    ingredient_class: str,
    animal_category: str,
    feed_type: str,
    evaluation_date: str,
    rules: list[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Compare lab indicators only with applicable verified Iranian rules.

    No rule, no result, expired rule, unit mismatch, or missing scope never becomes
    an implicit pass. This is a decision-support result, not an official release.
    """
    evaluated_on = _iso_date(evaluation_date, "evaluation_date")
    if not isinstance(indicators, list):
        raise FeedComplianceError("indicators must be a list.")
    profile = load_iran_regulatory_profile()
    candidate_rules = profile.get("rules", []) if rules is None else rules
    if not isinstance(candidate_rules, list):
        raise FeedComplianceError("rules must be a list.")
    validated_rules = [validate_legal_rule(rule) for rule in candidate_rules]
    results = []
    warnings = []
    indicator_index = {}
    for indicator in indicators:
        if not isinstance(indicator, Mapping):
            raise FeedComplianceError("Each indicator must be an object.")
        metric_id = indicator.get("metric_id")
        if not isinstance(metric_id, str):
            raise FeedComplianceError("Each indicator requires metric_id.")
        if metric_id in indicator_index:
            raise FeedComplianceError(f"Duplicate indicator result '{metric_id}'.")
        indicator_index[metric_id] = indicator

    for rule in validated_rules:
        if ingredient_class not in rule["ingredient_classes"]:
            continue
        if animal_category not in rule["animal_categories"]:
            continue
        if feed_type not in rule["feed_types"]:
            continue
        start = date.fromisoformat(rule["effective_from"])
        end = None if rule.get("effective_to") is None else date.fromisoformat(rule["effective_to"])
        if evaluated_on < start or (end is not None and evaluated_on > end):
            continue
        observed = indicator_index.get(rule["metric_id"])
        if observed is None:
            results.append({"rule_id": rule["rule_id"], "metric_id": rule["metric_id"], "status": "missing_test"})
            warnings.append(f"Required result missing for {rule['metric_id']} under rule {rule['rule_id']}.")
            continue
        if observed.get("unit") != rule["unit"]:
            results.append({"rule_id": rule["rule_id"], "metric_id": rule["metric_id"], "status": "unit_mismatch"})
            warnings.append(f"Unit mismatch for {rule['metric_id']}; no conversion was attempted.")
            continue
        value = _number(observed.get("value"), f"{rule['metric_id']}.value")
        if value < 0:
            raise FeedComplianceError(f"{rule['metric_id']}.value cannot be negative.")
        if rule["operator"] == "max":
            passed = value <= float(rule["limit"])
        elif rule["operator"] == "min":
            passed = value >= float(rule["limit"])
        else:
            passed = float(rule["lower_limit"]) <= value <= float(rule["upper_limit"])
        results.append({
            "rule_id": rule["rule_id"], "metric_id": rule["metric_id"], "value": value,
            "unit": rule["unit"], "status": "conforming" if passed else "nonconforming",
            "operator": rule["operator"], "limit": rule.get("limit"),
            "lower_limit": rule.get("lower_limit"), "upper_limit": rule.get("upper_limit"),
            "source_document_id": rule["source_document_id"], "source_url": rule["source_url"],
        })

    if not results:
        warnings.append("No verified, active Iranian legal rule matched this ingredient/species/feed scope and evaluation date.")
        overall = "not_assessed"
    elif any(item["status"] == "nonconforming" for item in results):
        overall = "nonconforming"
    elif any(item["status"] in {"missing_test", "unit_mismatch"} for item in results):
        overall = "requires_review"
    else:
        overall = "conforming_to_evaluated_rules"
    warnings.append("This software result is decision support only and is not an official regulatory release or feed-safety certification.")
    return {
        "jurisdiction": "IR",
        "profile_id": profile["jurisdiction"]["profile_id"],
        "evaluation_date": evaluation_date,
        "ingredient_class": ingredient_class,
        "animal_category": animal_category,
        "feed_type": feed_type,
        "overall_status": overall,
        "rule_results": results,
        "warnings": warnings,
    }
