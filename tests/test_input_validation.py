"""Tests for input validation hardening."""

from __future__ import annotations

import pytest


# ---------------------------------------------------------------------------
# _validate_model_name
# ---------------------------------------------------------------------------


def test_validate_model_name_valid():
    """Valid model names pass validation."""
    from mentat.api.app import _validate_model_name
    assert _validate_model_name("my_model") == "my_model"
    assert _validate_model_name("model-v2") == "model-v2"
    assert _validate_model_name("CamelCase123") == "CamelCase123"
    assert _validate_model_name("model.v1") == "model.v1"
    assert _validate_model_name("a") == "a"


def test_validate_model_name_with_spaces():
    """Model names with spaces are allowed (common in user-facing names)."""
    from mentat.api.app import _validate_model_name
    assert _validate_model_name("my model") == "my model"


def test_validate_model_name_rejects_empty():
    """Empty string is rejected."""
    from fastapi import HTTPException
    from mentat.api.app import _validate_model_name
    with pytest.raises(HTTPException) as exc_info:
        _validate_model_name("")
    assert exc_info.value.status_code == 400


def test_validate_model_name_rejects_slashes():
    """Path separators are rejected."""
    from fastapi import HTTPException
    from mentat.api.app import _validate_model_name
    with pytest.raises(HTTPException):
        _validate_model_name("../../etc/passwd")
    with pytest.raises(HTTPException):
        _validate_model_name("path/to/model")
    with pytest.raises(HTTPException):
        _validate_model_name("path\\to\\model")


def test_validate_model_name_rejects_dotdot():
    """Directory traversal sequences are rejected."""
    from fastapi import HTTPException
    from mentat.api.app import _validate_model_name
    with pytest.raises(HTTPException):
        _validate_model_name("..")
    with pytest.raises(HTTPException):
        _validate_model_name("../model")


def test_validate_model_name_rejects_leading_dot():
    """Names starting with dot are rejected (hidden files)."""
    from fastapi import HTTPException
    from mentat.api.app import _validate_model_name
    with pytest.raises(HTTPException):
        _validate_model_name(".hidden")


def test_validate_model_name_rejects_special_chars():
    """Special shell characters are rejected."""
    from fastapi import HTTPException
    from mentat.api.app import _validate_model_name
    for bad in ["`cmd`", "$(whoami)", "name;rm", "name|cat", "name>file", "name<file"]:
        with pytest.raises(HTTPException):
            _validate_model_name(bad)


def test_validate_model_name_rejects_too_long():
    """Names > 255 chars are rejected."""
    from fastapi import HTTPException
    from mentat.api.app import _validate_model_name
    with pytest.raises(HTTPException):
        _validate_model_name("a" * 300)


# ---------------------------------------------------------------------------
# _SAFE_NAME_RE pattern
# ---------------------------------------------------------------------------


def test_safe_name_regex_boundary():
    """Regex matches exactly at boundaries."""
    from mentat.api.app import _SAFE_NAME_RE
    assert _SAFE_NAME_RE.match("a") is not None  # min length 1
    assert _SAFE_NAME_RE.match("a" * 255) is not None  # max length 255
    assert _SAFE_NAME_RE.match("a" * 256) is None  # over max
    assert _SAFE_NAME_RE.match("") is None  # empty


# ---------------------------------------------------------------------------
# Feature store DB lock safety
# ---------------------------------------------------------------------------


def test_feature_store_db_lock_released_on_connect_error():
    """FeatureStoreDB releases lock if sqlite3.connect fails in _get_conn."""
    from unittest.mock import patch
    from mentat.feature_store.db import FeatureStoreDB
    import sqlite3

    # Create a working DB first
    db = FeatureStoreDB(":memory:")

    # Now simulate a failed reconnection
    db._conn = None  # Force reconnect
    with patch("sqlite3.connect", side_effect=sqlite3.OperationalError("disk full")):
        with pytest.raises(sqlite3.OperationalError, match="disk full"):
            db._get_conn()

    # Lock should be released — we can acquire it again without deadlock
    acquired = db._lock.acquire(timeout=1.0)
    assert acquired is True
    db._lock.release()


def test_feature_store_db_lock_normal_flow():
    """Normal _get_conn / _return_conn flow works correctly."""
    from mentat.feature_store.db import FeatureStoreDB
    db = FeatureStoreDB(":memory:")

    conn = db._get_conn()
    assert conn is not None
    db._return_conn(conn)

    # Lock should be free after return
    acquired = db._lock.acquire(timeout=1.0)
    assert acquired is True
    db._lock.release()


def test_feature_store_db_execute_releases_lock_on_error():
    """execute() releases the lock even if query fails."""
    from mentat.feature_store.db import FeatureStoreDB
    db = FeatureStoreDB(":memory:")

    with pytest.raises(Exception):
        db.execute("SELECT * FROM nonexistent_table_xyz")

    # Lock should be released
    acquired = db._lock.acquire(timeout=1.0)
    assert acquired is True
    db._lock.release()


def test_feature_store_db_execute_write_releases_lock_on_error():
    """execute_write() releases the lock even if query fails."""
    from mentat.feature_store.db import FeatureStoreDB
    db = FeatureStoreDB(":memory:")

    with pytest.raises(Exception):
        db.execute_write("INSERT INTO nonexistent_table_xyz VALUES (1)")

    # Lock should be released
    acquired = db._lock.acquire(timeout=1.0)
    assert acquired is True
    db._lock.release()
