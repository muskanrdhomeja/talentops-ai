"""Automated pytest assertion running the systematic LLM/agent evaluation suite."""

from __future__ import annotations

from backend.evals.runner import run_eval_suite


def test_systematic_eval_suite_passes() -> None:
    report = run_eval_suite()
    assert report["total_cases"] >= 15
    assert report["failed_cases"] == 0, f"Failed eval cases: {[r for r in report['results'] if not r['passed']]}"
    assert report["pass_rate_pct"] == 100.0
