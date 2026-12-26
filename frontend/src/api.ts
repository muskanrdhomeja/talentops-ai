import type {
  ApprovalRequest,
  Candidate,
  CandidateStage,
  ChatResponse,
  Employee,
  EvalSuiteResult,
  McpToolsResponse,
  OverviewResponse,
  PublicConfig,
  RecruitmentReport,
  TelemetrySnapshot,
} from "./types";

const BASE = "/api";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    credentials: "same-origin",
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init?.headers ?? {}),
    },
  });
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const data = await res.json();
      if (data?.detail) {
        detail = typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail);
      }
    } catch {
      // Keep default detail
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  getOverview: (staleDays = 10) =>
    request<OverviewResponse>(`/overview?stale_threshold_days=${staleDays}`),

  getReport: (staleDays = 10) =>
    request<RecruitmentReport>(`/reports/recruitment?stale_threshold_days=${staleDays}`),

  getCandidates: (params: Record<string, string> = {}) => {
    const qs = new URLSearchParams(params).toString();
    return request<{ count: number; candidates: Candidate[] }>(
      `/candidates${qs ? `?${qs}` : ""}`
    );
  },

  getEmployees: (params: Record<string, string> = {}) => {
    const qs = new URLSearchParams(params).toString();
    return request<{ count: number; employees: Employee[] }>(
      `/employees${qs ? `?${qs}` : ""}`
    );
  },

  queueStageChange: (candidate_id: string, new_stage: CandidateStage, reason: string) =>
    request<ApprovalRequest>("/candidates/stage", {
      method: "POST",
      body: JSON.stringify({ candidate_id, new_stage, reason }),
    }),

  queueSalaryUpdate: (employee_id: string, new_salary: number, reason: string) =>
    request<ApprovalRequest>("/employees/salary", {
      method: "POST",
      body: JSON.stringify({ employee_id, new_salary, reason }),
    }),

  queueDeleteEmployee: (employee_id: string, reason: string) =>
    request<ApprovalRequest>("/employees/delete", {
      method: "POST",
      body: JSON.stringify({ employee_id, reason }),
    }),

  queueFlagStale: (stale_threshold_days = 10) =>
    request<ApprovalRequest>("/workflows/flag-stale", {
      method: "POST",
      body: JSON.stringify({ stale_threshold_days, requested_by: "HR Ops Dashboard" }),
    }),

  getApprovals: (status?: string) =>
    request<{ count: number; approvals: ApprovalRequest[] }>(
      `/approvals${status ? `?status=${status}` : ""}`
    ),

  approveRequest: (approvalId: string, reviewer: string, note: string) =>
    request<{ approval: ApprovalRequest; execution: { message: string } }>(
      `/approvals/${approvalId}/approve`,
      { method: "POST", body: JSON.stringify({ reviewer, note }) }
    ),

  rejectRequest: (approvalId: string, reviewer: string, note: string) =>
    request<{ approval: ApprovalRequest }>(`/approvals/${approvalId}/reject`, {
      method: "POST",
      body: JSON.stringify({ reviewer, note }),
    }),

  sendChat: (message: string, history: Array<{ role: "user" | "assistant"; content: string }>) =>
    request<ChatResponse>("/chat", {
      method: "POST",
      body: JSON.stringify({ message, history }),
    }),

  getMcpTools: () => request<McpToolsResponse>("/mcp/tools"),

  runEvals: () => request<EvalSuiteResult>("/evals/run", { method: "POST" }),

  getTelemetry: () => request<TelemetrySnapshot>("/telemetry"),

  getConfig: () => request<PublicConfig>("/config"),

  resetDemo: () => request<{ message: string }>("/demo/reset", { method: "POST" }),

  exportCandidatesCsvUrl: `${BASE}/reports/export/candidates.csv`,
};
