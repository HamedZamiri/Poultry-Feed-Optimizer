"""Configurable freshness checks for selected ingredient sample evidence."""
from __future__ import annotations

from datetime import date
from typing import Any, Mapping


class SampleFreshnessError(ValueError):
    """Raised when selected sample or laboratory evidence is stale or invalid."""


def evaluate_sample_freshness(
    selected_samples: Mapping[str, Mapping[str, Any]],
    *,
    evaluation_date: str,
    maximum_age_days: int,
) -> dict[str, Any]:
    """Evaluate sample collection and report dates against an explicit age window.

    The configured window is an operator-controlled policy, not a universal
    scientific shelf-life or legal limit. Both sample collection and report
    dates are checked; no date is inferred or replaced.
    """
    if not isinstance(selected_samples, Mapping) or not selected_samples:
        raise SampleFreshnessError("selected_samples must be a non-empty mapping.")
    if not isinstance(evaluation_date, str):
        raise SampleFreshnessError("evaluation_date must be an explicit ISO date.")
    try:
        evaluated = date.fromisoformat(evaluation_date)
    except ValueError as exc:
        raise SampleFreshnessError("evaluation_date must be a valid ISO date.") from exc
    if isinstance(maximum_age_days, bool) or not isinstance(maximum_age_days, int) or maximum_age_days < 0:
        raise SampleFreshnessError("maximum_age_days must be a non-negative integer.")

    selected: dict[str, Any] = {}
    for ingredient_id, sample in selected_samples.items():
        if not isinstance(ingredient_id, str) or not ingredient_id.strip() or not isinstance(sample, Mapping):
            raise SampleFreshnessError("Each selected sample must be a mapping keyed by a non-empty ingredient ID.")
        try:
            sampled = date.fromisoformat(sample["sampled_at"])
            report = sample["analysis_report"]
            if not isinstance(report, Mapping):
                raise TypeError("analysis_report must be a mapping")
            analyzed = date.fromisoformat(report["analysis_date"])
            report_id = report["report_id"]
            sample_id = sample["sample_id"]
        except (KeyError, TypeError, ValueError) as exc:
            raise SampleFreshnessError(
                f"Sample date, sample ID, or laboratory report provenance is missing or invalid for {ingredient_id}."
            ) from exc
        if not isinstance(report_id, str) or not report_id.strip() or not isinstance(sample_id, str) or not sample_id.strip():
            raise SampleFreshnessError(f"Sample ID and laboratory report ID are required for {ingredient_id}.")
        if analyzed < sampled:
            raise SampleFreshnessError(
                f"Laboratory report date for {ingredient_id} cannot precede sample collection."
            )
        sample_age = (evaluated - sampled).days
        report_age = (evaluated - analyzed).days
        if sample_age < 0:
            raise SampleFreshnessError(
                f"Sample date for {ingredient_id} is in the future relative to evaluation_date."
            )
        if report_age < 0:
            raise SampleFreshnessError(
                f"Laboratory report date for {ingredient_id} is in the future relative to evaluation_date."
            )
        if sample_age > maximum_age_days:
            raise SampleFreshnessError(
                f"Selected laboratory sample for {ingredient_id} is stale ({sample_age} days old; maximum allowed is {maximum_age_days} days)."
            )
        if report_age > maximum_age_days:
            raise SampleFreshnessError(
                f"Laboratory report for {ingredient_id} is stale ({report_age} days old; maximum allowed is {maximum_age_days} days)."
            )
        selected[ingredient_id] = {
            "sample_id": sample_id,
            "sampled_at": sampled.isoformat(),
            "sample_age_days": sample_age,
            "analysis_report_id": report_id,
            "analysis_date": analyzed.isoformat(),
            "analysis_age_days": report_age,
            "status": "within_configured_validity_window",
        }
    return {
        "evaluation_date": evaluated.isoformat(),
        "maximum_age_days": maximum_age_days,
        "selected_ingredients": selected,
        "policy_notice": (
            "The age window is an explicit operator-configured control, not a universal scientific shelf-life "
            "or Iranian legal limit. Both sample collection and laboratory report dates were checked."
        ),
    }
