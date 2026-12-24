import pytest

from src.sample_freshness import SampleFreshnessError, evaluate_sample_freshness


def selected_samples():
    return {
        "corn": {
            "sample_id": "CORN-SAMPLE-01",
            "sampled_at": "2026-12-01",
            "analysis_report": {
                "report_id": "LAB-CORN-01",
                "analysis_date": "2026-12-03",
            },
        },
        "soy": {
            "sample_id": "SOY-SAMPLE-01",
            "sampled_at": "2026-11-25",
            "analysis_report": {
                "report_id": "LAB-SOY-01",
                "analysis_date": "2026-11-27",
            },
        },
    }


def test_selected_samples_and_reports_within_configured_window():
    report = evaluate_sample_freshness(
        selected_samples(),
        evaluation_date="2026-12-24",
        maximum_age_days=30,
    )
    assert report["selected_ingredients"]["corn"]["sample_age_days"] == 23
    assert report["selected_ingredients"]["corn"]["analysis_age_days"] == 21
    assert report["selected_ingredients"]["soy"]["status"] == "within_configured_validity_window"


def test_old_sample_is_rejected_even_if_report_date_is_recent():
    samples = selected_samples()
    samples["corn"]["sampled_at"] = "2026-10-01"
    with pytest.raises(SampleFreshnessError, match="sample.*stale"):
        evaluate_sample_freshness(
            samples, evaluation_date="2026-12-24", maximum_age_days=30
        )


def test_old_report_is_rejected_even_if_sample_is_recent():
    samples = selected_samples()
    samples["corn"]["analysis_report"]["analysis_date"] = "2026-10-01"
    with pytest.raises(SampleFreshnessError, match="report.*stale"):
        evaluate_sample_freshness(
            samples, evaluation_date="2026-12-24", maximum_age_days=30
        )


def test_future_sample_or_report_is_rejected():
    samples = selected_samples()
    samples["corn"]["sampled_at"] = "2026-12-25"
    with pytest.raises(SampleFreshnessError, match="Sample date.*future"):
        evaluate_sample_freshness(
            samples, evaluation_date="2026-12-24", maximum_age_days=30
        )
    samples = selected_samples()
    samples["corn"]["analysis_report"]["analysis_date"] = "2026-12-25"
    with pytest.raises(SampleFreshnessError, match="report date.*future"):
        evaluate_sample_freshness(
            samples, evaluation_date="2026-12-24", maximum_age_days=30
        )


@pytest.mark.parametrize("maximum_age_days", [-1, True, 1.5, "30"])
def test_age_window_must_be_nonnegative_integer(maximum_age_days):
    with pytest.raises(SampleFreshnessError, match="non-negative integer"):
        evaluate_sample_freshness(
            selected_samples(),
            evaluation_date="2026-12-24",
            maximum_age_days=maximum_age_days,
        )


def test_invalid_or_missing_report_provenance_is_rejected():
    samples = selected_samples()
    del samples["corn"]["analysis_report"]["analysis_date"]
    with pytest.raises(SampleFreshnessError, match="missing or invalid"):
        evaluate_sample_freshness(
            samples, evaluation_date="2026-12-24", maximum_age_days=30
        )


def test_empty_sample_selection_is_rejected():
    with pytest.raises(SampleFreshnessError, match="non-empty mapping"):
        evaluate_sample_freshness(
            {}, evaluation_date="2026-12-24", maximum_age_days=30
        )



def test_laboratory_report_cannot_precede_sample_collection():
    samples = selected_samples()
    samples["corn"]["analysis_report"]["analysis_date"] = "2026-11-30"
    with pytest.raises(SampleFreshnessError, match="cannot precede sample"):
        evaluate_sample_freshness(
            samples, evaluation_date="2026-12-24", maximum_age_days=30
        )
