"""Feature store database — backed by DatabaseBackend abstraction."""

from __future__ import annotations

import logging
from typing import Any

from mentat.db.backend import DatabaseBackend
from mentat.db.schema import get_schema

logger = logging.getLogger(__name__)


class FeatureStoreDB:
    """Feature store database backed by PostgreSQL.

    Requires a ``DatabaseBackend`` instance.
    """

    def __init__(self, backend: DatabaseBackend) -> None:
        self._backend: DatabaseBackend = backend
        self._ensure_tables()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _ensure_tables(self) -> None:
        """Initialise schema using the canonical DDL from get_schema()."""
        ddl = get_schema("feature_store", self._backend.dialect)
        self._backend.execute_script(ddl)

    # ------------------------------------------------------------------
    # Public query API
    # ------------------------------------------------------------------

    def execute(self, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
        """Run a SELECT and return all rows as a list of dicts."""
        return self._backend.fetch_all(sql, params)

    def execute_write(self, sql: str, params: tuple = ()) -> int:
        """Run a write statement (INSERT / UPDATE / DELETE). Returns rows affected."""
        return self._backend.execute(sql, params)

    def executemany(self, sql: str, params_list: list[tuple]) -> int:
        """Run a write statement for each parameter set. Returns total rows affected."""
        return self._backend.executemany(sql, params_list)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def close(self) -> None:
        pass  # Backend lifecycle is managed by the caller
