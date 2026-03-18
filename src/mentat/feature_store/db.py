"""Feature store database — backed by DatabaseBackend abstraction."""

from __future__ import annotations

import logging
import os
from pathlib import Path
from typing import Any

from mentat.db.backend import DatabaseBackend
from mentat.db.schema import get_schema

logger = logging.getLogger(__name__)


# Keep the original DDL string as a reference constant.  Actual schema
# initialisation now delegates to get_schema() + backend.execute_script().
_SCHEMA = """\
CREATE TABLE IF NOT EXISTS feature_definitions (
    feature_id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    version INTEGER NOT NULL DEFAULT 1,
    description TEXT DEFAULT '',
    data_type TEXT NOT NULL DEFAULT 'float64',
    source TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'active',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    metadata_json TEXT DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS feature_values (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    feature_id TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    timestamp_ms INTEGER NOT NULL,
    value REAL NOT NULL,
    FOREIGN KEY (feature_id) REFERENCES feature_definitions(feature_id)
);

CREATE TABLE IF NOT EXISTS feature_sets (
    set_id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE,
    description TEXT DEFAULT '',
    feature_ids_json TEXT DEFAULT '[]',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS feature_lineage (
    lineage_id TEXT PRIMARY KEY,
    feature_id TEXT NOT NULL,
    source_type TEXT NOT NULL DEFAULT '',
    source_id TEXT DEFAULT '',
    transformation TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    FOREIGN KEY (feature_id) REFERENCES feature_definitions(feature_id)
);

CREATE INDEX IF NOT EXISTS idx_fv_feature_entity_ts ON feature_values(feature_id, entity_id, timestamp_ms);
CREATE INDEX IF NOT EXISTS idx_fv_entity_ts ON feature_values(entity_id, timestamp_ms);
CREATE INDEX IF NOT EXISTS idx_fd_name ON feature_definitions(name);
CREATE INDEX IF NOT EXISTS idx_fd_status ON feature_definitions(status);
CREATE INDEX IF NOT EXISTS idx_fl_feature ON feature_lineage(feature_id);
"""


class FeatureStoreDB:
    """Feature store database backed by a DatabaseBackend.

    Construction modes
    ------------------
    1.  ``FeatureStoreDB()`` — resolves ``db_path`` from the environment
        variable ``MENTAT_FEATURE_STORE_DB_PATH``, falling back to
        ``"feature_store.db"``, then creates a ``SqliteBackend`` internally.
    2.  ``FeatureStoreDB(db_path)`` — creates a ``SqliteBackend`` for the
        given path (pass ``":memory:"`` for tests).
    3.  ``FeatureStoreDB(backend=b)`` — uses the supplied backend directly;
        the backend lifecycle is the caller's responsibility (``close()`` is
        a no-op on ``FeatureStoreDB`` in this case).
    """

    def __init__(
        self,
        db_path: str | Path | None = None,
        *,
        backend: DatabaseBackend | None = None,
    ) -> None:
        self._owns_backend: bool

        if backend is not None:
            self._backend: DatabaseBackend = backend
            # Expose a consistent db_path attribute; backends that carry a
            # path attribute (SqliteBackend) expose it directly.
            self.db_path: str = getattr(backend, "db_path", "")
            self._owns_backend = False
        else:
            from mentat.db.sqlite_backend import SqliteBackend

            if db_path is None:
                db_path = os.environ.get(
                    "MENTAT_FEATURE_STORE_DB_PATH", "feature_store.db"
                )
            self.db_path = str(db_path)
            self._backend = SqliteBackend(db_path=self.db_path)
            self._owns_backend = True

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
        """Close the backend if it was created internally by this instance."""
        if self._owns_backend:
            self._backend.close()
