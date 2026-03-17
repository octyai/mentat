"""Database configuration — parses DATABASE_URL or falls back to SQLite."""

from __future__ import annotations

import os
import threading
from dataclasses import dataclass, field


@dataclass
class DatabaseConfig:
    """Parsed database configuration."""

    url: str = ""
    backend: str = "sqlite"           # "sqlite" or "postgresql"
    host: str = "localhost"
    port: int = 5432
    database: str = ""
    username: str = ""
    password: str = ""
    max_connections: int = 20
    ssl_mode: str = "prefer"
    schema_mentat: str = "mentat"
    schema_crank: str = "crank"
    schema_timeseries: str = "timeseries"
    # SQLite-specific (only used when backend == "sqlite")
    sqlite_dir: str = ""              # Directory for .db files


def parse_database_url(url: str) -> DatabaseConfig:
    """Parse a DATABASE_URL into a DatabaseConfig."""
    if not url or url.startswith("sqlite"):
        # SQLite: sqlite:///path/to/dir or empty
        path = ""
        if url.startswith("sqlite:///"):
            path = url[len("sqlite:///"):]
        return DatabaseConfig(
            url=url,
            backend="sqlite",
            sqlite_dir=path,
        )

    # PostgreSQL: postgres://user:pass@host:port/dbname?sslmode=...
    # Also accept postgresql://
    cleaned = url
    if cleaned.startswith("postgres://"):
        cleaned = "postgresql://" + cleaned[len("postgres://"):]

    if not cleaned.startswith("postgresql://"):
        raise ValueError(f"Unsupported DATABASE_URL scheme: {url}")

    remainder = cleaned[len("postgresql://"):]

    # Split off query params
    params_str = ""
    if "?" in remainder:
        remainder, params_str = remainder.rsplit("?", 1)

    # user:pass@host:port/dbname
    auth = ""
    if "@" in remainder:
        auth, remainder = remainder.split("@", 1)

    username = ""
    password = ""
    if auth:
        if ":" in auth:
            username, password = auth.split(":", 1)
        else:
            username = auth

    host = "localhost"
    port = 5432
    database = ""
    if "/" in remainder:
        hostport, database = remainder.split("/", 1)
    else:
        hostport = remainder

    if ":" in hostport:
        host, port_str = hostport.split(":", 1)
        port = int(port_str)
    else:
        host = hostport

    # Parse query params
    ssl_mode = "prefer"
    if params_str:
        for param in params_str.split("&"):
            if "=" in param:
                k, v = param.split("=", 1)
                if k == "sslmode":
                    ssl_mode = v

    return DatabaseConfig(
        url=url,
        backend="postgresql",
        host=host,
        port=port,
        database=database,
        username=username,
        password=password,
        ssl_mode=ssl_mode,
    )


_config: DatabaseConfig | None = None
_config_lock = threading.Lock()


def get_config() -> DatabaseConfig:
    """Get the global database config (parsed once from environment)."""
    global _config
    if _config is not None:
        return _config
    with _config_lock:
        if _config is not None:
            return _config
        url = os.environ.get("DATABASE_URL", "")
        cfg = parse_database_url(url)

        # Override from individual env vars
        max_conn = os.environ.get("DATABASE_MAX_CONNECTIONS")
        if max_conn:
            cfg.max_connections = int(max_conn)

        schema_m = os.environ.get("DATABASE_SCHEMA_MENTAT")
        if schema_m:
            cfg.schema_mentat = schema_m

        schema_c = os.environ.get("DATABASE_SCHEMA_CRANK")
        if schema_c:
            cfg.schema_crank = schema_c

        schema_ts = os.environ.get("DATABASE_SCHEMA_TIMESERIES")
        if schema_ts:
            cfg.schema_timeseries = schema_ts

        ssl = os.environ.get("DATABASE_SSL_MODE")
        if ssl:
            cfg.ssl_mode = ssl

        _config = cfg
        return _config


def reset_config() -> None:
    """Reset global config (for tests)."""
    global _config
    with _config_lock:
        _config = None
