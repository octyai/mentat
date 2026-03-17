"""Database abstraction layer — supports SQLite and PostgreSQL backends.

Usage:
    from mentat.db import get_backend, DatabaseBackend

    backend = get_backend()  # Returns SQLite or PG based on DATABASE_URL
    rows = backend.fetch_all("SELECT * FROM execution_results WHERE model_id = %s", ("my_model",))
"""

from mentat.db.backend import DatabaseBackend, Row
from mentat.db.config import DatabaseConfig, get_config
from mentat.db.factory import get_backend, close_backend, reset_backend

__all__ = [
    "DatabaseBackend",
    "DatabaseConfig",
    "Row",
    "get_backend",
    "get_config",
    "close_backend",
    "reset_backend",
]
