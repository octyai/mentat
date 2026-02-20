# Optional structured (JSON) logging for CI and observability.

from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timezone
from typing import Any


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


def configure_logging(*, json_logs: bool | None = None) -> None:
    """Configure the mentat logger. Call once at app/CLI startup.

    When json_logs is True (or MENTAT_JSON_LOGS env is set to a truthy value),
    the 'mentat' logger gets a handler that emits one JSON object per line.
    Otherwise, no change (use default or existing configuration).

    Args:
        json_logs: If None, read from MENTAT_JSON_LOGS env; if True/False, use that.
    """
    if json_logs is None:
        json_logs = os.environ.get("MENTAT_JSON_LOGS", "").strip().lower() in ("1", "true", "yes")
    if not json_logs:
        return
    log = logging.getLogger("mentat")
    if not log.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(JsonFormatter())
        log.addHandler(handler)
        log.setLevel(logging.INFO)
