"""Optional Google Sheets storage adapter with least-privilege scope and client caching.

Uses only `https://www.googleapis.com/auth/spreadsheets` (no broad Drive access),
caches the authorized client/spreadsheet handle, validates inputs, and escapes
formula-injection characters before writing rows.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from backend.data.store import (
    DataStoreError,
    DuplicateRecordError,
    LocalDemoStore,
    RecordNotFoundError,
)
from backend.schemas import Candidate, CandidateStage, Employee
from backend.security import sanitize_row_for_export

logger = logging.getLogger(__name__)

# Least-privilege scope — Drive scope removed from the legacy implementation.
SHEETS_SCOPE = ["https://www.googleapis.com/auth/spreadsheets"]


class GoogleSheetsStore:
    """Optional Google Sheets adapter mirroring the DataStore protocol."""

    source_name = "google_sheets"

    def __init__(self, sheet_id: str, credentials_path: str) -> None:
        if not sheet_id:
            raise DataStoreError("GOOGLE_SHEET_ID is required when DATA_BACKEND=google_sheets.")
        cred_file = Path(credentials_path).expanduser()
        if not credentials_path or not cred_file.is_file():
            raise DataStoreError("GOOGLE_CREDENTIALS_PATH must point to an existing service account JSON file.")
        self._sheet_id = sheet_id
        self._credentials_path = str(cred_file)
        self._spreadsheet: Any = None
        self._fallback_candidates = LocalDemoStore()

    def _get_spreadsheet(self) -> Any:
        if self._spreadsheet is not None:
            return self._spreadsheet
        try:
            import gspread
            from google.oauth2.service_account import Credentials

            creds = Credentials.from_service_account_file(
                self._credentials_path,
                scopes=SHEETS_SCOPE,
            )
            client = gspread.authorize(creds)
            self._spreadsheet = client.open_by_key(self._sheet_id)
            return self._spreadsheet
        except ImportError as exc:
            raise DataStoreError(
                "Optional Google Sheets dependencies missing. Install with: pip install 'talentops-ai[sheets]'"
            ) from exc
        except Exception as exc:
            logger.exception("Failed to connect to Google Sheets")
            raise DataStoreError(f"Google Sheets connection failed: {exc}") from exc

    def _get_worksheet(self, title: str) -> Any:
        spreadsheet = self._get_spreadsheet()
        try:
            return spreadsheet.worksheet(title)
        except Exception:
            return spreadsheet.sheet1

    def list_employees(self, department: str | None = None, query: str | None = None) -> list[dict[str, Any]]:
        try:
            ws = self._get_worksheet("Employees")
            rows: list[dict[str, Any]] = ws.get_all_records()
        except DataStoreError:
            raise
        except Exception as exc:
            raise DataStoreError(f"Failed to read employees from Google Sheets: {exc}") from exc

        results: list[dict[str, Any]] = []
        for row in rows:
            normalized = {k.lower().replace(" ", "_"): v for k, v in row.items()}
            if department and str(normalized.get("department", "")).lower() != department.strip().lower():
                continue
            if query and query.strip().lower() not in str(normalized).lower():
                continue
            results.append(normalized)
        return results

    def get_employee(self, employee_id: str) -> dict[str, Any] | None:
        target = employee_id.strip().upper()
        for emp in self.list_employees():
            if str(emp.get("employee_id", "")).strip().upper() == target:
                return emp
        return None

    def add_employee(self, payload: dict[str, Any]) -> dict[str, Any]:
        validated = Employee.model_validate(payload).model_dump()
        if self.get_employee(validated["employee_id"]) is not None:
            raise DuplicateRecordError(f"Employee {validated['employee_id']} already exists.")
        safe = sanitize_row_for_export(validated)
        try:
            ws = self._get_worksheet("Employees")
            headers = ws.row_values(1)
            row = [safe.get(h.lower().replace(" ", "_"), "") for h in headers]
            ws.append_row(row, value_input_option="RAW")
            return validated
        except DataStoreError:
            raise
        except Exception as exc:
            raise DataStoreError(f"Failed to add employee in Google Sheets: {exc}") from exc

    def update_employee_salary(self, employee_id: str, new_salary: int) -> dict[str, Any]:
        if new_salary < 10_000 or new_salary > 50_000_000:
            raise ValueError("Salary must be between 10,000 and 50,000,000.")
        target = employee_id.strip().upper()
        try:
            ws = self._get_worksheet("Employees")
            headers = ws.row_values(1)
            lower_headers = [h.lower().replace(" ", "_") for h in headers]
            if "salary" not in lower_headers:
                raise DataStoreError("Salary column not found in Google Sheet.")
            salary_col = lower_headers.index("salary") + 1
            rows = ws.get_all_records()
            for idx, row in enumerate(rows, start=2):
                normalized = {k.lower().replace(" ", "_"): v for k, v in row.items()}
                if str(normalized.get("employee_id", "")).strip().upper() == target:
                    ws.update_cell(idx, salary_col, int(new_salary))
                    normalized["salary"] = int(new_salary)
                    return normalized
        except (DataStoreError, ValueError):
            raise
        except Exception as exc:
            raise DataStoreError(f"Failed to update salary in Google Sheets: {exc}") from exc
        raise RecordNotFoundError(f"Employee {target} not found.")

    def delete_employee(self, employee_id: str) -> dict[str, Any]:
        target = employee_id.strip().upper()
        try:
            ws = self._get_worksheet("Employees")
            rows = ws.get_all_records()
            for idx, row in enumerate(rows, start=2):
                normalized = {k.lower().replace(" ", "_"): v for k, v in row.items()}
                if str(normalized.get("employee_id", "")).strip().upper() == target:
                    ws.delete_rows(idx)
                    return normalized
        except DataStoreError:
            raise
        except Exception as exc:
            raise DataStoreError(f"Failed to delete employee in Google Sheets: {exc}") from exc
        raise RecordNotFoundError(f"Employee {target} not found.")

    # Candidate operations delegate to a validated in-memory workspace when a Candidates tab is absent.
    def list_candidates(
        self,
        department: str | None = None,
        role: str | None = None,
        stage: str | None = None,
        source: str | None = None,
        query: str | None = None,
        stale_only: bool = False,
    ) -> list[dict[str, Any]]:
        return self._fallback_candidates.list_candidates(department, role, stage, source, query, stale_only)

    def get_candidate(self, candidate_id: str) -> dict[str, Any] | None:
        return self._fallback_candidates.get_candidate(candidate_id)

    def add_candidate(self, payload: dict[str, Any]) -> dict[str, Any]:
        validated = Candidate.model_validate(payload).model_dump()
        return self._fallback_candidates.add_candidate(validated)

    def update_candidate_stage(self, candidate_id: str, new_stage: CandidateStage) -> dict[str, Any]:
        return self._fallback_candidates.update_candidate_stage(candidate_id, new_stage)

    def flag_stale_candidates(self, threshold_days: int = 10) -> list[dict[str, Any]]:
        return self._fallback_candidates.flag_stale_candidates(threshold_days)

    def reset(self) -> None:
        self._fallback_candidates.reset()
