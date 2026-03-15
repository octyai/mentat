"""Feature store SQLite schema and connection management."""

from __future__ import annotations

import json
import logging
import sqlite3
import threading
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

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
    """SQLite database for the feature store."""

    def __init__(self, db_path: str | Path | None = None) -> None:
        import os
        if db_path is None:
            db_path = os.environ.get("MENTAT_FEATURE_STORE_DB_PATH", "feature_store.db")
        self.db_path = str(db_path)
        self._conn: sqlite3.Connection | None = None
        self._lock = threading.Lock()
        self._ensure_tables()

    def _get_conn(self) -> sqlite3.Connection:
        self._lock.acquire()
        try:
            if self._conn is None:
                self._conn = sqlite3.connect(
                    self.db_path, check_same_thread=False, timeout=5.0
                )
                self._conn.row_factory = sqlite3.Row
                if self.db_path != ":memory:":
                    self._conn.execute("PRAGMA journal_mode=WAL")
                    self._conn.execute("PRAGMA busy_timeout=5000")
            return self._conn
        except Exception:
            self._lock.release()
            raise

    def _return_conn(self, conn: sqlite3.Connection) -> None:
        self._lock.release()

    def _ensure_tables(self) -> None:
        conn = self._get_conn()
        try:
            conn.executescript(_SCHEMA)
            conn.commit()
        finally:
            self._return_conn(conn)

    def execute(self, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
        conn = self._get_conn()
        try:
            rows = conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]
        finally:
            self._return_conn(conn)

    def execute_write(self, sql: str, params: tuple = ()) -> int:
        conn = self._get_conn()
        try:
            cursor = conn.execute(sql, params)
            conn.commit()
            return cursor.rowcount
        finally:
            self._return_conn(conn)

    def executemany(self, sql: str, params_list: list[tuple]) -> int:
        conn = self._get_conn()
        try:
            cursor = conn.executemany(sql, params_list)
            conn.commit()
            return cursor.rowcount
        finally:
            self._return_conn(conn)

    def close(self) -> None:
        if self._conn:
            self._conn.close()
            self._conn = None
