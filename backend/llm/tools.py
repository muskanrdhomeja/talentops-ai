"""Typed Groq function-calling tool definitions mapped to FastMCP tools."""

from __future__ import annotations

import json
import time
from typing import Any

from backend.analytics import (
    compute_funnel_metrics,
    detect_bottlenecks,
    generate_recruitment_report,
)
from backend.approvals import ApprovalStore
from backend.data.store import DataStore
from backend.schemas import ApprovalRequest, RecruitmentReport, ToolCallTrace

GROQ_TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "search_candidates",
            "description": "Search recruiting pipeline candidates by department, role, stage, source, stale flag, or free-text query.",
            "parameters": {
                "type": "object",
                "properties": {
                    "department": {"type": "string", "description": "e.g., Engineering, Product, Sales, Operations, People Ops"},
                    "role": {"type": "string", "description": "Role title substring, e.g., Backend, Designer, AI"},
                    "stage": {"type": "string", "enum": ["Applied", "Screened", "Interview", "Offer", "Hired", "Rejected"]},
                    "source": {"type": "string", "description": "e.g., Referral, LinkedIn, Job Board, Career Page, Agency"},
                    "query": {"type": "string", "description": "Free-text search across name, notes, ID, location"},
                    "stale_only": {"type": "boolean"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_employees",
            "description": "Search employee directory records by department or free-text query (name, ID, designation, city).",
            "parameters": {
                "type": "object",
                "properties": {
                    "department": {"type": "string"},
                    "query": {"type": "string"},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_pipeline_funnel",
            "description": "Get cumulative recruitment funnel counts, stage-to-stage conversion percentages, and average days per stage.",
            "parameters": {"type": "object", "properties": {}},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "identify_bottlenecks",
            "description": "Detect operational hiring bottlenecks (SLA breaches, role stalls, low-converting sources, high rejection rates).",
            "parameters": {
                "type": "object",
                "properties": {
                    "stale_threshold_days": {"type": "integer", "minimum": 3, "maximum": 90, "default": 10},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "generate_structured_report",
            "description": "Generate a full structured RecruitmentReport with KPIs, funnel, source metrics, department metrics, and recommendations.",
            "parameters": {
                "type": "object",
                "properties": {
                    "stale_threshold_days": {"type": "integer", "minimum": 3, "maximum": 90, "default": 10},
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "queue_candidate_stage_change",
            "description": "Queue a candidate stage update for HUMAN APPROVAL. Never modifies records directly.",
            "parameters": {
                "type": "object",
                "properties": {
                    "candidate_id": {"type": "string", "description": "e.g., CAN101"},
                    "new_stage": {"type": "string", "enum": ["Applied", "Screened", "Interview", "Offer", "Hired", "Rejected"]},
                    "reason": {"type": "string"},
                },
                "required": ["candidate_id", "new_stage"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "queue_salary_update",
            "description": "Queue an employee salary adjustment for HUMAN APPROVAL. Never modifies records directly.",
            "parameters": {
                "type": "object",
                "properties": {
                    "employee_id": {"type": "string", "description": "e.g., EMP001"},
                    "new_salary": {"type": "integer", "minimum": 10000, "maximum": 50000000},
                    "reason": {"type": "string"},
                },
                "required": ["employee_id", "new_salary"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "queue_employee_deletion",
            "description": "Queue deletion of an employee record for HUMAN APPROVAL. Never deletes directly.",
            "parameters": {
                "type": "object",
                "properties": {
                    "employee_id": {"type": "string", "description": "e.g., EMP017"},
                    "reason": {"type": "string"},
                },
                "required": ["employee_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "queue_flag_stale_candidates",
            "description": "Queue a batch workflow to flag all active candidates exceeding the stage SLA threshold. Requires HUMAN APPROVAL.",
            "parameters": {
                "type": "object",
                "properties": {
                    "stale_threshold_days": {"type": "integer", "minimum": 3, "maximum": 90, "default": 10},
                    "reason": {"type": "string"},
                },
            },
        },
    },
]

READ_ONLY_TOOLS = {
    "search_candidates",
    "search_employees",
    "get_pipeline_funnel",
    "identify_bottlenecks",
    "generate_structured_report",
}

APPROVAL_GATED_TOOLS = {
    "queue_candidate_stage_change",
    "queue_salary_update",
    "queue_employee_deletion",
    "queue_flag_stale_candidates",
}


def execute_tool(
    tool_name: str,
    arguments: dict[str, Any],
    store: DataStore,
    approvals: ApprovalStore,
) -> tuple[dict[str, Any], ToolCallTrace, RecruitmentReport | None, ApprovalRequest | None]:
    """Safely validate and execute one tool call, returning structured trace and side-artifacts."""
    t0 = time.perf_counter()
    report: RecruitmentReport | None = None
    approval: ApprovalRequest | None = None

    try:
        if tool_name == "search_candidates":
            items = store.list_candidates(
                department=arguments.get("department"),
                role=arguments.get("role"),
                stage=arguments.get("stage"),
                source=arguments.get("source"),
                query=arguments.get("query"),
                stale_only=bool(arguments.get("stale_only", False)),
            )
            payload: dict[str, Any] = {"count": len(items), "candidates": items}
            status_label = "executed"
            summary = f"Found {len(items)} matching candidate(s)."

        elif tool_name == "search_employees":
            items = store.list_employees(
                department=arguments.get("department"),
                query=arguments.get("query"),
            )
            payload = {"count": len(items), "employees": items}
            status_label = "executed"
            summary = f"Found {len(items)} matching employee(s)."

        elif tool_name == "get_pipeline_funnel":
            cands = store.list_candidates()
            funnel = [m.model_dump() for m in compute_funnel_metrics(cands)]
            payload = {"total_candidates": len(cands), "funnel": funnel}
            status_label = "executed"
            summary = f"Computed 5-stage funnel across {len(cands)} candidates."

        elif tool_name == "identify_bottlenecks":
            threshold = max(3, min(90, int(arguments.get("stale_threshold_days", 10))))
            items = [b.model_dump() for b in detect_bottlenecks(store.list_candidates(), threshold)]
            payload = {"count": len(items), "stale_threshold_days": threshold, "bottlenecks": items}
            status_label = "executed"
            summary = f"Identified {len(items)} operational bottleneck(s) (SLA ≥ {threshold}d)."

        elif tool_name == "generate_structured_report":
            threshold = max(3, min(90, int(arguments.get("stale_threshold_days", 10))))
            report = generate_recruitment_report(
                store.list_candidates(),
                store.list_employees(),
                data_source=store.source_name,
                stale_threshold_days=threshold,
            )
            payload = report.model_dump()
            status_label = "executed"
            summary = f"Generated structured recruitment report ({report.total_candidates} candidates)."

        elif tool_name == "queue_candidate_stage_change":
            cand_id = str(arguments.get("candidate_id", "")).strip().upper()
            new_stage = str(arguments.get("new_stage", "")).strip()
            reason = str(arguments.get("reason") or "Stage update requested via TalentOps AI")
            valid_stages = {"Applied", "Screened", "Interview", "Offer", "Hired", "Rejected"}
            if new_stage not in valid_stages:
                raise ValueError(f"Invalid stage '{new_stage}'.")
            existing = store.get_candidate(cand_id)
            if existing is None:
                raise ValueError(f"Candidate '{cand_id}' not found.")
            approval = approvals.create(
                action_type="update_candidate_stage",
                target_id=existing["candidate_id"],
                summary=f"Move {existing['name']} ({existing['candidate_id']}) from {existing['stage']} → {new_stage}",
                reason=reason,
                before_state={"stage": existing["stage"], "days_in_stage": existing["days_in_stage"]},
                proposed_payload={"candidate_id": existing["candidate_id"], "new_stage": new_stage},
            )
            payload = {"status": "queued_for_approval", "approval_id": approval.approval_id, "summary": approval.summary}
            status_label = "queued_approval"
            summary = f"Queued approval {approval.approval_id}: {approval.summary}"

        elif tool_name == "queue_salary_update":
            emp_id = str(arguments.get("employee_id", "")).strip().upper()
            new_salary = int(arguments["new_salary"])
            reason = str(arguments.get("reason") or "Salary update requested via TalentOps AI")
            if not (10_000 <= new_salary <= 50_000_000):
                raise ValueError("Salary must be between 10,000 and 50,000,000.")
            existing = store.get_employee(emp_id)
            if existing is None:
                raise ValueError(f"Employee '{emp_id}' not found.")
            approval = approvals.create(
                action_type="update_employee_salary",
                target_id=existing["employee_id"],
                summary=f"Update {existing['name']} ({existing['employee_id']}) salary: {existing['salary']:,} → {new_salary:,}",
                reason=reason,
                before_state={"salary": existing["salary"]},
                proposed_payload={"employee_id": existing["employee_id"], "new_salary": new_salary},
            )
            payload = {"status": "queued_for_approval", "approval_id": approval.approval_id, "summary": approval.summary}
            status_label = "queued_approval"
            summary = f"Queued approval {approval.approval_id}: {approval.summary}"

        elif tool_name == "queue_employee_deletion":
            emp_id = str(arguments.get("employee_id", "")).strip().upper()
            reason = str(arguments.get("reason") or "Deletion requested via TalentOps AI")
            existing = store.get_employee(emp_id)
            if existing is None:
                raise ValueError(f"Employee '{emp_id}' not found.")
            approval = approvals.create(
                action_type="delete_employee",
                target_id=existing["employee_id"],
                summary=f"Delete employee {existing['name']} ({existing['employee_id']}, {existing['department']})",
                reason=reason,
                before_state=existing,
                proposed_payload={"employee_id": existing["employee_id"]},
            )
            payload = {"status": "queued_for_approval", "approval_id": approval.approval_id, "summary": approval.summary}
            status_label = "queued_approval"
            summary = f"Queued approval {approval.approval_id}: {approval.summary}"

        elif tool_name == "queue_flag_stale_candidates":
            threshold = max(3, min(90, int(arguments.get("stale_threshold_days", 10))))
            reason = str(arguments.get("reason") or "Flag stale candidates exceeding stage SLA")
            cands = store.list_candidates()
            affected = [
                c["candidate_id"]
                for c in cands
                if c["stage"] in ("Applied", "Screened", "Interview", "Offer")
                and c["days_in_stage"] >= threshold
            ]
            approval = approvals.create(
                action_type="flag_stale_candidates",
                target_id="PIPELINE_BATCH",
                summary=f"Flag {len(affected)} active candidates idle ≥ {threshold} days",
                reason=reason,
                before_state={"currently_flagged": sum(1 for c in cands if c.get("flagged_stale"))},
                proposed_payload={"stale_threshold_days": threshold, "affected_ids": affected},
            )
            payload = {"status": "queued_for_approval", "approval_id": approval.approval_id, "summary": approval.summary}
            status_label = "queued_approval"
            summary = f"Queued approval {approval.approval_id}: {approval.summary}"

        else:
            payload = {"error": f"Unknown tool: {tool_name}"}
            status_label = "blocked"
            summary = f"Blocked unknown tool '{tool_name}'."

    except (ValueError, KeyError, TypeError) as exc:
        payload = {"error": str(exc)}
        status_label = "error"
        summary = f"Tool validation error: {exc}"

    duration_ms = round((time.perf_counter() - t0) * 1000, 2)
    trace = ToolCallTrace(
        tool_name=tool_name,
        arguments=arguments,
        status=status_label,  # type: ignore[arg-type]
        summary=summary,
        duration_ms=duration_ms,
    )
    return payload, trace, report, approval


def safe_parse_tool_args(raw_args: str | dict[str, Any]) -> dict[str, Any]:
    """Parse JSON tool arguments safely, raising ValueError on malformed JSON or non-dict."""
    if isinstance(raw_args, dict):
        return raw_args
    parsed = json.loads(raw_args or "{}")
    if not isinstance(parsed, dict):
        raise ValueError("Tool arguments must be a JSON object.")
    return parsed
