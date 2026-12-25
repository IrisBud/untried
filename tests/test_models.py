from __future__ import annotations

from untried.models import (
    RunReport,
    RunSummary,
    SettingReport,
    SourceLocation,
    TrialResult,
)


def test_run_report_json_roundtrip() -> None:
    trial = TrialResult(
        setting="PAYMENT_MODE",
        value="live",
        status="project_crash",
        test_nodeid="tests/test_billing.py::test_fee",
        selection_reason="direct_test_read",
        file="src/billing.py",
        line=13,
        exception_type="KeyError",
        message="'live'",
        duration_seconds=0.42,
    )
    setting = SettingReport(
        name="PAYMENT_MODE",
        sensitive=False,
        sensitivity_reason=None,
        safe_to_try=True,
        import_time=False,
        read_locations=(SourceLocation(file="src/billing.py", line=12),),
        reader_tests=("tests/test_billing.py::test_fee",),
        selection_reason="direct_test_read",
        observed_values=("sandbox",),
        domain_known=True,
        candidate_values=("live", "sandbox"),
        untried_values=("live",),
        trials=(trial,),
        skipped_reason=None,
    )
    summary = RunSummary.from_settings(
        settings=(setting,),
        planned_runs=1,
        executed_runs=1,
    )
    report = RunReport(
        schema_version=1,
        tool_version="0.1.0",
        project_root="/tmp/demo",
        timestamp_utc="2026-12-26T00:00:00Z",
        watch_exit_code=0,
        watch_test_count=1,
        watch_failed_count=0,
        safe_to_try=("PAYMENT_MODE",),
        block_network=True,
        max_runs=None,
        planned_trial_runs=1,
        planned_baseline_runs=1,
        settings=(setting,),
        summary=summary,
    )

    encoded = report.to_json()
    decoded = RunReport.from_json(encoded)
    assert decoded == report
    assert decoded.summary.project_crashes == 1
    assert decoded.summary.settings_with_untried == 1
