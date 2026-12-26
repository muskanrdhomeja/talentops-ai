"""Unit tests for the optional GoogleSheetsStore using mocked gspread."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock

import pytest

from backend.data.google_sheets import SHEETS_SCOPE, GoogleSheetsStore
from backend.data.store import DataStoreError


def test_sheets_scope_is_least_privilege() -> None:
    assert SHEETS_SCOPE == ["https://www.googleapis.com/auth/spreadsheets"]


def test_missing_config_raises_datastore_error() -> None:
    with pytest.raises(DataStoreError):
        GoogleSheetsStore(sheet_id="", credentials_path="")
    with pytest.raises(DataStoreError):
        GoogleSheetsStore(sheet_id="abc", credentials_path="/nonexistent/creds.json")


def test_sheets_crud_and_formula_escaping(tmp_path: Path) -> None:
    creds = tmp_path / "dummy.json"
    creds.write_text('{"type":"service_account"}', encoding="utf-8")

    fake_ws = MagicMock()
    fake_ws.get_all_records.return_value = [
        {"Employee ID": "EMP001", "Name": "Alice", "Salary": 100000, "Department": "Engineering"}
    ]
    fake_ws.row_values.return_value = ["Employee ID", "Name", "Age", "Department", "Designation", "City", "Email", "Phone", "Salary", "Status"]
    fake_spreadsheet = MagicMock()
    fake_spreadsheet.worksheet.return_value = fake_ws

    store = GoogleSheetsStore(sheet_id="sheet123", credentials_path=str(creds))
    store._spreadsheet = fake_spreadsheet  # Inject mocked spreadsheet handle

    emps = store.list_employees()
    assert len(emps) == 1
    assert emps[0]["employee_id"] == "EMP001"

    store.add_employee(
        {
            "employee_id": "EMP002",
            "name": "=FORMULA_ATTACK",
            "age": 29,
            "department": "Engineering",
            "designation": "Engineer",
            "city": "Pune",
            "email": "emp2@example.com",
            "phone": "555-0199",
            "salary": 150000,
            "status": "Active",
        }
    )
    appended_row = fake_ws.append_row.call_args.args[0]
    assert appended_row[1] == "'=FORMULA_ATTACK"
    assert fake_ws.append_row.call_args.kwargs["value_input_option"] == "RAW"
