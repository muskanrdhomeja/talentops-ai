"""Integration tests for FastAPI endpoints, auth, rate limiting, approvals, and security headers."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.config import Settings
from backend.data.store import LocalDemoStore
from backend.main import create_app


def test_health_and_security_headers(client: TestClient) -> None:
    resp = client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"
    assert resp.headers["X-Content-Type-Options"] == "nosniff"
    assert resp.headers["X-Frame-Options"] == "DENY"
    assert resp.headers["Referrer-Policy"] == "no-referrer"
    assert "X-Request-ID" in resp.headers


def test_strict_pydantic_validation(client: TestClient) -> None:
    # Negative salary rejected with 422
    resp = client.post(
        "/api/employees/salary",
        json={"employee_id": "EMP001", "new_salary": -5000, "reason": "bad"},
    )
    assert resp.status_code == 422

    # Whitespace-only chat message rejected with 422
    resp_chat = client.post("/api/chat", json={"message": "   "})
    assert resp_chat.status_code == 422

    # Non-existent employee returns 404
    resp_404 = client.post(
        "/api/employees/salary",
        json={"employee_id": "EMP999", "new_salary": 200000, "reason": "test"},
    )
    assert resp_404.status_code == 404


def test_end_to_end_human_approval_workflow(client: TestClient) -> None:
    # Queue salary update
    q_resp = client.post(
        "/api/employees/salary",
        json={"employee_id": "EMP001", "new_salary": 2_900_000, "reason": "Promotion"},
    )
    assert q_resp.status_code == 202
    approval_id = q_resp.json()["approval_id"]

    # Record MUST NOT be changed yet
    emps_before = client.get("/api/employees?query=EMP001").json()["employees"]
    assert emps_before[0]["salary"] == 2_400_000

    # Approve and execute
    app_resp = client.post(
        f"/api/approvals/{approval_id}/approve",
        json={"reviewer": "QA Lead", "note": "Verified"},
    )
    assert app_resp.status_code == 200
    assert app_resp.json()["approval"]["status"] == "approved"

    emps_after = client.get("/api/employees?query=EMP001").json()["employees"]
    assert emps_after[0]["salary"] == 2_900_000

    # Re-approving returns 409 Conflict
    dup_resp = client.post(
        f"/api/approvals/{approval_id}/approve",
        json={"reviewer": "QA Lead"},
    )
    assert dup_resp.status_code == 409


def test_duplicate_pending_approval_returns_409(client: TestClient) -> None:
    payload = {"candidate_id": "CAN101", "new_stage": "Offer", "reason": "Strong panel"}
    r1 = client.post("/api/candidates/stage", json=payload)
    assert r1.status_code == 202
    r2 = client.post("/api/candidates/stage", json=payload)
    assert r2.status_code == 409
    assert "already exists" in r2.json()["detail"].lower()


def test_auth_enforced_when_api_key_configured() -> None:
    settings = Settings(app_env="production", api_auth_key="test-secret-token-123")
    app = create_app(settings=settings, store=LocalDemoStore())
    c = TestClient(app)

    assert c.get("/api/health").status_code == 200
    assert c.get("/api/employees").status_code == 401
    assert c.get("/api/employees", headers={"X-API-Key": "wrong"}).status_code == 401
    assert c.get("/api/employees", headers={"X-API-Key": "test-secret-token-123"}).status_code == 200
    assert (
        c.get("/api/employees", headers={"Authorization": "Bearer test-secret-token-123"}).status_code
        == 200
    )


def test_rate_limit_returns_429() -> None:
    settings = Settings(app_env="test", rate_limit_requests_per_minute=2)
    app = create_app(settings=settings, store=LocalDemoStore())
    c = TestClient(app)

    assert c.post("/api/chat", json={"message": "Show funnel"}).status_code == 200
    assert c.post("/api/chat", json={"message": "Show bottlenecks"}).status_code == 200
    r3 = c.post("/api/chat", json={"message": "Show report"})
    assert r3.status_code == 429
    assert "Retry-After" in r3.headers


def test_mcp_tools_endpoint_and_csv_export(client: TestClient) -> None:
    mcp_resp = client.get("/api/mcp/tools")
    assert mcp_resp.status_code == 200
    assert mcp_resp.json()["count"] >= 9

    csv_resp = client.get("/api/reports/export/candidates.csv")
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.headers["content-type"]
    assert "CAN101" in csv_resp.text


def test_config_endpoint_never_leaks_secrets() -> None:
    settings = Settings(app_env="test", groq_api_key="gsk_super_secret_should_never_leak", api_auth_key="my_secret")
    app = create_app(settings=settings, store=LocalDemoStore())
    c = TestClient(app)
    resp = c.get("/api/config", headers={"X-API-Key": "my_secret"})
    assert resp.status_code == 200
    body = resp.text
    assert "gsk_super_secret_should_never_leak" not in body
    assert "my_secret" not in body


def test_public_demo_mode_allows_recruiters_and_protects_admin() -> None:
    settings = Settings(
        app_env="production",
        data_backend="demo",
        public_demo_mode=True,
        api_auth_key="admin-only-secret-xyz",
        public_chat_rate_limit_per_minute=2,
    )
    app = create_app(settings=settings)
    c = TestClient(app)

    # All 6 dashboard sections accessible without API key
    assert c.get("/api/overview").status_code == 200
    assert c.get("/api/candidates").status_code == 200
    assert c.get("/api/employees").status_code == 200
    assert c.get("/api/approvals").status_code == 200
    assert c.get("/api/reports/recruitment").status_code == 200
    assert c.get("/api/mcp/tools").status_code == 200
    assert c.get("/api/telemetry").status_code == 200
    assert c.get("/api/config").status_code == 200

    # Admin endpoint remains strictly locked behind API_AUTH_KEY
    assert c.get("/api/admin/telemetry").status_code == 401
    assert c.get("/api/admin/telemetry", headers={"X-API-Key": "wrong"}).status_code == 401
    assert c.get("/api/admin/telemetry", headers={"X-API-Key": "admin-only-secret-xyz"}).status_code == 200

    # Stricter public chat rate limit enforced
    assert c.post("/api/chat", json={"message": "Show funnel"}).status_code == 200
    assert c.post("/api/chat", json={"message": "Show bottlenecks"}).status_code == 200
    assert c.post("/api/chat", json={"message": "Show report"}).status_code == 429


def test_public_demo_mode_isolates_visitor_sandboxes() -> None:
    settings = Settings(
        app_env="production",
        data_backend="demo",
        public_demo_mode=True,
        api_auth_key="admin-secret-iso",
    )
    app = create_app(settings=settings)
    visitor_a = TestClient(app)
    visitor_b = TestClient(app)

    # Visitor A queues & approves deleting EMP017
    q = visitor_a.post(
        "/api/employees/delete",
        json={"employee_id": "EMP017", "reason": "Visitor A sandbox test"},
    )
    assert q.status_code == 202
    apr_id = q.json()["approval_id"]
    ap = visitor_a.post(
        f"/api/approvals/{apr_id}/approve",
        json={"reviewer": "Visitor A"},
    )
    assert ap.status_code == 200
    assert visitor_a.get("/api/employees").json()["count"] == 17

    # Visitor B must still see untouched synthetic directory and zero approvals
    assert visitor_b.get("/api/employees").json()["count"] == 18
    assert visitor_b.get("/api/approvals").json()["count"] == 0


def test_public_demo_mode_ignored_for_non_demo_backend() -> None:
    settings = Settings(
        app_env="production",
        data_backend="google_sheets",
        public_demo_mode=True,
        api_auth_key="must-still-require-key",
    )
    assert settings.effective_public_demo_mode is False
    assert settings.auth_required is True
    app = create_app(settings=settings, store=LocalDemoStore())
    c = TestClient(app)
    assert c.get("/api/employees").status_code == 401
