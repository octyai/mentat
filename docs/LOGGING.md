# Logging and observability

Mentat uses Python’s standard `logging` module. When the **API** or **CLI** runs, it calls `mentat.log_config.configure_logging()`, which reads the environment and optionally enables structured (JSON) logging.

## Structured (JSON) logging

Set **`MENTAT_JSON_LOGS=1`** (or `true` / `yes`) to make the `mentat` logger emit one JSON object per line. Useful for:

- CI and log aggregation (parse by line)
- Debugging and observability

Each log line is a single JSON object with at least:

- `ts`: ISO8601 timestamp (UTC)
- `level`: e.g. `INFO`, `WARNING`, `ERROR`
- `logger`: logger name (e.g. `mentat`)
- `message`: log message

If an exception is logged, an `exc` field is added with the traceback.

Example (with `logging.getLogger("mentat").info("Pipeline started")` and `MENTAT_JSON_LOGS=1`):

```json
{"ts": "2025-02-20T12:00:00.000000+00:00", "level": "INFO", "logger": "mentat", "message": "Pipeline started"}
```

The CLI and API do not yet emit many log records; this setup allows future code to use `logging.getLogger("mentat").info(...)` and have it appear as JSON when the env is set.

## Default behavior

If `MENTAT_JSON_LOGS` is not set or is false, `configure_logging()` does nothing; the root or mentat logger keeps its existing configuration (or Python defaults).
