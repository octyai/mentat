"""Tests for input validation hardening."""

from __future__ import annotations

from typing import Any

import pytest


# ---------------------------------------------------------------------------
# MockBackend for feature store tests
# ---------------------------------------------------------------------------


class _MockBackend:
    """Minimal mock backend for FeatureStoreDB tests."""

    def __init__(self) -> None:
        self._closed = False

    def execute(self, sql: str, params: tuple = ()) -> int:
        if self._closed:
            raise RuntimeError("backend is closed")
        raise Exception(f"Unknown table in: {sql!r}")

    def executemany(self, sql: str, params_list: list[tuple]) -> int:
        return 0

    def fetch_one(self, sql: str, params: tuple = ()) -> dict[str, Any] | None:
        return None

    def fetch_all(self, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
        raise Exception(f"Unknown table in: {sql!r}")

    def execute_script(self, sql: str) -> None:
        pass  # DDL is a no-op

    def close(self) -> None:
        self._closed = True

    @property
    def dialect(self) -> str:
        return "postgresql"

    @property
    def is_closed(self) -> bool:
        return self._closed


# ---------------------------------------------------------------------------
# _validate_model_name
# ---------------------------------------------------------------------------


def test_validate_model_name_valid():
    """Valid model names pass validation."""
    from mentat.api.singletons import _validate_model_name
    assert _validate_model_name("my_model") == "my_model"
    assert _validate_model_name("model-v2") == "model-v2"
    assert _validate_model_name("CamelCase123") == "CamelCase123"
    assert _validate_model_name("model.v1") == "model.v1"
    assert _validate_model_name("a") == "a"


def test_validate_model_name_with_spaces():
    """Model names with spaces are allowed (common in user-facing names)."""
    from mentat.api.singletons import _validate_model_name
    assert _validate_model_name("my model") == "my model"


def test_validate_model_name_rejects_empty():
    """Empty string is rejected."""
    from fastapi import HTTPException
    from mentat.api.singletons import _validate_model_name
    with pytest.raises(HTTPException) as exc_info:
        _validate_model_name("")
    assert exc_info.value.status_code == 400


def test_validate_model_name_rejects_slashes():
    """Path separators are rejected."""
    from fastapi import HTTPException
    from mentat.api.singletons import _validate_model_name
    with pytest.raises(HTTPException):
        _validate_model_name("../../etc/passwd")
    with pytest.raises(HTTPException):
        _validate_model_name("path/to/model")
    with pytest.raises(HTTPException):
        _validate_model_name("path\\to\\model")


def test_validate_model_name_rejects_dotdot():
    """Directory traversal sequences are rejected."""
    from fastapi import HTTPException
    from mentat.api.singletons import _validate_model_name
    with pytest.raises(HTTPException):
        _validate_model_name("..")
    with pytest.raises(HTTPException):
        _validate_model_name("../model")


def test_validate_model_name_rejects_leading_dot():
    """Names starting with dot are rejected (hidden files)."""
    from fastapi import HTTPException
    from mentat.api.singletons import _validate_model_name
    with pytest.raises(HTTPException):
        _validate_model_name(".hidden")


def test_validate_model_name_rejects_special_chars():
    """Special shell characters are rejected."""
    from fastapi import HTTPException
    from mentat.api.singletons import _validate_model_name
    for bad in ["`cmd`", "$(whoami)", "name;rm", "name|cat", "name>file", "name<file"]:
        with pytest.raises(HTTPException):
            _validate_model_name(bad)


def test_validate_model_name_rejects_too_long():
    """Names > 255 chars are rejected."""
    from fastapi import HTTPException
    from mentat.api.singletons import _validate_model_name
    with pytest.raises(HTTPException):
        _validate_model_name("a" * 300)


# ---------------------------------------------------------------------------
# _SAFE_NAME_RE pattern
# ---------------------------------------------------------------------------


def test_safe_name_regex_boundary():
    """Regex matches exactly at boundaries."""
    from mentat.api.singletons import _SAFE_NAME_RE
    assert _SAFE_NAME_RE.match("a") is not None  # min length 1
    assert _SAFE_NAME_RE.match("a" * 255) is not None  # max length 255
    assert _SAFE_NAME_RE.match("a" * 256) is None  # over max
    assert _SAFE_NAME_RE.match("") is None  # empty


# ---------------------------------------------------------------------------
# Feature store DB lock safety
# ---------------------------------------------------------------------------


def test_feature_store_db_backend_attribute():
    """FeatureStoreDB exposes _backend and it is a DatabaseBackend."""
    from mentat.db.backend import DatabaseBackend
    from mentat.feature_store.db import FeatureStoreDB

    backend = _MockBackend()
    db = FeatureStoreDB(backend=backend)
    assert isinstance(db._backend, DatabaseBackend)


def test_feature_store_db_injected_backend_not_closed_on_close():
    """When a backend is injected, close() on FeatureStoreDB does not close it."""
    from mentat.feature_store.db import FeatureStoreDB

    shared = _MockBackend()
    db = FeatureStoreDB(backend=shared)
    db.close()
    # The shared backend must still be usable (FeatureStoreDB does not own it)
    assert not shared.is_closed


def test_feature_store_db_execute_raises_on_bad_table():
    """execute() propagates errors from the backend on unknown tables."""
    from mentat.feature_store.db import FeatureStoreDB

    backend = _MockBackend()
    db = FeatureStoreDB(backend=backend)
    with pytest.raises(Exception):
        db.execute("SELECT * FROM nonexistent_table_xyz")


def test_feature_store_db_execute_write_raises_on_bad_table():
    """execute_write() propagates errors from the backend on unknown tables."""
    from mentat.feature_store.db import FeatureStoreDB

    backend = _MockBackend()
    db = FeatureStoreDB(backend=backend)
    with pytest.raises(Exception):
        db.execute_write("INSERT INTO nonexistent_table_xyz VALUES (1)")
