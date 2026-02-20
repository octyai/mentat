# Log config: JSON formatter and configure_logging.

import json
import logging
import os

import pytest

from mentat.log_config import JsonFormatter, configure_logging


def test_json_formatter_produces_valid_json() -> None:
    """JsonFormatter outputs a single-line JSON object."""
    formatter = JsonFormatter()
    record = logging.LogRecord(
        name="mentat",
        level=logging.INFO,
        pathname="",
        lineno=0,
        msg="test message",
        args=(),
        exc_info=None,
    )
    out = formatter.format(record)
    obj = json.loads(out)
    assert obj["level"] == "INFO"
    assert obj["logger"] == "mentat"
    assert obj["message"] == "test message"
    assert "ts" in obj


def test_configure_logging_json_env(reset_logging: None) -> None:
    """When MENTAT_JSON_LOGS=1, mentat logger gets a JSON handler."""
    os.environ["MENTAT_JSON_LOGS"] = "1"
    try:
        configure_logging()
        log = logging.getLogger("mentat")
        assert any(isinstance(h.formatter, JsonFormatter) for h in log.handlers)
    finally:
        os.environ.pop("MENTAT_JSON_LOGS", None)
        log = logging.getLogger("mentat")
        log.handlers.clear()


@pytest.fixture
def reset_logging() -> None:
    """Clear mentat logger handlers before test so configure_logging can add one."""
    log = logging.getLogger("mentat")
    log.handlers.clear()
    yield
    log.handlers.clear()
