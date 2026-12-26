"""Human-in-the-loop ApprovalStore for all mutating and destructive HR/recruiting operations."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from threading import Lock
from typing import Any

from backend.data.store import DataStore
from backend.schemas import ApprovalActionType, ApprovalRequest, ApprovalStatus


class ApprovalNotFoundError(KeyError):
    """Raised when an approval request ID does not exist."""


class ApprovalAlreadyResolvedError(ValueError):
    """Raised when attempting to decide an already approved/rejected request."""


class ApprovalAlreadyPendingError(ValueError):
    """Raised when an identical approval request is already pending."""


class ApprovalStore:
    """Thread-safe queue holding pending human approval requests with audit history."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._items: list[ApprovalRequest] = []

    def create(
        self,
        action_type: ApprovalActionType,
        target_id: str,
        summary: str,
        reason: str,
        proposed_payload: dict[str, Any],
        before_state: dict[str, Any] | None = None,
        requested_by: str = "TalentOps AI Agent",
    ) -> ApprovalRequest:
        req = ApprovalRequest(
            approval_id=f"APR-{uuid.uuid4().hex[:8].upper()}",
            action_type=action_type,
            target_id=target_id,
            summary=summary,
            reason=reason,
            requested_by=requested_by,
            before_state=before_state,
            proposed_payload=proposed_payload,
        )
        with self._lock:
            for existing in self._items:
                if (
                    existing.status == "pending"
                    and existing.action_type == action_type
                    and existing.target_id.upper() == target_id.upper()
                    and existing.proposed_payload == proposed_payload
                ):
                    raise ApprovalAlreadyPendingError(
                        f"Identical pending approval {existing.approval_id} already exists for {target_id}."
                    )
            self._items.insert(0, req)
        return req

    def list(self, status: ApprovalStatus | None = None) -> list[ApprovalRequest]:
        with self._lock:
            if status is None:
                return [item.model_copy(deep=True) for item in self._items]
            return [item.model_copy(deep=True) for item in self._items if item.status == status]

    def get(self, approval_id: str) -> ApprovalRequest:
        target = approval_id.strip().upper()
        with self._lock:
            for item in self._items:
                if item.approval_id.upper() == target:
                    return item.model_copy(deep=True)
        raise ApprovalNotFoundError(f"Approval {target} not found.")

    def approve(
        self,
        approval_id: str,
        store: DataStore,
        reviewer: str = "HR Ops Lead",
        note: str = "",
    ) -> tuple[ApprovalRequest, dict[str, Any]]:
        """Approve a queued request and atomically execute the validated action."""
        target = approval_id.strip().upper()
        with self._lock:
            req = next((i for i in self._items if i.approval_id.upper() == target), None)
            if req is None:
                raise ApprovalNotFoundError(f"Approval {target} not found.")
            if req.status != "pending":
                raise ApprovalAlreadyResolvedError(f"Approval {target} is already {req.status}.")

            # Execute against DataStore before marking approved.
            result = _execute_action(req, store)
            req.status = "approved"
            req.resolved_at = datetime.now(UTC).isoformat()
            req.resolved_by = reviewer
            req.resolution_note = note or "Approved by reviewer."
            return req.model_copy(deep=True), result

    def reject(
        self,
        approval_id: str,
        reviewer: str = "HR Ops Lead",
        note: str = "",
    ) -> ApprovalRequest:
        target = approval_id.strip().upper()
        with self._lock:
            req = next((i for i in self._items if i.approval_id.upper() == target), None)
            if req is None:
                raise ApprovalNotFoundError(f"Approval {target} not found.")
            if req.status != "pending":
                raise ApprovalAlreadyResolvedError(f"Approval {target} is already {req.status}.")
            req.status = "rejected"
            req.resolved_at = datetime.now(UTC).isoformat()
            req.resolved_by = reviewer
            req.resolution_note = note or "Rejected by reviewer."
            return req.model_copy(deep=True)

    def reset(self) -> None:
        with self._lock:
            self._items.clear()


def _execute_action(req: ApprovalRequest, store: DataStore) -> dict[str, Any]:
    payload = req.proposed_payload
    if req.action_type == "add_candidate":
        record = store.add_candidate(payload)
        return {"message": f"Candidate {record['candidate_id']} added.", "record": record}
    if req.action_type == "update_candidate_stage":
        record = store.update_candidate_stage(payload["candidate_id"], payload["new_stage"])
        return {
            "message": f"Candidate {record['candidate_id']} moved to {record['stage']}.",
            "record": record,
        }
    if req.action_type == "add_employee":
        record = store.add_employee(payload)
        return {"message": f"Employee {record['employee_id']} added.", "record": record}
    if req.action_type == "update_employee_salary":
        record = store.update_employee_salary(payload["employee_id"], int(payload["new_salary"]))
        return {
            "message": f"Salary updated for {record['employee_id']} to {record['salary']}.",
            "record": record,
        }
    if req.action_type == "delete_employee":
        record = store.delete_employee(payload["employee_id"])
        return {"message": f"Employee {record['employee_id']} deleted.", "record": record}
    if req.action_type == "flag_stale_candidates":
        threshold = int(payload.get("stale_threshold_days", 10))
        flagged = store.flag_stale_candidates(threshold_days=threshold)
        return {
            "message": f"Flagged {len(flagged)} candidates exceeding {threshold} days in stage.",
            "flagged_ids": [c["candidate_id"] for c in flagged],
        }
    raise ValueError(f"Unsupported approval action type: {req.action_type}")
