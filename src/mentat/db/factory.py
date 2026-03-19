"""Backend factory — creates and caches the global PostgreSQL backend."""

from __future__ import annotations

import logging
import threading

from mentat.db.backend import DatabaseBackend
from mentat.db.config import get_config

logger = logging.getLogger(__name__)

_backend: DatabaseBackend | None = None
_backend_lock = threading.Lock()


def get_backend() -> DatabaseBackend:
    """Get or create the global PostgreSQL database backend.

    Thread-safe singleton. Requires DATABASE_URL to be set.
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
    """Create a new PgBackend from current config."""
    config = get_config()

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
