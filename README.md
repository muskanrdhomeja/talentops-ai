# TalentOps AI — Agentic HR & Recruitment Workflow Assistant

TalentOps AI is a clean, security-first rebuild of the original `GROQ_Agent` prototype into a production-minded **HR & Recruitment Operations Copilot**. Built with **Groq LLM tool calling**, an official **FastMCP** server (`mcp` SDK), **FastAPI**, **React + TypeScript**, **human-in-the-loop approvals**, and **systematic LLM evaluations**.

> **Portfolio & Data Notice:** All employee and candidate records in this repository are **100% synthetic** (`example.com` emails, `555-01xx` phone numbers, fictional IDs). No real client or employee data is included.

---

## 1. Business Problem

Recruiting and People Ops teams lose hours every week manually filtering spreadsheets, chasing interviewers for overdue scorecards, reconstructing funnel conversion metrics, and risking accidental edits or salary overwrites without an audit trail.

## 2. Solution

**TalentOps AI** combines deterministic recruiting analytics, an official **Model Context Protocol (MCP)** tool layer, and an agentic Groq assistant behind a clean business-friendly dashboard:

* **Natural-language candidate & employee search** across departments, roles, stages, and sources.
* **Automated recruitment funnel analytics** (cumulative progression, stage conversion %, average cycle time).
* **Operational bottleneck detection** (stage SLA breaches, Interview stalls, low-converting channels, elevated rejection rates).
* **Structured executive reports** with Pydantic-validated schemas and formula-safe CSV export.
* **Automated repetitive spreadsheet workflows** (e.g., batch-flagging candidates idle ≥ 10 days).
* **Mandatory Human-in-the-Loop (HITL) approvals** before *any* create, stage update, salary edit, deletion, or batch-flag workflow executes.
* **Offline-first demo mode** (no Google Sheets credentials or paid APIs required); optional Google Sheets integration with least-privilege scope.

---

## 3. Architecture

```text
React + TypeScript + Vite Dashboard (frontend/)
  │  Overview · AI Assistant · Pipeline & Directory · Approvals · Reports · MCP & Evals
  ▼  REST / JSON (API-key auth, rate limiting, security headers)
FastAPI Backend (backend/main.py)
  ├─▶ TalentOps Agent (backend/llm/groq_client.py)
  │     • Native Groq SDK multi-step tool calling + model fallback (70B → 8B)
  │     • System prompt grounding, context engineering & prompt-injection guard
  │     • Clearly labeled local deterministic fallback when GROQ_API_KEY is unset
  │     • Token usage, daily budget & latency telemetry
  ├─▶ Approval Queue (backend/approvals.py)
  │     • Read/analytics execute directly; ALL writes require explicit Approve/Reject
  ├─▶ Official FastMCP Server (backend/mcp_server.py)
  │     • Built on `mcp.server.fastmcp.FastMCP` (stdio + in-process transports)
  │     • No local `mcp/` package-name shadowing
  ├─▶ Analytics Engine (backend/analytics.py)
  │     • Deterministic funnel, source ROI, department & bottleneck metrics
  ├─▶ Evaluation Suite (backend/evals/)
  │     • Tool selection, structured outputs, HITL gating, grounding, injection, regression
  └─▶ Storage Layer (backend/data/)
        • Default: LocalDemoStore (18 synthetic employees, 28 synthetic candidates)
        • Optional: GoogleSheetsStore (gspread, spreadsheets-only scope, cached handle)
```

---

## 4. Technology Stack

* **Backend:** Python 3.11+, FastAPI, Pydantic v2, `pydantic-settings`, Uvicorn
* **AI / LLM:** Official `groq` SDK (`openai/gpt-oss-120b` primary, `openai/gpt-oss-20b` fallback — verified live against Groq `/openai/v1/models`)
* **MCP:** Official `mcp` Python SDK (`FastMCP`, stdio JSON-RPC 2.0 + in-process)
* **Frontend:** React 18, TypeScript, Vite, Tailwind CSS v4, Recharts, Lucide Icons
* **Optional Integration:** `gspread` + `google-auth` (least-privilege `spreadsheets` scope only)
* **Quality & CI:** `pytest`, `pytest-asyncio`, `ruff`, GitHub Actions, multi-stage `Dockerfile`, Render blueprint (`render.yaml`)

---

## 5. Local Setup & Quickstart (Zero Credentials Required)

### Prerequisites
* Python 3.11+
* Node.js 20+ (for building/developing the React frontend)

### 1. Backend setup
```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
# Optional Google Sheets support:
# pip install -e ".[sheets]"
```

### 2. Optional environment configuration
```bash
cp .env.example .env
# Leave GROQ_API_KEY blank for offline local demo fallback,
# or add a NEW Groq API key from https://console.groq.com/keys
```

### 3. Build the React dashboard
```bash
cd frontend
npm ci
npm run build
cd ..
```

### 4. Run the unified server
```bash
uvicorn backend.main:app --host 127.0.0.1 --port 8000
```
Open **http://127.0.0.1:8000** in your browser. Interactive OpenAPI docs are available at **http://127.0.0.1:8000/docs**.

### 5. Optional: Run the standalone FastMCP server over stdio
```bash
python -m backend.mcp_server
```
Compatible with MCP clients such as Claude Desktop, Cursor, and MCP Inspector.

### 6. Development mode (hot reload)
Run the FastAPI backend on port `8000` and the Vite dev server in a second terminal:
```bash
cd frontend && npm run dev
```
Open **http://127.0.0.1:5173** (proxies `/api` to `http://127.0.0.1:8000`).

---

## 6. Verification & Test Results

Run locally:
```bash
ruff check backend tests
pytest
cd frontend && npm run typecheck && npm run build
```

Verified on this workspace (Python 3.11.18, Node 22.16.0):
* **`ruff check backend tests`:** `All checks passed!`
* **`pytest`:** `33 passed` in `0.28s`, covering:
  * LocalDemoStore CRUD, duplicate protection, validation, formula-injection escaping
  * Funnel monotonicity, source ROI, bottleneck detection, structured `RecruitmentReport` schema
  * Official `mcp` SDK non-shadowing, `list_tools()`, `call_tool()`, approval gating
  * Mocked Groq tool-calling loop, token telemetry, timeout fallback, prompt-injection block
  * **Reliability regressions:** `HITL-03` phantom approval retry recovery, persistent phantom suppression (`grounded=False`, fabricated `APR-*` IDs stripped), false success claims without tool calls, and duplicate pending approval blocking (`409 Conflict` / tool error)
  * FastAPI integration tests: security headers, `422`/`404`/`409`/`401`/`429`, end-to-end approval flow, non-leaking `/api/config`, CSV export
  * Mocked `GoogleSheetsStore`: least-privilege scope, missing-config error mapping, `RAW` formula escaping
  * Systematic evaluation suite (offline deterministic): **15/15 (100.0%)**
* **Live Groq Model Comparison (exact same 15-case eval suite, synthetic data only):**

| Model | Pass Rate | Live Routed | Total Tokens | Avg Latency (all / LLM) | Unverified Blocks |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **`openai/gpt-oss-120b`** (default) | **15/15 (100.0%)** | 15/15 | 32,225 | 7,479 ms / 9,349 ms | 0 *(auto-recovered `HITL-03` via retry)* |
| `openai/gpt-oss-20b` (fallback) | 12/15 (80.0%) | 15/15 | 30,050 | 7,043 ms / 8,803 ms | 1 (`EDGE-01` honest suppression) |

* **Live Groq via Dashboard UI:** Verified end-to-end in headless Chrome against `http://127.0.0.1:8001` (`Groq Live` sidebar badge, `Mode: groq_live`, `openai/gpt-oss-120b`, live `get_pipeline_funnel` tool trace, real token count & latency). Screenshot: `docs/screenshots/08_live_groq_dashboard.png`.
* **Real FastMCP stdio transport check:** Initialized `TalentOps AI MCP Server`, discovered **9 tools**, executed `get_pipeline_funnel` over JSON-RPC stdio (`total_candidates = 28`).
* **Docker build & container smoke tests (`desktop-linux`, ARM64):** `docker build -t talentops-ai:latest .` built in **62.3s** (**308 MB**, **574 kB** context via `.dockerignore`, non-root `appuser`, no `.env`/`credentials.json`/`.git`). Both production fail-closed (`401`/`401`/`200` + security headers + `HEALTHCHECK 200`) and public synthetic demo (`28` candidates, `9` MCP tools, HITL `202`/`409`/`200`, `15/15` evals, CSV export) containers passed.
* **Frontend & UI QA:** `tsc --noEmit && vite build` passed (`0` errors, `frontend/dist` scanned clean for secrets/env names). All 6 tabs + mobile (`390px`) verified visually via headless Chrome (`0` console errors, `0` horizontal overflow).

### Screenshots

![Overview Dashboard](docs/screenshots/01_overview.png)
![Live Groq AI Assistant](docs/screenshots/08_live_groq_dashboard.png)
![Human-in-the-Loop Approvals](docs/screenshots/04_approvals.png)
![MCP & Evals](docs/screenshots/06_mcp_evals.png)

---

## 7. Security Considerations

* **Clean workspace & Git hygiene:** Built in a fresh directory with zero legacy Git history, no `.env`, no `credentials.json`, and a strict `.gitignore`.
* **No secret leakage:** `/api/config` exposes only non-sensitive metadata; structured JSON logs redact known key/token patterns (`gsk_`, `AIza`, private key blocks, `Bearer` tokens).
* **Authentication & public deployment design:** Constant-time `secrets.compare_digest` API-key auth (`X-API-Key` or `Authorization: Bearer`) is enforced when `API_AUTH_KEY` is set or `APP_ENV=production` (**fail-closed** — public visitors cannot access `/api/*` data or spend Groq quota). Zero server credentials or env-var names are bundled into `frontend/dist`. In `render.yaml`, `API_AUTH_KEY` is auto-generated server-side and `GROQ_API_KEY` is `sync: false`. (For an unauthenticated public demo deployment, operators can explicitly set `APP_ENV=development` with `DATA_BACKEND=demo`, blank `API_AUTH_KEY`, and blank `GROQ_API_KEY` so visitors explore the synthetic offline demo at zero API cost.)
* **Human-in-the-Loop safety:** Agent and UI write/delete tools never mutate records directly; they create auditable `ApprovalRequest` items with before/after diffs.
* **OWASP defenses:** Prompt-injection / secret-exfiltration / guardrail-bypass detection, spreadsheet formula-injection neutralization (`'`), security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Permissions-Policy`), and strict Pydantic v2 validation.
* **Google Sheets least privilege:** Uses `https://www.googleapis.com/auth/spreadsheets` only (removed broad Drive scope) and `value_input_option="RAW"`.

---

## 8. Free-Tier Deployment Readiness

* **`Dockerfile`:** Multi-stage lightweight image (Node 22 Alpine builder → Python 3.11 Slim runtime running as non-root `appuser`).
* **`render.yaml`:** Blueprint for Render's free web service tier with `/api/health` check, auto-generated `API_AUTH_KEY`, and `autoDeploy: false`.
* **Note:** No cloud deployment has been executed yet.

---

## 9. Honest Limitations

* **Server-side verification guardrail (`HITL-03` resolved):** Every live Groq response is verified server-side for fabricated `APR-*` IDs and unverified execution/approval claims. If detected (as happened once live on `openai/gpt-oss-120b`), a bounded single retry forces tool invocation; if still unverified, the hallucinated text is suppressed and an honest failure (`grounded=False`) is returned. Note: a minor conservative false positive can occur if a smaller model (`openai/gpt-oss-20b`) searches first, discovers an invalid ID, and refuses to call `queue_*` (`EDGE-01`).
* **Live Google Sheets writes were not executed** to avoid touching real data; `GoogleSheetsStore` was unit-tested with mocked `gspread`.
* **Deployment:** `Dockerfile`, `.dockerignore`, and `render.yaml` are built and smoke-tested locally (`308 MB` image). No cloud deployment has been executed yet.
* **Groq latency & token usage:** `openai/gpt-oss-120b` averages ~9.3s per live LLM call due to reasoning + multi-turn tool calls, while achieving **15/15 (100%)** vs `openai/gpt-oss-20b` at **12/15 (80%)** with only ~6.7% fewer tokens.
* **Authenticated UI header:** In `APP_ENV=production`, `/api/*` fails closed with `401` unless `X-API-Key` or `Authorization: Bearer` is supplied; adding an in-memory key-entry dialog in the frontend is recommended before exposing a live-Groq production deployment to authorized operators.
* **In-memory state:** `LocalDemoStore`, `ApprovalStore`, `TelemetryTracker`, and the rate limiter live in memory (ideal for demos/single-worker free-tier containers; swap in Postgres/Redis for multi-instance production).
* **Heuristic prompt-injection guard:** Regex-based defense is a defense-in-depth layer alongside system-prompt isolation and mandatory human approvals—not a complete guarantee against novel jailbreaks.
* **Bundle chunk size:** Recharts pushes the Vite JS bundle slightly past 500 kB minified (168.87 kB gzipped); dynamic import code-splitting is a straightforward future optimization.
