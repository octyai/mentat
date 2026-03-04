"""Tests for structured logging with correlation IDs (M-PRD-047)."""

from __future__ import annotations

import json
import logging
import os

import pytest
from fastapi import FastAPI
from starlette.testclient import TestClient

from mentat.api.middleware import (
    CorrelationIdMiddleware,
    bind_job_context,
    clear_job_context,
    get_correlation_context,
    job_id_var,
    model_id_var,
    request_id_var,
)
from mentat.log_config import (
    HumanFormatter,
    StructuredFormatter,
    configure_logging,
    get_log_level,
    set_log_level,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_record(
    msg: str = "test message",
    level: int = logging.INFO,
    name: str = "mentat.test",
    exc_info: object = None,
    extra: dict | None = None,
) -> logging.LogRecord:
    record = logging.LogRecord(
        name=name,
        level=level,
        pathname="",
        lineno=0,
        msg=msg,
        args=(),
        exc_info=exc_info,
    )
    if extra:
        for k, v in extra.items():
            setattr(record, k, v)
    return record


@pytest.fixture(autouse=True)
def _clean_correlation_ctx():
    """Ensure correlation context vars are cleared between tests."""
    request_id_var.set("")
    job_id_var.set("")
    model_id_var.set("")
    yield
    request_id_var.set("")
    job_id_var.set("")
    model_id_var.set("")


@pytest.fixture
def reset_logging():
    """Clear mentat logger handlers before and after test."""
    log = logging.getLogger("mentat")
    log.handlers.clear()
    yield
    log.handlers.clear()


# ---------------------------------------------------------------------------
# StructuredFormatter tests
# ---------------------------------------------------------------------------


def test_structured_formatter_basic() -> None:
    """StructuredFormatter produces valid JSON with ts, level, logger, message."""
    formatter = StructuredFormatter()
    record = _make_record()
    out = formatter.format(record)
    obj = json.loads(out)
    assert obj["level"] == "INFO"
    assert obj["logger"] == "mentat.test"
    assert obj["message"] == "test message"
    assert "ts" in obj


def test_structured_formatter_with_correlation() -> None:
    """When correlation context vars are set, they appear in the JSON output."""
    request_id_var.set("req-123")
    job_id_var.set("job-456")
    model_id_var.set("mdl-789")

    formatter = StructuredFormatter()
    record = _make_record()
    out = formatter.format(record)
    obj = json.loads(out)

    assert obj["request_id"] == "req-123"
    assert obj["job_id"] == "job-456"
    assert obj["model_id"] == "mdl-789"


def test_structured_formatter_with_exception() -> None:
    """Exception info is included under the 'exc' key."""
    formatter = StructuredFormatter()
    try:
        raise ValueError("boom")
    except ValueError:
        import sys
        exc_info = sys.exc_info()

    record = _make_record(exc_info=exc_info)
    out = formatter.format(record)
    obj = json.loads(out)

    assert "exc" in obj
    assert "ValueError" in obj["exc"]
    assert "boom" in obj["exc"]


def test_structured_formatter_extra_fields() -> None:
    """Extra fields passed via logger.info(..., extra={}) appear in output."""
    formatter = StructuredFormatter()
    record = _make_record(extra={"foo": "bar", "count": 42})
    out = formatter.format(record)
    obj = json.loads(out)

    assert obj["foo"] == "bar"
    assert obj["count"] == 42


# ---------------------------------------------------------------------------
# HumanFormatter tests
# ---------------------------------------------------------------------------


def test_human_formatter_basic() -> None:
    """HumanFormatter produces a human-readable string."""
    formatter = HumanFormatter()
    record = _make_record()
    out = formatter.format(record)
    assert "INFO" in out
    assert "mentat.test" in out
    assert "test message" in out


def test_human_formatter_with_correlation() -> None:
    """When correlation context is set, HumanFormatter appends [key=val] suffix."""
    request_id_var.set("req-abc")
    formatter = HumanFormatter()
    record = _make_record()
    out = formatter.format(record)

    assert "[request_id=req-abc]" in out


# ---------------------------------------------------------------------------
# CorrelationIdMiddleware tests
# ---------------------------------------------------------------------------


def test_correlation_middleware_sets_request_id() -> None:
    """Middleware sets X-Request-Id response header with a generated UUID."""
    app = FastAPI()
    app.add_middleware(CorrelationIdMiddleware)

    @app.get("/test")
    def _test():
        return {"ok": True}

    client = TestClient(app)
    resp = client.get("/test")
    assert resp.status_code == 200
    assert "X-Request-Id" in resp.headers
    # Should be a valid UUID-style string (36 chars with hyphens)
    rid = resp.headers["X-Request-Id"]
    assert len(rid) == 36


def test_correlation_middleware_preserves_incoming_id() -> None:
    """If client sends X-Request-Id, middleware echoes it back."""
    app = FastAPI()
    app.add_middleware(CorrelationIdMiddleware)

    @app.get("/test")
    def _test():
        return {"ok": True}

    client = TestClient(app)
    resp = client.get("/test", headers={"X-Request-Id": "my-custom-id"})
    assert resp.status_code == 200
    assert resp.headers["X-Request-Id"] == "my-custom-id"


def test_correlation_middleware_extracts_model_id() -> None:
    """Middleware extracts model_id from /api/models/{model_id} paths."""
    captured: dict = {}

    app = FastAPI()
    app.add_middleware(CorrelationIdMiddleware)

    @app.get("/api/models/{model_id}")
    def _test(model_id: str):
        captured.update(get_correlation_context())
        return {"model_id": model_id}

    client = TestClient(app)
    resp = client.get("/api/models/mymodel")
    assert resp.status_code == 200
    assert captured.get("model_id") == "mymodel"


# ---------------------------------------------------------------------------
# bind_job_context / clear_job_context tests
# ---------------------------------------------------------------------------


def test_bind_job_context() -> None:
    """bind_job_context sets job_id and model_id; get_correlation_context reflects them."""
    bind_job_context(job_id="j-100", model_id="m-200")
    ctx = get_correlation_context()
    assert ctx["job_id"] == "j-100"
    assert ctx["model_id"] == "m-200"

    clear_job_context()
    ctx2 = get_correlation_context()
    assert "job_id" not in ctx2
    assert "model_id" not in ctx2


# ---------------------------------------------------------------------------
# set_log_level / configure_logging tests
# ---------------------------------------------------------------------------


def test_set_log_level() -> None:
    """set_log_level changes level and returns the previous one."""
    # Ensure known starting state
    set_log_level("INFO")
    prev = set_log_level("DEBUG")
    assert prev == "INFO"
    assert get_log_level() == "DEBUG"
    # Restore
    set_log_level("INFO")


def test_configure_logging_json(reset_logging: None) -> None:
    """configure_logging with json_logs=True attaches StructuredFormatter."""
    configure_logging(json_logs=True)
    log = logging.getLogger("mentat")
    formatters = [h.formatter for h in log.handlers]
    assert any(isinstance(f, StructuredFormatter) for f in formatters)
