"""Tests for LocalDemoStore CRUD, validation, duplicate protection, and formula escaping."""

from __future__ import annotations

import pytest

from backend.data.store import (
    DuplicateRecordError,
    LocalDemoStore,
    RecordNotFoundError,
)
from backend.security import sanitize_row_for_export, sanitize_spreadsheet_cell


def test_seed_counts(demo_store: LocalDemoStore) -> None:
    assert len(demo_store.list_employees()) == 18
    assert len(demo_store.list_candidates()) == 28


def test_filter_candidates(demo_store: LocalDemoStore) -> None:
    eng_interviews = demo_store.list_candidates(department="Engineering", stage="Interview")
    assert len(eng_interviews) >= 3
    assert all(c["department"] == "Engineering" and c["stage"] == "Interview" for c in eng_interviews)


def test_duplicate_employee_blocked(demo_store: LocalDemoStore) -> None:
    existing = demo_store.get_employee("EMP001")
    assert existing is not None
    with pytest.raises(DuplicateRecordError):
        demo_store.add_employee(existing)


def test_update_salary_validation_and_not_found(demo_store: LocalDemoStore) -> None:
    updated = demo_store.update_employee_salary("emp001", 2_800_000)
    assert updated["salary"] == 2_800_000

    with pytest.raises(ValueError):
        demo_store.update_employee_salary("EMP001", -5000)

    with pytest.raises(RecordNotFoundError):
        demo_store.update_employee_salary("EMP999", 500_000)


def test_delete_employee_and_reset(demo_store: LocalDemoStore) -> None:
    removed = demo_store.delete_employee("EMP017")
    assert removed["employee_id"] == "EMP017"
    assert demo_store.get_employee("EMP017") is None

    with pytest.raises(RecordNotFoundError):
        demo_store.delete_employee("EMP017")

    demo_store.reset()
    assert demo_store.get_employee("EMP017") is not None


def test_flag_stale_candidates(demo_store: LocalDemoStore) -> None:
    flagged = demo_store.flag_stale_candidates(threshold_days=10)
    assert len(flagged) >= 5
    assert all(c["flagged_stale"] is True for c in flagged)


def test_formula_injection_sanitization() -> None:
    assert sanitize_spreadsheet_cell("=HYPERLINK('http://evil')") == "'=HYPERLINK('http://evil')"
    assert sanitize_spreadsheet_cell("+cmd|' /C calc'!A0") == "'+cmd|' /C calc'!A0"
    assert sanitize_spreadsheet_cell("-1+1") == "'-1+1"
    assert sanitize_spreadsheet_cell("@SUM(A1)") == "'@SUM(A1)"
    assert sanitize_spreadsheet_cell("Normal Name") == "Normal Name"
    row = sanitize_row_for_export({"name": "=BAD", "salary": 100000})
    assert row["name"] == "'=BAD"
    assert row["salary"] == 100000
