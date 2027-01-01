from __future__ import annotations

import pytest

from townlight_permitting import main as mod


@pytest.mark.parametrize("blank", ["", "   ", "\t\n"])
def test_blank_db_url_treated_as_unconfigured(
    monkeypatch: pytest.MonkeyPatch, blank: str
) -> None:
    monkeypatch.setenv("TOWNLIGHT_PERMITTING_INTAKE_DB_URL", blank)
    assert mod._intake_database_url() is None


def test_db_url_strips_whitespace(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TOWNLIGHT_PERMITTING_INTAKE_DB_URL", "  sqlite:///./test.db  ")
    result = mod._intake_database_url()
    assert result is not None and result.strip() == result
