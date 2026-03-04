"""Structured logging configuration with correlation ID support.

Human-readable file logging for tail -f (MENTAT_LOG_FILE).
JSON structured logging for CI and log aggregation (MENTAT_JSON_LOGS).
Correlation IDs (request_id, job_id, model_id) injected from context vars.
"""

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

# Human-readable format for tail -f: "14:23:01 INFO     mentat.pipeline.run  pipeline start"
HUMAN_FORMAT = "%(asctime)s %(levelname)-8s %(name)s  %(message)s"
HUMAN_DATE_FORMAT = "%H:%M:%S"

# Dynamic level control
_current_level: str = "INFO"


class StructuredFormatter(logging.Formatter):
    """JSON formatter with correlation ID context binding.

    Produces one JSON object per line with:
    - ts, level, logger, message (always)
    - request_id, job_id, model_id (from context vars, when set)
    - exc (when exception info present)
    - extra fields from record.__dict__ (when using logger.info("msg", extra={...}))
    """

    # Fields that are standard LogRecord attributes (not extra)
    _SKIP_FIELDS = {
        "name", "msg", "args", "created", "relativeCreated", "exc_info",
        "exc_text", "stack_info", "lineno", "funcName", "pathname",
        "filename", "module", "thread", "threadName", "processName",
        "process", "message", "levelname", "levelno", "msecs",
        "taskName",
    }

    def format(self, record: logging.LogRecord) -> str:
        obj: dict[str, Any] = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }

        # Add correlation context
        try:
            from mentat.api.middleware import get_correlation_context

            ctx = get_correlation_context()
            if ctx:
                obj.update(ctx)
        except ImportError:
            pass

        # Add extra fields from record
        for key, val in record.__dict__.items():
            if key not in self._SKIP_FIELDS and not key.startswith("_"):
                try:
                    json.dumps(val)  # Only include JSON-serializable values
                    obj[key] = val
                except (TypeError, ValueError):
                    obj[key] = str(val)

        if record.exc_info:
            obj["exc"] = self.formatException(record.exc_info)

        return json.dumps(obj, default=str)


# Backward-compatible alias so existing tests and code that import JsonFormatter keep working.
JsonFormatter = StructuredFormatter


class HumanFormatter(logging.Formatter):
    """Human-readable formatter with optional correlation context prefix."""

    def __init__(self) -> None:
        super().__init__(HUMAN_FORMAT, datefmt=HUMAN_DATE_FORMAT)

    def format(self, record: logging.LogRecord) -> str:
        base = super().format(record)
        try:
            from mentat.api.middleware import get_correlation_context

            ctx = get_correlation_context()
            if ctx:
                prefix = " ".join(f"{k}={v}" for k, v in ctx.items() if v)
                if prefix:
                    return f"{base}  [{prefix}]"
        except ImportError:
            pass
        return base


def configure_logging(
    *,
    json_logs: bool | None = None,
    log_file: str | None = None,
    log_level: str | None = None,
) -> None:
    """Configure the mentat logger with structured formatting.

    Reads from env vars when keyword args are None:
      MENTAT_JSON_LOGS  - "1"/"true"/"yes" for JSON format
      MENTAT_LOG_FILE   - file path for FileHandler
      MENTAT_LOG_LEVEL  - DEBUG / INFO (default) / WARNING

    Always ensures a StreamHandler exists so console output works. Adds a FileHandler
    when log_file is set. Idempotent: checks existing handlers before adding.

    Args:
        json_logs: If None, read from MENTAT_JSON_LOGS env; if True/False, use that.
        log_file: If None, read from MENTAT_LOG_FILE env; file path for FileHandler.
        log_level: If None, read from MENTAT_LOG_LEVEL env; default INFO.
    """
    global _current_level

    if json_logs is None:
        json_logs = os.environ.get("MENTAT_JSON_LOGS", "").strip().lower() in ("1", "true", "yes")
    if log_file is None:
        log_file = os.environ.get("MENTAT_LOG_FILE", "").strip() or None
    if log_level is None:
        log_level = os.environ.get("MENTAT_LOG_LEVEL", "").strip().upper() or "INFO"

    level = getattr(logging, log_level, logging.INFO)
    _current_level = log_level

    log = logging.getLogger("mentat")
    log.setLevel(level)

    # Formatter
    if json_logs:
        formatter: logging.Formatter = StructuredFormatter()
    else:
        formatter = HumanFormatter()

    # StreamHandler (idempotent)
    has_stream = any(
        isinstance(h, logging.StreamHandler) and not isinstance(h, logging.FileHandler)
        for h in log.handlers
    )
    if not has_stream:
        stream_handler = logging.StreamHandler()
        stream_handler.setFormatter(formatter)
        log.addHandler(stream_handler)
    else:
        # Update existing handler's formatter
        for h in log.handlers:
            if isinstance(h, logging.StreamHandler) and not isinstance(h, logging.FileHandler):
                h.setFormatter(formatter)

    # FileHandler (idempotent)
    if log_file:
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        resolved = str(log_path.resolve())
        has_file = any(
            isinstance(h, logging.FileHandler) and h.baseFilename == resolved
            for h in log.handlers
        )
        if not has_file:
            file_handler = logging.FileHandler(resolved)
            file_handler.setFormatter(formatter)
            log.addHandler(file_handler)


def set_log_level(level: str) -> str:
    """Dynamically change log level at runtime. Returns previous level."""
    global _current_level
    prev = _current_level
    numeric = getattr(logging, level.upper(), None)
    if numeric is None:
        raise ValueError(f"Invalid log level: {level}")
    logging.getLogger("mentat").setLevel(numeric)
    _current_level = level.upper()
    return prev


def get_log_level() -> str:
    """Get current log level name."""
    return _current_level
