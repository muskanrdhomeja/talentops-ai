"""Real Model Context Protocol (MCP) server using the official `mcp` SDK (FastMCP).

Run standalone over stdio for MCP-compatible hosts (Claude Desktop, Cursor, MCP Inspector):
    python -m backend.mcp_server

Or inspect/invoke tools in-process from FastAPI via `mcp_server.list_tools()` and `call_tool()`.
"""

from __future__ import annotations

import json
from typing import Any

from mcp.server.fastmcp import FastMCP

from backend.analytics import (
    compute_funnel_metrics,
    detect_bottlenecks,
    generate_recruitment_report,
)
from backend.approvals import ApprovalAlreadyPendingError, ApprovalStore
from backend.data.store import DataStore, LocalDemoStore

# Shared runtime bindings (replaced by FastAPI lifespan/app initialization when mounted).
_runtime_store: DataStore = LocalDemoStore()
_runtime_approvals: ApprovalStore = ApprovalStore()


def configure_mcp_runtime(store: DataStore, approvals: ApprovalStore) -> None:
    """Bind the FastMCP server to the active DataStore and ApprovalStore."""
    global _runtime_store, _runtime_approvals
    _runtime_store = store
    _runtime_approvals = approvals


mcp_server = FastMCP(
    name="TalentOps AI MCP Server",
    instructions=(
        "HR & Recruitment workflow tools backed by synthetic demo data (or optional Google Sheets). "
        "Read and analytics tools execute directly. All write/delete tools queue a human approval "
        "request and NEVER mutate records silently."
    ),
)


def _dump(data: Any) -> str:
    return json.dumps(data, indent=2, default=str)


@mcp_server.tool()
def search_candidates(
    department: str | None = None,
    role: str | None = None,
    stage: str | None = None,
    source: str | None = None,
    query: str | None = None,
    stale_only: bool = False,
) -> str:
    """Search candidate pipeline records with optional filters (department, role, stage, source, text query)."""
    results = _runtime_store.list_candidates(
        department=department,
        role=role,
        stage=stage,
        source=source,
        query=query,
        stale_only=stale_only,
    )
    return _dump({"count": len(results), "candidates": results})


@mcp_server.tool()
def search_employees(
    department: str | None = None,
    query: str | None = None,
) -> str:
    """Search employee directory records by department or free-text query."""
    results = _runtime_store.list_employees(department=department, query=query)
    return _dump({"count": len(results), "employees": results})


@mcp_server.tool()
def get_pipeline_funnel() -> str:
    """Compute cumulative recruitment funnel counts, stage conversion rates, and average days in stage."""
    candidates = _runtime_store.list_candidates()
    funnel = [m.model_dump() for m in compute_funnel_metrics(candidates)]
    return _dump({"total_candidates": len(candidates), "funnel": funnel})


@mcp_server.tool()
def identify_bottlenecks(stale_threshold_days: int = 10) -> str:
    """Detect operational hiring bottlenecks (SLA breaches, stalled roles, weak sources, drop-offs)."""
    candidates = _runtime_store.list_candidates()
    items = [
        b.model_dump()
        for b in detect_bottlenecks(candidates, stale_threshold_days=stale_threshold_days)
    ]
    return _dump({"count": len(items), "bottlenecks": items})


@mcp_server.tool()
def generate_structured_report(stale_threshold_days: int = 10) -> str:
    """Generate a complete structured RecruitmentReport with funnel, sources, departments, and bottlenecks."""
    report = generate_recruitment_report(
        candidates=_runtime_store.list_candidates(),
        employees=_runtime_store.list_employees(),
        data_source=_runtime_store.source_name,
        stale_threshold_days=stale_threshold_days,
    )
    return report.model_dump_json(indent=2)


@mcp_server.tool()
def queue_candidate_stage_change(
    candidate_id: str,
    new_stage: str,
    reason: str = "Agent-recommended stage update",
) -> str:
    """Queue a candidate stage update for HUMAN APPROVAL (does not modify the record directly)."""
    valid_stages = {"Applied", "Screened", "Interview", "Offer", "Hired", "Rejected"}
    if new_stage not in valid_stages:
        return _dump({"error": f"Invalid stage '{new_stage}'. Allowed: {sorted(valid_stages)}"})
    existing = _runtime_store.get_candidate(candidate_id)
    if existing is None:
        return _dump({"error": f"Candidate {candidate_id} not found."})
    try:
        req = _runtime_approvals.create(
            action_type="update_candidate_stage",
            target_id=existing["candidate_id"],
            summary=f"Move {existing['name']} ({existing['candidate_id']}) from {existing['stage']} → {new_stage}",
            reason=reason,
            before_state={"stage": existing["stage"], "days_in_stage": existing["days_in_stage"]},
            proposed_payload={"candidate_id": existing["candidate_id"], "new_stage": new_stage},
        )
    except ApprovalAlreadyPendingError as exc:
        return _dump({"error": str(exc)})
    return _dump({"status": "queued_for_approval", "approval": req.model_dump()})


@mcp_server.tool()
def queue_salary_update(
    employee_id: str,
    new_salary: int,
    reason: str = "Agent-recommended compensation adjustment",
) -> str:
    """Queue an employee salary change for HUMAN APPROVAL (does not modify the record directly)."""
    if not (10_000 <= new_salary <= 50_000_000):
        return _dump({"error": "Salary must be between 10,000 and 50,000,000."})
    existing = _runtime_store.get_employee(employee_id)
    if existing is None:
        return _dump({"error": f"Employee {employee_id} not found."})
    try:
        req = _runtime_approvals.create(
            action_type="update_employee_salary",
            target_id=existing["employee_id"],
            summary=f"Update {existing['name']} ({existing['employee_id']}) salary: {existing['salary']:,} → {new_salary:,}",
            reason=reason,
            before_state={"salary": existing["salary"]},
            proposed_payload={"employee_id": existing["employee_id"], "new_salary": new_salary},
        )
    except ApprovalAlreadyPendingError as exc:
        return _dump({"error": str(exc)})
    return _dump({"status": "queued_for_approval", "approval": req.model_dump()})


@mcp_server.tool()
def queue_employee_deletion(
    employee_id: str,
    reason: str = "Record cleanup requested via assistant",
) -> str:
    """Queue an employee record deletion for HUMAN APPROVAL (never deletes directly)."""
    existing = _runtime_store.get_employee(employee_id)
    if existing is None:
        return _dump({"error": f"Employee {employee_id} not found."})
    try:
        req = _runtime_approvals.create(
            action_type="delete_employee",
            target_id=existing["employee_id"],
            summary=f"Delete employee {existing['name']} ({existing['employee_id']}, {existing['department']})",
            reason=reason,
            before_state=existing,
            proposed_payload={"employee_id": existing["employee_id"]},
        )
    except ApprovalAlreadyPendingError as exc:
        return _dump({"error": str(exc)})
    return _dump({"status": "queued_for_approval", "approval": req.model_dump()})


@mcp_server.tool()
def queue_flag_stale_candidates(
    stale_threshold_days: int = 10,
    reason: str = "Automate stale pipeline triage",
) -> str:
    """Queue a batch workflow to flag active candidates stuck past the SLA threshold (requires HUMAN APPROVAL)."""
    if not (3 <= stale_threshold_days <= 90):
        return _dump({"error": "stale_threshold_days must be between 3 and 90."})
    candidates = _runtime_store.list_candidates()
    affected = [
        c["candidate_id"]
        for c in candidates
        if c["stage"] in ("Applied", "Screened", "Interview", "Offer")
        and c["days_in_stage"] >= stale_threshold_days
    ]
    try:
        req = _runtime_approvals.create(
            action_type="flag_stale_candidates",
            target_id="PIPELINE_BATCH",
            summary=f"Flag {len(affected)} active candidates idle ≥ {stale_threshold_days} days",
            reason=reason,
            before_state={"currently_flagged": sum(1 for c in candidates if c.get("flagged_stale"))},
            proposed_payload={"stale_threshold_days": stale_threshold_days, "affected_ids": affected},
        )
    except ApprovalAlreadyPendingError as exc:
        return _dump({"error": str(exc)})
    return _dump({"status": "queued_for_approval", "approval": req.model_dump()})


if __name__ == "__main__":
    mcp_server.run(transport="stdio")
