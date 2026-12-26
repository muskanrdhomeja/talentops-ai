"""Storage protocol and thread-safe LocalDemoStore using synthetic seed data."""

from __future__ import annotations

import copy
from threading import Lock
from typing import Any, Protocol

from backend.data.seed_data import SEED_CANDIDATES, SEED_EMPLOYEES
from backend.schemas import Candidate, CandidateStage, Employee
from backend.security import sanitize_row_for_export


class RecordNotFoundError(KeyError):
    """Raised when a requested employee or candidate ID does not exist."""


class DuplicateRecordError(ValueError):
    """Raised when attempting to insert a record with an existing ID."""


class DataStoreError(RuntimeError):
    """Raised when the underlying storage backend fails."""


class DataStore(Protocol):
    source_name: str

    def list_employees(self, department: str | None = None, query: str | None = None) -> list[dict[str, Any]]: ...
    def get_employee(self, employee_id: str) -> dict[str, Any] | None: ...
    def add_employee(self, payload: dict[str, Any]) -> dict[str, Any]: ...
    def update_employee_salary(self, employee_id: str, new_salary: int) -> dict[str, Any]: ...
    def delete_employee(self, employee_id: str) -> dict[str, Any]: ...

    def list_candidates(
        self,
        department: str | None = None,
        role: str | None = None,
        stage: str | None = None,
        source: str | None = None,
        query: str | None = None,
        stale_only: bool = False,
    ) -> list[dict[str, Any]]: ...
    def get_candidate(self, candidate_id: str) -> dict[str, Any] | None: ...
    def add_candidate(self, payload: dict[str, Any]) -> dict[str, Any]: ...
    def update_candidate_stage(self, candidate_id: str, new_stage: CandidateStage) -> dict[str, Any]: ...
    def flag_stale_candidates(self, threshold_days: int = 10) -> list[dict[str, Any]]: ...
    def reset(self) -> None: ...


class LocalDemoStore:
    """Thread-safe in-memory store seeded with synthetic HR & recruiting data."""

    source_name = "local_demo_synthetic"

    def __init__(self) -> None:
        self._lock = Lock()
        self._employees: list[dict[str, Any]] = []
        self._candidates: list[dict[str, Any]] = []
        self.reset()

    def reset(self) -> None:
        with self._lock:
            self._employees = copy.deepcopy(SEED_EMPLOYEES)
            self._candidates = copy.deepcopy(SEED_CANDIDATES)

    def _matches_text(self, record: dict[str, Any], query: str | None) -> bool:
        if not query or not query.strip():
            return True
        needle = query.strip().lower()
        return any(needle in str(v).lower() for v in record.values())

    def list_employees(
        self,
        department: str | None = None,
        query: str | None = None,
    ) -> list[dict[str, Any]]:
        with self._lock:
            results = []
            for emp in self._employees:
                if department and emp["department"].lower() != department.strip().lower():
                    continue
                if not self._matches_text(emp, query):
                    continue
                results.append(copy.deepcopy(emp))
            return results

    def get_employee(self, employee_id: str) -> dict[str, Any] | None:
        target = employee_id.strip().upper()
        with self._lock:
            for emp in self._employees:
                if emp["employee_id"].upper() == target:
                    return copy.deepcopy(emp)
        return None

    def add_employee(self, payload: dict[str, Any]) -> dict[str, Any]:
        validated = Employee.model_validate(payload).model_dump()
        with self._lock:
            if any(e["employee_id"].upper() == validated["employee_id"].upper() for e in self._employees):
                raise DuplicateRecordError(f"Employee {validated['employee_id']} already exists.")
            self._employees.append(validated)
            return copy.deepcopy(validated)

    def update_employee_salary(self, employee_id: str, new_salary: int) -> dict[str, Any]:
        if new_salary < 10_000 or new_salary > 50_000_000:
            raise ValueError("Salary must be between 10,000 and 50,000,000.")
        target = employee_id.strip().upper()
        with self._lock:
            for emp in self._employees:
                if emp["employee_id"].upper() == target:
                    emp["salary"] = int(new_salary)
                    return copy.deepcopy(emp)
        raise RecordNotFoundError(f"Employee {target} not found.")

    def delete_employee(self, employee_id: str) -> dict[str, Any]:
        target = employee_id.strip().upper()
        with self._lock:
            for idx, emp in enumerate(self._employees):
                if emp["employee_id"].upper() == target:
                    removed = self._employees.pop(idx)
                    return copy.deepcopy(removed)
        raise RecordNotFoundError(f"Employee {target} not found.")

    def list_candidates(
        self,
        department: str | None = None,
        role: str | None = None,
        stage: str | None = None,
        source: str | None = None,
        query: str | None = None,
        stale_only: bool = False,
    ) -> list[dict[str, Any]]:
        with self._lock:
            results = []
            for cand in self._candidates:
                if department and cand["department"].lower() != department.strip().lower():
                    continue
                if role and role.strip().lower() not in cand["role"].lower():
                    continue
                if stage and cand["stage"].lower() != stage.strip().lower():
                    continue
                if source and cand["source"].lower() != source.strip().lower():
                    continue
                if stale_only and not cand["flagged_stale"]:
                    continue
                if not self._matches_text(cand, query):
                    continue
                results.append(copy.deepcopy(cand))
            return results

    def get_candidate(self, candidate_id: str) -> dict[str, Any] | None:
        target = candidate_id.strip().upper()
        with self._lock:
            for cand in self._candidates:
                if cand["candidate_id"].upper() == target:
                    return copy.deepcopy(cand)
        return None

    def add_candidate(self, payload: dict[str, Any]) -> dict[str, Any]:
        validated = Candidate.model_validate(payload).model_dump()
        with self._lock:
            if any(c["candidate_id"].upper() == validated["candidate_id"].upper() for c in self._candidates):
                raise DuplicateRecordError(f"Candidate {validated['candidate_id']} already exists.")
            self._candidates.append(validated)
            return copy.deepcopy(validated)

    def update_candidate_stage(self, candidate_id: str, new_stage: CandidateStage) -> dict[str, Any]:
        target = candidate_id.strip().upper()
        with self._lock:
            for cand in self._candidates:
                if cand["candidate_id"].upper() == target:
                    cand["stage"] = new_stage
                    cand["days_in_stage"] = 0
                    if new_stage in ("Hired", "Rejected"):
                        cand["flagged_stale"] = False
                    return copy.deepcopy(cand)
        raise RecordNotFoundError(f"Candidate {target} not found.")

    def flag_stale_candidates(self, threshold_days: int = 10) -> list[dict[str, Any]]:
        flagged: list[dict[str, Any]] = []
        with self._lock:
            for cand in self._candidates:
                if cand["stage"] in ("Applied", "Screened", "Interview", "Offer") and cand["days_in_stage"] >= threshold_days:
                    cand["flagged_stale"] = True
                    flagged.append(copy.deepcopy(cand))
        return flagged

    def export_candidates_safe(self) -> list[dict[str, Any]]:
        """Export candidates with spreadsheet formula-injection sanitization applied."""
        return [sanitize_row_for_export(c) for c in self.list_candidates()]
