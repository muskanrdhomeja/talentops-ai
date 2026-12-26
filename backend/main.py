"""FastAPI backend for TalentOps AI — Agentic HR & Recruitment Workflow Assistant."""

from __future__ import annotations

import csv
import io
import logging
import time
import uuid
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, FastAPI, HTTPException, Query, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from backend.analytics import (
    compute_department_metrics,
    compute_funnel_metrics,
    compute_source_metrics,
    detect_bottlenecks,
    generate_recruitment_report,
)
from backend.approvals import (
    ApprovalAlreadyPendingError,
    ApprovalAlreadyResolvedError,
    ApprovalNotFoundError,
    ApprovalStore,
)
from backend.config import Settings, get_settings
from backend.data.google_sheets import GoogleSheetsStore
from backend.data.store import (
    DataStore,
    DataStoreError,
    DuplicateRecordError,
    LocalDemoStore,
    RecordNotFoundError,
)
from backend.evals.runner import run_eval_suite
from backend.llm.groq_client import TalentOpsAgent
from backend.logging_config import configure_logging
from backend.mcp_server import configure_mcp_runtime, mcp_server
from backend.schemas import (
    ApprovalDecision,
    ApprovalRequest,
    ApprovalStatus,
    CandidateCreate,
    CandidateStageUpdatePayload,
    ChatRequest,
    ChatResponse,
    EmployeeCreate,
    EmployeeDeletePayload,
    RecruitmentReport,
    SalaryUpdatePayload,
    WorkflowActionRequest,
)
from backend.security import (
    enforce_rate_limit,
    sanitize_row_for_export,
    verify_admin_api_key,
    verify_api_key,
)
from backend.sessions import SESSION_COOKIE_NAME, SessionSandboxManager
from backend.telemetry import TelemetryTracker

logger = logging.getLogger(__name__)


def _build_store(settings: Settings) -> DataStore:
    if settings.data_backend == "google_sheets":
        try:
            return GoogleSheetsStore(
                sheet_id=settings.google_sheet_id,
                credentials_path=settings.google_credentials_path,
            )
        except DataStoreError as exc:
            logger.warning("Google Sheets unavailable (%s); falling back to LocalDemoStore.", exc)
    return LocalDemoStore()


def create_app(
    settings: Settings | None = None,
    store: DataStore | None = None,
    groq_client: Any = None,
) -> FastAPI:
    """Create and configure the TalentOps AI FastAPI application."""
    cfg = settings or get_settings()
    configure_logging(cfg.log_level)

    active_store = store or _build_store(cfg)
    approvals = ApprovalStore()
    telemetry = TelemetryTracker(daily_token_budget=cfg.daily_token_budget)
    agent = TalentOpsAgent(
        settings=cfg,
        store=active_store,
        approvals=approvals,
        telemetry=telemetry,
        groq_client=groq_client,
    )
    sessions = (
        SessionSandboxManager(cfg, global_telemetry=telemetry, groq_client=groq_client)
        if cfg.effective_public_demo_mode
        else None
    )
    configure_mcp_runtime(active_store, approvals)

    app = FastAPI(
        title="TalentOps AI API",
        description=(
            "Agentic HR & Recruitment Workflow Assistant featuring Groq LLM tool calling, "
            "an official FastMCP server, human-in-the-loop approvals, and systematic evaluations."
        ),
        version=cfg.app_version,
    )

    # Expose runtime components for tests/inspection.
    app.state.settings = cfg
    app.state.store = active_store
    app.state.approvals = approvals
    app.state.telemetry = telemetry
    app.state.agent = agent
    app.state.sessions = sessions

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "X-API-Key", "Authorization"],
    )

    def _ctx(request: Request) -> tuple[DataStore, ApprovalStore, TelemetryTracker, TalentOpsAgent]:
        """Resolve per-visitor isolated sandbox in public demo mode, else shared runtime."""
        if sessions is None:
            return active_store, approvals, telemetry, agent
        sess = getattr(request.state, "visitor_session", None)
        if sess is None:
            sess, is_new = sessions.get_or_create(request.cookies.get(SESSION_COOKIE_NAME))
            request.state.visitor_session = sess
            request.state.set_session_cookie = is_new
        return sess.store, sess.approvals, sess.telemetry, sess.agent

    @app.middleware("http")
    async def security_and_logging_middleware(request: Request, call_next: Any) -> Any:
        request_id = uuid.uuid4().hex[:12]
        t0 = time.perf_counter()

        if sessions is not None and request.url.path.startswith("/api/"):
            sess, is_new = sessions.get_or_create(request.cookies.get(SESSION_COOKIE_NAME))
            request.state.visitor_session = sess
            request.state.set_session_cookie = is_new

        response = await call_next(request)
        latency_ms = round((time.perf_counter() - t0) * 1000, 1)

        if getattr(request.state, "set_session_cookie", False):
            sess = request.state.visitor_session
            forwarded_proto = request.headers.get("x-forwarded-proto", "").lower()
            is_https = forwarded_proto == "https" or request.url.scheme == "https"
            response.set_cookie(
                key=SESSION_COOKIE_NAME,
                value=sess.session_id,
                httponly=True,
                samesite="lax",
                secure=cfg.is_production and is_https,
                max_age=cfg.demo_session_ttl_seconds,
                path="/",
            )

        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"

        logger.info(
            "http_request",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "latency_ms": latency_ms,
            },
        )
        return response

    @app.exception_handler(DataStoreError)
    async def datastore_error_handler(_: Request, exc: DataStoreError) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_502_BAD_GATEWAY,
            content={"detail": str(exc)},
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_: Request, exc: Exception) -> JSONResponse:
        logger.exception("Unhandled server error: %s", type(exc).__name__)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={"detail": "An unexpected internal error occurred."},
        )

    # ---- Health & Configuration ----
    @app.get("/api/health", tags=["System"])
    def health(request: Request) -> dict[str, Any]:
        _, sess_approvals, _, _ = _ctx(request)
        return {
            "status": "ok",
            "app": cfg.app_name,
            "version": cfg.app_version,
            "data_source": active_store.source_name,
            "groq_mode": "groq_live" if cfg.has_groq_key else "local_demo_fallback",
            "public_demo_mode": cfg.effective_public_demo_mode,
            "auth_mode": "public_demo_sandbox" if cfg.effective_public_demo_mode else "api_key_required",
            "pending_approvals": len(sess_approvals.list(status="pending")),
        }

    @app.get("/api/config", tags=["System"], dependencies=[Depends(verify_api_key)])
    def public_config() -> dict[str, Any]:
        return cfg.safe_public_config()

    @app.get("/api/telemetry", tags=["System"], dependencies=[Depends(verify_api_key)])
    def get_telemetry(request: Request) -> dict[str, Any]:
        _, _, sess_telemetry, _ = _ctx(request)
        return sess_telemetry.snapshot()

    @app.get("/api/admin/telemetry", tags=["Admin"], dependencies=[Depends(verify_admin_api_key)])
    def get_admin_telemetry() -> dict[str, Any]:
        return {
            "global": telemetry.snapshot(),
            "active_demo_sessions": sessions.active_count() if sessions is not None else 0,
        }

    # ---- Dashboard Overview & Reports ----
    @app.get("/api/overview", tags=["Analytics"], dependencies=[Depends(verify_api_key)])
    def get_overview(
        request: Request,
        stale_threshold_days: int = Query(default=10, ge=3, le=90),
    ) -> dict[str, Any]:
        sess_store, sess_approvals, _, _ = _ctx(request)
        candidates = sess_store.list_candidates()
        employees = sess_store.list_employees()
        report = generate_recruitment_report(
            candidates, employees, sess_store.source_name, stale_threshold_days
        )
        return {
            "report": report,
            "funnel": compute_funnel_metrics(candidates),
            "sources": compute_source_metrics(candidates),
            "departments": compute_department_metrics(candidates, employees),
            "bottlenecks": detect_bottlenecks(candidates, stale_threshold_days),
            "pending_approvals_count": len(sess_approvals.list(status="pending")),
            "groq_mode": "groq_live" if cfg.has_groq_key else "local_demo_fallback",
        }

    @app.get(
        "/api/reports/recruitment",
        response_model=RecruitmentReport,
        tags=["Analytics"],
        dependencies=[Depends(verify_api_key)],
    )
    def get_recruitment_report(
        request: Request,
        stale_threshold_days: int = Query(default=10, ge=3, le=90),
    ) -> RecruitmentReport:
        sess_store, _, _, _ = _ctx(request)
        return generate_recruitment_report(
            sess_store.list_candidates(),
            sess_store.list_employees(),
            sess_store.source_name,
            stale_threshold_days,
        )

    @app.get(
        "/api/reports/export/candidates.csv",
        tags=["Analytics"],
        dependencies=[Depends(verify_api_key)],
    )
    def export_candidates_csv(request: Request) -> StreamingResponse:
        sess_store, _, _, _ = _ctx(request)
        rows = [sanitize_row_for_export(c) for c in sess_store.list_candidates()]
        buf = io.StringIO()
        if rows:
            writer = csv.DictWriter(buf, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)
        buf.seek(0)
        return StreamingResponse(
            iter([buf.getvalue()]),
            media_type="text/csv",
            headers={
                "Content-Disposition": 'attachment; filename="talentops_candidates_synthetic.csv"'
            },
        )

    # ---- Candidates & Employees (Reads direct, Writes queue Human Approval!) ----
    @app.get("/api/candidates", tags=["Pipeline"], dependencies=[Depends(verify_api_key)])
    def list_candidates(
        request: Request,
        department: str | None = None,
        role: str | None = None,
        stage: str | None = None,
        source: str | None = None,
        query: str | None = None,
        stale_only: bool = False,
    ) -> dict[str, Any]:
        sess_store, _, _, _ = _ctx(request)
        items = sess_store.list_candidates(department, role, stage, source, query, stale_only)
        return {"count": len(items), "candidates": items}

    def _create_approval_or_409(target_approvals: ApprovalStore, **kwargs: Any) -> ApprovalRequest:
        try:
            return target_approvals.create(**kwargs)
        except ApprovalAlreadyPendingError as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=str(exc),
            ) from exc

    @app.post(
        "/api/candidates",
        status_code=status.HTTP_202_ACCEPTED,
        response_model=ApprovalRequest,
        tags=["Pipeline"],
        dependencies=[Depends(verify_api_key)],
    )
    def queue_add_candidate(request: Request, payload: CandidateCreate) -> ApprovalRequest:
        sess_store, sess_approvals, _, _ = _ctx(request)
        if sess_store.get_candidate(payload.candidate_id) is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Candidate {payload.candidate_id} already exists.",
            )
        return _create_approval_or_409(
            sess_approvals,
            action_type="add_candidate",
            target_id=payload.candidate_id,
            summary=f"Add candidate {payload.name} ({payload.candidate_id}) for {payload.role}",
            reason="Submitted via TalentOps AI Pipeline dashboard",
            proposed_payload=payload.model_dump(),
            requested_by="HR Ops Dashboard",
        )

    @app.post(
        "/api/candidates/stage",
        status_code=status.HTTP_202_ACCEPTED,
        response_model=ApprovalRequest,
        tags=["Pipeline"],
        dependencies=[Depends(verify_api_key)],
    )
    def queue_update_candidate_stage(
        request: Request,
        payload: CandidateStageUpdatePayload,
    ) -> ApprovalRequest:
        sess_store, sess_approvals, _, _ = _ctx(request)
        existing = sess_store.get_candidate(payload.candidate_id)
        if existing is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Candidate {payload.candidate_id} not found.",
            )
        return _create_approval_or_409(
            sess_approvals,
            action_type="update_candidate_stage",
            target_id=existing["candidate_id"],
            summary=f"Move {existing['name']} ({existing['candidate_id']}) from {existing['stage']} → {payload.new_stage}",
            reason=payload.reason,
            before_state={"stage": existing["stage"], "days_in_stage": existing["days_in_stage"]},
            proposed_payload=payload.model_dump(),
            requested_by="HR Ops Dashboard",
        )

    @app.post(
        "/api/workflows/flag-stale",
        status_code=status.HTTP_202_ACCEPTED,
        response_model=ApprovalRequest,
        tags=["Workflows"],
        dependencies=[Depends(verify_api_key)],
    )
    def queue_flag_stale(request: Request, payload: WorkflowActionRequest) -> ApprovalRequest:
        sess_store, sess_approvals, _, _ = _ctx(request)
        cands = sess_store.list_candidates()
        affected = [
            c["candidate_id"]
            for c in cands
            if c["stage"] in ("Applied", "Screened", "Interview", "Offer")
            and c["days_in_stage"] >= payload.stale_threshold_days
        ]
        return _create_approval_or_409(
            sess_approvals,
            action_type="flag_stale_candidates",
            target_id="PIPELINE_BATCH",
            summary=f"Flag {len(affected)} candidates idle ≥ {payload.stale_threshold_days} days",
            reason="Automated stale-pipeline hygiene workflow",
            before_state={"currently_flagged": sum(1 for c in cands if c.get("flagged_stale"))},
            proposed_payload={
                "stale_threshold_days": payload.stale_threshold_days,
                "affected_ids": affected,
            },
            requested_by=payload.requested_by,
        )

    @app.get("/api/employees", tags=["Employees"], dependencies=[Depends(verify_api_key)])
    def list_employees(
        request: Request,
        department: str | None = None,
        query: str | None = None,
    ) -> dict[str, Any]:
        sess_store, _, _, _ = _ctx(request)
        items = sess_store.list_employees(department, query)
        return {"count": len(items), "employees": items}

    @app.post(
        "/api/employees",
        status_code=status.HTTP_202_ACCEPTED,
        response_model=ApprovalRequest,
        tags=["Employees"],
        dependencies=[Depends(verify_api_key)],
    )
    def queue_add_employee(request: Request, payload: EmployeeCreate) -> ApprovalRequest:
        sess_store, sess_approvals, _, _ = _ctx(request)
        if sess_store.get_employee(payload.employee_id) is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Employee {payload.employee_id} already exists.",
            )
        return _create_approval_or_409(
            sess_approvals,
            action_type="add_employee",
            target_id=payload.employee_id,
            summary=f"Add employee {payload.name} ({payload.employee_id}, {payload.department})",
            reason="Submitted via TalentOps AI Directory dashboard",
            proposed_payload=payload.model_dump(),
            requested_by="HR Ops Dashboard",
        )

    @app.post(
        "/api/employees/salary",
        status_code=status.HTTP_202_ACCEPTED,
        response_model=ApprovalRequest,
        tags=["Employees"],
        dependencies=[Depends(verify_api_key)],
    )
    def queue_salary_update(request: Request, payload: SalaryUpdatePayload) -> ApprovalRequest:
        sess_store, sess_approvals, _, _ = _ctx(request)
        existing = sess_store.get_employee(payload.employee_id)
        if existing is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Employee {payload.employee_id} not found.",
            )
        return _create_approval_or_409(
            sess_approvals,
            action_type="update_employee_salary",
            target_id=existing["employee_id"],
            summary=f"Update {existing['name']} ({existing['employee_id']}) salary: {existing['salary']:,} → {payload.new_salary:,}",
            reason=payload.reason,
            before_state={"salary": existing["salary"]},
            proposed_payload=payload.model_dump(),
            requested_by="HR Ops Dashboard",
        )

    @app.post(
        "/api/employees/delete",
        status_code=status.HTTP_202_ACCEPTED,
        response_model=ApprovalRequest,
        tags=["Employees"],
        dependencies=[Depends(verify_api_key)],
    )
    def queue_delete_employee(request: Request, payload: EmployeeDeletePayload) -> ApprovalRequest:
        sess_store, sess_approvals, _, _ = _ctx(request)
        existing = sess_store.get_employee(payload.employee_id)
        if existing is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Employee {payload.employee_id} not found.",
            )
        return _create_approval_or_409(
            sess_approvals,
            action_type="delete_employee",
            target_id=existing["employee_id"],
            summary=f"Delete employee {existing['name']} ({existing['employee_id']}, {existing['department']})",
            reason=payload.reason,
            before_state=existing,
            proposed_payload=payload.model_dump(),
            requested_by="HR Ops Dashboard",
        )

    # ---- Human-in-the-Loop Approvals ----
    @app.get("/api/approvals", tags=["Approvals"], dependencies=[Depends(verify_api_key)])
    def list_approvals(
        request: Request,
        approval_status: Annotated[ApprovalStatus | None, Query(alias="status")] = None,
    ) -> dict[str, Any]:
        _, sess_approvals, _, _ = _ctx(request)
        items = sess_approvals.list(status=approval_status)
        return {"count": len(items), "approvals": items}

    @app.post(
        "/api/approvals/{approval_id}/approve",
        tags=["Approvals"],
        dependencies=[Depends(verify_api_key)],
    )
    def approve_request(
        request: Request,
        approval_id: str,
        decision: ApprovalDecision,
    ) -> dict[str, Any]:
        sess_store, sess_approvals, _, _ = _ctx(request)
        try:
            updated, result = sess_approvals.approve(
                approval_id, sess_store, reviewer=decision.reviewer, note=decision.note
            )
            return {"approval": updated, "execution": result}
        except ApprovalNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except ApprovalAlreadyResolvedError as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
        except DuplicateRecordError as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
        except RecordNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    @app.post(
        "/api/approvals/{approval_id}/reject",
        tags=["Approvals"],
        dependencies=[Depends(verify_api_key)],
    )
    def reject_request(
        request: Request,
        approval_id: str,
        decision: ApprovalDecision,
    ) -> dict[str, Any]:
        _, sess_approvals, _, _ = _ctx(request)
        try:
            updated = sess_approvals.reject(
                approval_id, reviewer=decision.reviewer, note=decision.note
            )
            return {"approval": updated}
        except ApprovalNotFoundError as exc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
        except ApprovalAlreadyResolvedError as exc:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    # ---- AI Agent Chat ----
    @app.post(
        "/api/chat",
        response_model=ChatResponse,
        tags=["Agent"],
        dependencies=[Depends(verify_api_key), Depends(enforce_rate_limit)],
    )
    def chat(request: Request, payload: ChatRequest) -> ChatResponse:
        _, _, _, sess_agent = _ctx(request)
        return sess_agent.run(payload.message, payload.history)

    # ---- FastMCP Tool Introspection ----
    @app.get("/api/mcp/tools", tags=["MCP"], dependencies=[Depends(verify_api_key)])
    async def list_mcp_tools() -> dict[str, Any]:
        tools = await mcp_server.list_tools()
        return {
            "server_name": mcp_server.name,
            "sdk": "mcp.server.fastmcp.FastMCP",
            "transports": ["stdio (python -m backend.mcp_server)", "in-process"],
            "count": len(tools),
            "tools": [
                {
                    "name": t.name,
                    "description": t.description,
                    "input_schema": t.inputSchema,
                    "requires_human_approval": t.name.startswith("queue_"),
                }
                for t in tools
            ],
        }

    # ---- Evaluation Runner ----
    @app.post(
        "/api/evals/run",
        tags=["Evaluations"],
        dependencies=[Depends(verify_api_key), Depends(enforce_rate_limit)],
    )
    def execute_evals() -> dict[str, Any]:
        # Run in offline deterministic mode for fast, zero-cost dashboard verification.
        eval_cfg = Settings(app_env="test", groq_api_key="")
        return run_eval_suite(settings=eval_cfg)

    # ---- Reset Synthetic Demo Data (scoped to visitor sandbox in public demo mode) ----
    @app.post("/api/demo/reset", tags=["System"], dependencies=[Depends(verify_api_key)])
    def reset_demo(request: Request) -> dict[str, str]:
        if cfg.data_backend != "demo":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Reset is only available in local demo mode.",
            )
        sess_store, sess_approvals, sess_telemetry, _ = _ctx(request)
        sess_store.reset()
        sess_approvals.reset()
        sess_telemetry.reset()
        return {"message": "Synthetic demo workspace reset successfully."}

    # ---- Static React Frontend Serving (Production / Single-Process Local Demo) ----
    dist_dir = Path(__file__).resolve().parent.parent / "frontend" / "dist"
    if dist_dir.is_dir():
        assets_dir = dist_dir / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

        @app.get("/{full_path:path}", include_in_schema=False)
        def serve_spa(full_path: str) -> FileResponse:
            if full_path.startswith("api/"):
                raise HTTPException(status_code=404, detail="API endpoint not found.")
            candidate_file = (dist_dir / full_path).resolve()
            if (
                full_path
                and candidate_file.is_file()
                and dist_dir.resolve() in candidate_file.parents
            ):
                return FileResponse(candidate_file)
            return FileResponse(dist_dir / "index.html")

    return app


app = create_app()
