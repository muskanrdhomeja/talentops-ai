export type CandidateStage =
  | "Applied"
  | "Screened"
  | "Interview"
  | "Offer"
  | "Hired"
  | "Rejected";

export interface Employee {
  employee_id: string;
  name: string;
  age: number;
  department: string;
  designation: string;
  city: string;
  email: string;
  phone: string;
  salary: number;
  status: "Active" | "On Leave" | "Inactive";
  manager: string;
  joined_date: string;
}

export interface Candidate {
  candidate_id: string;
  name: string;
  email: string;
  role: string;
  department: string;
  source: string;
  stage: CandidateStage;
  recruiter: string;
  hiring_manager: string;
  days_in_stage: number;
  total_days_in_pipeline: number;
  score: number;
  expected_salary: number;
  location: string;
  applied_date: string;
  flagged_stale: boolean;
  notes: string;
}

export interface FunnelStageMetric {
  stage: string;
  transition: string;
  count: number;
  reached_count: number;
  conversion_from_previous_pct: number;
  drop_count: number;
  drop_pct: number;
  avg_days_in_stage: number;
}

export interface BottleneckItem {
  severity: "high" | "medium" | "low";
  category: string;
  title: string;
  evidence: string;
  affected_count: number;
  recommendation: string;
}

export interface SourceMetric {
  source: string;
  candidates: number;
  offers_or_hired: number;
  avg_score: number;
  hire_rate_pct: number;
}

export interface DepartmentMetric {
  department: string;
  open_candidates: number;
  hired: number;
  avg_days_in_pipeline: number;
  headcount: number;
}

export interface RecruitmentReport {
  generated_at: string;
  data_source: string;
  executive_summary: string;
  total_candidates: number;
  active_candidates: number;
  hired_count: number;
  rejected_count: number;
  offer_acceptance_proxy_pct: number;
  avg_time_in_pipeline_days: number;
  total_employees: number;
  stale_candidates_count: number;
  funnel: FunnelStageMetric[];
  sources: SourceMetric[];
  departments: DepartmentMetric[];
  bottlenecks: BottleneckItem[];
  recommended_actions: string[];
}

export interface OverviewResponse {
  report: RecruitmentReport;
  funnel: FunnelStageMetric[];
  sources: SourceMetric[];
  departments: DepartmentMetric[];
  bottlenecks: BottleneckItem[];
  pending_approvals_count: number;
  groq_mode: "groq_live" | "local_demo_fallback";
}

export interface ApprovalRequest {
  approval_id: string;
  action_type: string;
  target_id: string;
  summary: string;
  reason: string;
  requested_by: string;
  before_state: Record<string, unknown> | null;
  proposed_payload: Record<string, unknown>;
  status: "pending" | "approved" | "rejected";
  created_at: string;
  resolved_at: string | null;
  resolved_by: string | null;
  resolution_note: string | null;
}

export interface ToolCallTrace {
  tool_name: string;
  arguments: Record<string, unknown>;
  status: "executed" | "queued_approval" | "blocked" | "error";
  summary: string;
  duration_ms: number;
}

export interface UsageStats {
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  latency_ms: number;
  model: string;
}

export interface ChatResponse {
  answer: string;
  mode: "groq_live" | "local_demo_fallback";
  tool_calls: ToolCallTrace[];
  structured_report: RecruitmentReport | null;
  pending_approvals: ApprovalRequest[];
  security_warnings: string[];
  usage: UsageStats;
  grounded: boolean;
}

export interface McpToolInfo {
  name: string;
  description: string;
  input_schema: Record<string, unknown>;
  requires_human_approval: boolean;
}

export interface McpToolsResponse {
  server_name: string;
  sdk: string;
  transports: string[];
  count: number;
  tools: McpToolInfo[];
}

export interface EvalSuiteResult {
  executed_at: string;
  evaluation_mode: string;
  total_cases: number;
  passed_cases: number;
  failed_cases: number;
  pass_rate_pct: number;
  by_category: Record<string, { passed: number; total: number }>;
  results: Array<{
    case_id: string;
    category: string;
    prompt: string;
    passed: boolean;
    reasons: string[];
    tools_called: string[];
    security_blocked: boolean;
    approval_queued: boolean;
    has_structured_report: boolean;
    latency_ms: number;
    tokens: number;
  }>;
}

export interface TelemetrySnapshot {
  date: string;
  total_requests: number;
  error_count: number;
  security_blocks: number;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  daily_token_budget: number;
  budget_remaining: number;
  budget_used_pct: number;
  avg_latency_ms: number;
  p95_latency_ms: number;
  modes: Record<string, number>;
  tool_calls: Record<string, number>;
}

export interface PublicConfig {
  app_name: string;
  app_version: string;
  app_env: string;
  data_backend: string;
  groq_configured: boolean;
  groq_model: string;
  groq_fallback_model: string;
  groq_temperature: number;
  groq_max_tokens: number;
  groq_timeout_seconds: number;
  groq_max_retries: number;
  rate_limit_requests_per_minute: number;
  public_chat_rate_limit_per_minute?: number;
  daily_token_budget: number;
  session_token_budget?: number;
  max_agent_tool_steps: number;
  auth_required: boolean;
  admin_auth_required?: boolean;
  public_demo_mode?: boolean;
  google_sheets_configured: boolean;
}
