"""Backend factory — creates and caches the global database backend."""

from __future__ import annotations

import logging
import threading
from typing import Any

from mentat.db.backend import DatabaseBackend
from mentat.db.config import get_config

logger = logging.getLogger(__name__)

_backend: DatabaseBackend | None = None
_backend_lock = threading.Lock()


def get_backend() -> DatabaseBackend:
    """Get or create the global database backend.

    Returns SqliteBackend or PgBackend based on DATABASE_URL environment variable.
    Thread-safe singleton.
    """
    global _backend
    if _backend is not None:
        return _backend
    with _backend_lock:
        if _backend is not None:
            return _backend
        _backend = _create_backend()
        return _backend


def _create_backend() -> DatabaseBackend:
    """Create a new backend from current config."""
    config = get_config()

    if config.backend == "postgresql":
        from mentat.db.pg_backend import PgBackend

        # Build conninfo from parsed config
        conninfo = config.url
        if conninfo.startswith("postgres://"):
            conninfo = "postgresql://" + conninfo[len("postgres://"):]

        backend = PgBackend(
            conninfo=conninfo,
            max_connections=config.max_connections,
        )
        # Ensure schemas exist
        backend.ensure_schemas([
            config.schema_mentat,
            config.schema_timeseries,
        ])
        logger.info("database backend: postgresql (pool=%d)", config.max_connections)
        return backend

    else:
        from mentat.db.sqlite_backend import SqliteBackend

        # Default SQLite uses the current directory
        db_path = config.sqlite_dir if config.sqlite_dir else ":memory:"
        backend = SqliteBackend(
            db_path=db_path,
            max_connections=config.max_connections,
        )
        logger.info("database backend: sqlite (%s)", db_path)
        return backend


def create_sqlite_backend(
    db_path: str,
    max_connections: int = 5,
) -> "DatabaseBackend":
    """Create a standalone SQLite backend (not the global singleton).

    Used by DB modules that need their own database file.
    """
    from mentat.db.sqlite_backend import SqliteBackend

    return SqliteBackend(
        db_path=db_path,
        max_connections=max_connections,
    )


def close_backend() -> None:
    """Close the global backend."""
    global _backend
    with _backend_lock:
        if _backend is not None:
            _backend.close()
            _backend = None


def reset_backend() -> None:
    """Reset the global backend (for tests). Same as close_backend."""
    close_backend()
