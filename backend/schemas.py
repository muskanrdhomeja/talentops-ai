"""Strict Pydantic v2 domain models and API schemas."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

EmailAddress = Annotated[
    str,
    Field(min_length=5, max_length=120, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"),
]

CandidateStage = Literal["Applied", "Screened", "Interview", "Offer", "Hired", "Rejected"]
ACTIVE_STAGES: tuple[CandidateStage, ...] = ("Applied", "Screened", "Interview", "Offer")
STAGE_ORDER: tuple[CandidateStage, ...] = (
    "Applied",
    "Screened",
    "Interview",
    "Offer",
    "Hired",
)
EmployeeStatus = Literal["Active", "On Leave", "Inactive"]
ApprovalStatus = Literal["pending", "approved", "rejected"]
ApprovalActionType = Literal[
    "add_candidate",
    "update_candidate_stage",
    "add_employee",
    "update_employee_salary",
    "delete_employee",
    "flag_stale_candidates",
]


class Employee(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    employee_id: str = Field(..., pattern=r"^EMP\d{3,5}$", examples=["EMP001"])
    name: str = Field(..., min_length=2, max_length=100)
    age: int = Field(..., ge=18, le=80)
    department: str = Field(..., min_length=2, max_length=60)
    designation: str = Field(..., min_length=2, max_length=80)
    city: str = Field(..., min_length=2, max_length=60)
    email: EmailAddress
    phone: str = Field(..., min_length=7, max_length=20)
    salary: int = Field(..., ge=10_000, le=50_000_000)
    status: EmployeeStatus = "Active"
    manager: str = Field(default="Unassigned", max_length=100)
    joined_date: str = Field(default="2025-01-15", pattern=r"^\d{4}-\d{2}-\d{2}$")


class EmployeeCreate(Employee):
    """Schema for creating a new employee (queued for approval)."""


class SalaryUpdatePayload(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    employee_id: str = Field(..., pattern=r"^EMP\d{3,5}$")
    new_salary: int = Field(..., ge=10_000, le=50_000_000)
    reason: str = Field(default="Compensation review", min_length=3, max_length=240)


class EmployeeDeletePayload(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    employee_id: str = Field(..., pattern=r"^EMP\d{3,5}$")
    reason: str = Field(default="Record cleanup requested", min_length=3, max_length=240)


class Candidate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    candidate_id: str = Field(..., pattern=r"^CAN\d{3,5}$", examples=["CAN101"])
    name: str = Field(..., min_length=2, max_length=100)
    email: EmailAddress
    role: str = Field(..., min_length=2, max_length=100)
    department: str = Field(..., min_length=2, max_length=60)
    source: str = Field(..., min_length=2, max_length=50)
    stage: CandidateStage = "Applied"
    recruiter: str = Field(..., min_length=2, max_length=80)
    hiring_manager: str = Field(..., min_length=2, max_length=80)
    days_in_stage: int = Field(..., ge=0, le=365)
    total_days_in_pipeline: int = Field(..., ge=0, le=365)
    score: float = Field(..., ge=1.0, le=5.0)
    expected_salary: int = Field(..., ge=10_000, le=50_000_000)
    location: str = Field(..., min_length=2, max_length=60)
    applied_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    flagged_stale: bool = False
    notes: str = Field(default="", max_length=400)


class CandidateCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    candidate_id: str = Field(..., pattern=r"^CAN\d{3,5}$")
    name: str = Field(..., min_length=2, max_length=100)
    email: EmailAddress
    role: str = Field(..., min_length=2, max_length=100)
    department: str = Field(..., min_length=2, max_length=60)
    source: str = Field(default="Career Page", min_length=2, max_length=50)
    stage: CandidateStage = "Applied"
    recruiter: str = Field(default="Ananya Mehta", min_length=2, max_length=80)
    hiring_manager: str = Field(default="Vikram Rao", min_length=2, max_length=80)
    days_in_stage: int = Field(default=0, ge=0, le=365)
    total_days_in_pipeline: int = Field(default=0, ge=0, le=365)
    score: float = Field(default=3.5, ge=1.0, le=5.0)
    expected_salary: int = Field(..., ge=10_000, le=50_000_000)
    location: str = Field(..., min_length=2, max_length=60)
    applied_date: str = Field(
        default_factory=lambda: datetime.now(UTC).strftime("%Y-%m-%d"),
        pattern=r"^\d{4}-\d{2}-\d{2}$",
    )
    notes: str = Field(default="", max_length=400)


class CandidateStageUpdatePayload(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    candidate_id: str = Field(..., pattern=r"^CAN\d{3,5}$")
    new_stage: CandidateStage
    reason: str = Field(default="Interview progression", min_length=3, max_length=240)


class ApprovalRequest(BaseModel):
    approval_id: str
    action_type: ApprovalActionType
    target_id: str
    summary: str
    reason: str
    requested_by: str = "TalentOps AI Agent"
    before_state: dict[str, Any] | None = None
    proposed_payload: dict[str, Any]
    status: ApprovalStatus = "pending"
    created_at: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    resolved_at: str | None = None
    resolved_by: str | None = None
    resolution_note: str | None = None


class ApprovalDecision(BaseModel):
    reviewer: str = Field(default="HR Ops Lead", min_length=2, max_length=80)
    note: str = Field(default="", max_length=300)


class FunnelStageMetric(BaseModel):
    stage: str
    transition: str = "Baseline"
    count: int
    reached_count: int
    conversion_from_previous_pct: float
    drop_count: int = 0
    drop_pct: float = 0.0
    avg_days_in_stage: float


class BottleneckItem(BaseModel):
    severity: Literal["high", "medium", "low"]
    category: Literal["stage_sla", "role_stall", "dropoff", "source_quality", "stale_candidates"]
    title: str
    evidence: str
    affected_count: int
    recommendation: str


class SourceMetric(BaseModel):
    source: str
    candidates: int
    offers_or_hired: int
    avg_score: float
    hire_rate_pct: float


class DepartmentMetric(BaseModel):
    department: str
    open_candidates: int
    hired: int
    avg_days_in_pipeline: float
    headcount: int


class RecruitmentReport(BaseModel):
    generated_at: str
    data_source: str
    executive_summary: str
    total_candidates: int
    active_candidates: int
    hired_count: int
    rejected_count: int
    offer_acceptance_proxy_pct: float
    avg_time_in_pipeline_days: float
    total_employees: int
    stale_candidates_count: int
    funnel: list[FunnelStageMetric]
    sources: list[SourceMetric]
    departments: list[DepartmentMetric]
    bottlenecks: list[BottleneckItem]
    recommended_actions: list[str]


class ToolCallTrace(BaseModel):
    tool_name: str
    arguments: dict[str, Any]
    status: Literal["executed", "queued_approval", "blocked", "error"]
    summary: str
    duration_ms: float


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=4000)


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    history: list[ChatMessage] = Field(default_factory=list, max_length=12)

    @field_validator("message")
    @classmethod
    def no_blank_message(cls, v: str) -> str:
        stripped = v.strip()
        if not stripped:
            raise ValueError("Message cannot be empty or whitespace only.")
        return stripped


class UsageStats(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    latency_ms: float = 0.0
    model: str = "local_demo_fallback"


class ChatResponse(BaseModel):
    answer: str
    mode: Literal["groq_live", "local_demo_fallback"]
    tool_calls: list[ToolCallTrace] = Field(default_factory=list)
    structured_report: RecruitmentReport | None = None
    pending_approvals: list[ApprovalRequest] = Field(default_factory=list)
    security_warnings: list[str] = Field(default_factory=list)
    usage: UsageStats
    grounded: bool = True


class WorkflowActionRequest(BaseModel):
    stale_threshold_days: int = Field(default=10, ge=3, le=90)
    requested_by: str = Field(default="HR Ops Dashboard", min_length=2, max_length=80)
