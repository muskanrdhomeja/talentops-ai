"""Tests for the official FastMCP server (package resolution, discovery, execution)."""

from __future__ import annotations

import json

import mcp
import pytest

from backend.approvals import ApprovalStore
from backend.data.store import LocalDemoStore
from backend.mcp_server import configure_mcp_runtime, mcp_server


def test_official_mcp_sdk_not_shadowed() -> None:
    assert "site-packages" in (mcp.__file__ or "")


@pytest.mark.asyncio
async def test_fastmcp_list_tools_and_execute(
    demo_store: LocalDemoStore,
    approval_store: ApprovalStore,
) -> None:
    configure_mcp_runtime(demo_store, approval_store)
    tools = await mcp_server.list_tools()
    tool_names = {t.name for t in tools}

    assert "search_candidates" in tool_names
    assert "search_employees" in tool_names
    assert "get_pipeline_funnel" in tool_names
    assert "identify_bottlenecks" in tool_names
    assert "generate_structured_report" in tool_names
    assert "queue_employee_deletion" in tool_names
    assert "queue_salary_update" in tool_names

    # Invoke read tool through official FastMCP call_tool interface.
    raw = await mcp_server.call_tool("search_employees", {"query": "EMP001"})
    text = raw[0][0].text if isinstance(raw, tuple) else raw[0].text
    data = json.loads(text)
    assert data["count"] == 1
    assert data["employees"][0]["employee_id"] == "EMP001"

    # Invoke mutating tool: must queue approval, NOT delete!
    del_raw = await mcp_server.call_tool("queue_employee_deletion", {"employee_id": "EMP017"})
    del_text = del_raw[0][0].text if isinstance(del_raw, tuple) else del_raw[0].text
    del_data = json.loads(del_text)
    assert del_data["status"] == "queued_for_approval"
    assert demo_store.get_employee("EMP017") is not None
    assert len(approval_store.list(status="pending")) == 1
