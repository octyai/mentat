# Optional structured (JSON) logging for CI and observability.
# Human-readable file logging for tail -f (MENTAT_LOG_FILE).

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


class JsonFormatter(logging.Formatter):
    """Format log records as one JSON object per line (for CI and log aggregation)."""

    def format(self, record: logging.LogRecord) -> str:
        obj: dict[str, Any] = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info:
            obj["exc"] = self.formatException(record.exc_info)
        return json.dumps(obj)


def configure_logging(
    *,
    json_logs: bool | None = None,
    log_file: str | None = None,
    log_level: str | None = None,
) -> None:
    """Configure the mentat logger. Call once at app/CLI startup.

    Reads from env vars when keyword args are None:
      MENTAT_JSON_LOGS  - "1"/"true"/"yes" for JSON format on all handlers
      MENTAT_LOG_FILE   - file path for a FileHandler (parent dirs created automatically)
      MENTAT_LOG_LEVEL  - DEBUG / INFO (default) / WARNING

    Always ensures a StreamHandler exists so console output works. Adds a FileHandler
    when log_file is set. Idempotent: checks existing handlers before adding.

    Args:
        json_logs: If None, read from MENTAT_JSON_LOGS env; if True/False, use that.
        log_file: If None, read from MENTAT_LOG_FILE env; file path for FileHandler.
        log_level: If None, read from MENTAT_LOG_LEVEL env; default INFO.
    """
    if json_logs is None:
        json_logs = os.environ.get("MENTAT_JSON_LOGS", "").strip().lower() in ("1", "true", "yes")
    if log_file is None:
        log_file = os.environ.get("MENTAT_LOG_FILE", "").strip() or None
    if log_level is None:
        log_level = os.environ.get("MENTAT_LOG_LEVEL", "").strip().upper() or "INFO"

    level = getattr(logging, log_level, logging.INFO)

    log = logging.getLogger("mentat")
    log.setLevel(level)

    # Formatter: JSON or human-readable
    if json_logs:
        formatter: logging.Formatter = JsonFormatter()
    else:
        formatter = logging.Formatter(HUMAN_FORMAT, datefmt=HUMAN_DATE_FORMAT)

    # StreamHandler (idempotent: skip if one already exists)
    has_stream = any(isinstance(h, logging.StreamHandler) and not isinstance(h, logging.FileHandler) for h in log.handlers)
    if not has_stream:
        stream_handler = logging.StreamHandler()
        stream_handler.setFormatter(formatter)
        log.addHandler(stream_handler)

    # FileHandler (idempotent: skip if one already points to the same path)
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
