"""Deterministic HR & recruitment analytics, funnel metrics, and bottleneck detection."""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime
from typing import Any

from backend.schemas import (
    ACTIVE_STAGES,
    STAGE_ORDER,
    BottleneckItem,
    DepartmentMetric,
    FunnelStageMetric,
    RecruitmentReport,
    SourceMetric,
)


def _pct(numerator: float, denominator: float) -> float:
    if denominator <= 0:
        return 0.0
    return round((numerator / denominator) * 100.0, 1)


def compute_funnel_metrics(candidates: list[dict[str, Any]]) -> list[FunnelStageMetric]:
    """Compute cumulative funnel progression and average stage aging."""
    stage_index = {stage: idx for idx, stage in enumerate(STAGE_ORDER)}
    counts = {stage: 0 for stage in STAGE_ORDER}
    days_sum = {stage: 0 for stage in STAGE_ORDER}
    reached = {stage: 0 for stage in STAGE_ORDER}

    for cand in candidates:
        stage = cand.get("stage", "Applied")
        if stage in counts:
            counts[stage] += 1
            days_sum[stage] += int(cand.get("days_in_stage", 0))
            for earlier in STAGE_ORDER[: stage_index[stage] + 1]:
                reached[earlier] += 1
        elif stage == "Rejected":
            # Rejected candidates entered the top of the funnel.
            reached["Applied"] += 1

    metrics: list[FunnelStageMetric] = []
    prev_reached: int | None = None
    prev_stage: str | None = None
    for stage in STAGE_ORDER:
        stage_reached = reached[stage]
        if prev_reached is None or prev_stage is None:
            transition = "Baseline (Entered Funnel)"
            conv = 100.0
            drop_count = 0
            drop_pct = 0.0
        else:
            transition = f"{prev_stage} → {stage}"
            conv = _pct(stage_reached, prev_reached)
            drop_count = max(0, prev_reached - stage_reached)
            drop_pct = round(100.0 - conv, 1) if prev_reached > 0 else 0.0
        avg_days = round(days_sum[stage] / counts[stage], 1) if counts[stage] else 0.0
        metrics.append(
            FunnelStageMetric(
                stage=stage,
                transition=transition,
                count=counts[stage],
                reached_count=stage_reached,
                conversion_from_previous_pct=conv,
                drop_count=drop_count,
                drop_pct=drop_pct,
                avg_days_in_stage=avg_days,
            )
        )
        prev_reached = stage_reached
        prev_stage = stage
    return metrics


def compute_source_metrics(candidates: list[dict[str, Any]]) -> list[SourceMetric]:
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for cand in candidates:
        grouped[str(cand.get("source", "Unknown"))].append(cand)

    metrics: list[SourceMetric] = []
    for source, items in grouped.items():
        offers_hired = sum(1 for c in items if c.get("stage") in ("Offer", "Hired"))
        hired = sum(1 for c in items if c.get("stage") == "Hired")
        avg_score = round(sum(float(c.get("score", 0)) for c in items) / len(items), 2)
        metrics.append(
            SourceMetric(
                source=source,
                candidates=len(items),
                offers_or_hired=offers_hired,
                avg_score=avg_score,
                hire_rate_pct=_pct(hired, len(items)),
            )
        )
    metrics.sort(key=lambda m: (m.hire_rate_pct, m.avg_score, m.candidates), reverse=True)
    return metrics


def compute_department_metrics(
    candidates: list[dict[str, Any]],
    employees: list[dict[str, Any]],
) -> list[DepartmentMetric]:
    cand_by_dept: dict[str, list[dict[str, Any]]] = defaultdict(list)
    emp_by_dept: dict[str, int] = defaultdict(int)
    for cand in candidates:
        cand_by_dept[str(cand.get("department", "Unknown"))].append(cand)
    for emp in employees:
        emp_by_dept[str(emp.get("department", "Unknown"))] += 1

    all_depts = sorted(set(cand_by_dept.keys()) | set(emp_by_dept.keys()))
    metrics: list[DepartmentMetric] = []
    for dept in all_depts:
        items = cand_by_dept[dept]
        open_cands = [c for c in items if c.get("stage") in ACTIVE_STAGES]
        hired = sum(1 for c in items if c.get("stage") == "Hired")
        avg_days = (
            round(sum(int(c.get("total_days_in_pipeline", 0)) for c in items) / len(items), 1)
            if items
            else 0.0
        )
        metrics.append(
            DepartmentMetric(
                department=dept,
                open_candidates=len(open_cands),
                hired=hired,
                avg_days_in_pipeline=avg_days,
                headcount=emp_by_dept[dept],
            )
        )
    return metrics


def detect_bottlenecks(
    candidates: list[dict[str, Any]],
    stale_threshold_days: int = 10,
) -> list[BottleneckItem]:
    """Identify objective operational bottlenecks using SLA, aging, and drop-off thresholds."""
    bottlenecks: list[BottleneckItem] = []

    stale = [
        c for c in candidates if c.get("stage") in ACTIVE_STAGES and int(c.get("days_in_stage", 0)) >= stale_threshold_days
    ]
    if stale:
        roles = sorted({str(c.get("role")) for c in stale})
        bottlenecks.append(
            BottleneckItem(
                severity="high" if len(stale) >= 4 else "medium",
                category="stale_candidates",
                title=f"{len(stale)} active candidates exceed {stale_threshold_days}-day stage SLA",
                evidence=f"Affected roles: {', '.join(roles)}. Oldest wait: {max(int(c['days_in_stage']) for c in stale)} days.",
                affected_count=len(stale),
                recommendation="Run the 'Flag Stale Candidates' workflow and assign hiring manager debrief owners within 24 hours.",
            )
        )

    # Role-level Interview stall detection
    role_interview: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for c in candidates:
        if c.get("stage") == "Interview":
            role_interview[str(c.get("role"))].append(c)

    for role, items in role_interview.items():
        avg_wait = sum(int(c.get("days_in_stage", 0)) for c in items) / len(items)
        if len(items) >= 2 and avg_wait >= 8.0:
            bottlenecks.append(
                BottleneckItem(
                    severity="high",
                    category="role_stall",
                    title=f"Interview stage bottleneck for {role}",
                    evidence=f"{len(items)} candidates averaging {avg_wait:.1f} days in Interview.",
                    affected_count=len(items),
                    recommendation=f"Add backup interviewers for {role} and enforce 48-hour scorecard submission SLAs.",
                )
            )

    # Source quality / rejection concentration
    sources = compute_source_metrics(candidates)
    for src in sources:
        if src.candidates >= 5 and src.hire_rate_pct == 0.0:
            bottlenecks.append(
                BottleneckItem(
                    severity="medium",
                    category="source_quality",
                    title=f"Zero hires from high-volume channel: {src.source}",
                    evidence=f"{src.candidates} candidates, avg score {src.avg_score}/5.0, 0 hires.",
                    affected_count=src.candidates,
                    recommendation=f"Tighten screening criteria or reallocate sourcing spend from {src.source} toward Referral channels.",
                )
            )

    # High rejection ratio in a role
    by_role: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for c in candidates:
        by_role[str(c.get("role"))].append(c)
    for role, items in by_role.items():
        rejected = sum(1 for c in items if c.get("stage") == "Rejected")
        if len(items) >= 4 and _pct(rejected, len(items)) >= 30.0:
            bottlenecks.append(
                BottleneckItem(
                    severity="low",
                    category="dropoff",
                    title=f"Elevated rejection rate for {role}",
                    evidence=f"{rejected}/{len(items)} ({_pct(rejected, len(items))}%) candidates rejected.",
                    affected_count=rejected,
                    recommendation=f"Calibrate job description must-haves with hiring manager for {role}.",
                )
            )

    severity_rank = {"high": 0, "medium": 1, "low": 2}
    bottlenecks.sort(key=lambda b: (severity_rank[b.severity], -b.affected_count))
    return bottlenecks


def generate_recruitment_report(
    candidates: list[dict[str, Any]],
    employees: list[dict[str, Any]],
    data_source: str,
    stale_threshold_days: int = 10,
) -> RecruitmentReport:
    """Build a fully grounded, structured RecruitmentReport from live store records."""
    funnel = compute_funnel_metrics(candidates)
    sources = compute_source_metrics(candidates)
    departments = compute_department_metrics(candidates, employees)
    bottlenecks = detect_bottlenecks(candidates, stale_threshold_days=stale_threshold_days)

    total = len(candidates)
    active = sum(1 for c in candidates if c.get("stage") in ACTIVE_STAGES)
    hired = sum(1 for c in candidates if c.get("stage") == "Hired")
    rejected = sum(1 for c in candidates if c.get("stage") == "Rejected")
    offers = sum(1 for c in candidates if c.get("stage") == "Offer")
    stale_count = sum(
        1 for c in candidates if c.get("stage") in ACTIVE_STAGES and int(c.get("days_in_stage", 0)) >= stale_threshold_days
    )
    avg_pipeline_days = (
        round(sum(int(c.get("total_days_in_pipeline", 0)) for c in candidates) / total, 1)
        if total
        else 0.0
    )

    top_source = sources[0].source if sources else "N/A"
    top_bottleneck = bottlenecks[0].title if bottlenecks else "No critical bottlenecks detected"
    summary = (
        f"Across {total} synthetic candidates ({active} active, {hired} hired, {rejected} rejected), "
        f"average pipeline time is {avg_pipeline_days} days with {stale_count} active candidates past "
        f"the {stale_threshold_days}-day stage SLA. Top-converting source: {top_source}. "
        f"Primary bottleneck: {top_bottleneck}."
    )

    actions = [b.recommendation for b in bottlenecks[:4]]
    if not actions:
        actions.append("Maintain current interviewer SLA cadence and weekly pipeline reviews.")

    return RecruitmentReport(
        generated_at=datetime.now(UTC).isoformat(),
        data_source=data_source,
        executive_summary=summary,
        total_candidates=total,
        active_candidates=active,
        hired_count=hired,
        rejected_count=rejected,
        offer_acceptance_proxy_pct=_pct(hired, hired + offers),
        avg_time_in_pipeline_days=avg_pipeline_days,
        total_employees=len(employees),
        stale_candidates_count=stale_count,
        funnel=funnel,
        sources=sources,
        departments=departments,
        bottlenecks=bottlenecks,
        recommended_actions=actions,
    )
