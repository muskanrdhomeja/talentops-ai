"""Tests for deterministic funnel analytics, bottlenecks, and structured reports."""

from __future__ import annotations

from backend.analytics import (
    compute_funnel_metrics,
    compute_source_metrics,
    detect_bottlenecks,
    generate_recruitment_report,
)
from backend.data.store import LocalDemoStore
from backend.schemas import RecruitmentReport


def test_funnel_is_monotonic(demo_store: LocalDemoStore) -> None:
    funnel = compute_funnel_metrics(demo_store.list_candidates())
    assert [s.stage for s in funnel] == ["Applied", "Screened", "Interview", "Offer", "Hired"]
    reached = [s.reached_count for s in funnel]
    assert reached == sorted(reached, reverse=True)
    assert funnel[0].reached_count == len(demo_store.list_candidates())

    by_stage = {s.stage: s for s in funnel}
    assert by_stage["Screened"].transition == "Applied → Screened"
    assert by_stage["Screened"].conversion_from_previous_pct == 64.3
    assert by_stage["Screened"].drop_count == 10
    assert by_stage["Interview"].transition == "Screened → Interview"
    assert by_stage["Interview"].conversion_from_previous_pct == 77.8
    assert by_stage["Offer"].transition == "Interview → Offer"
    assert by_stage["Offer"].conversion_from_previous_pct == 50.0
    assert by_stage["Hired"].transition == "Offer → Hired"
    assert by_stage["Hired"].conversion_from_previous_pct == 57.1


def test_source_metrics_and_referral_strength(demo_store: LocalDemoStore) -> None:
    sources = compute_source_metrics(demo_store.list_candidates())
    assert len(sources) >= 4
    referral = next(s for s in sources if s.source == "Referral")
    assert referral.hire_rate_pct > 0


def test_bottlenecks_detect_seeded_issues(demo_store: LocalDemoStore) -> None:
    bottlenecks = detect_bottlenecks(demo_store.list_candidates(), stale_threshold_days=10)
    categories = {b.category for b in bottlenecks}
    assert "stale_candidates" in categories
    assert "role_stall" in categories


def test_structured_report_validates_schema(demo_store: LocalDemoStore) -> None:
    report = generate_recruitment_report(
        demo_store.list_candidates(),
        demo_store.list_employees(),
        data_source=demo_store.source_name,
    )
    round_trip = RecruitmentReport.model_validate(report.model_dump())
    assert round_trip.total_candidates == 28
    assert round_trip.total_employees == 18
    assert len(round_trip.recommended_actions) >= 1
