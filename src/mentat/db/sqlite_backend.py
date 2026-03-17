"""SQLite backend — wraps existing connection pool logic."""

from __future__ import annotations

import logging
import queue
import re
import sqlite3
import threading
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# Row type alias
Row = dict[str, Any]

# Regex to translate %s placeholders to ? for sqlite3
_PG_PLACEHOLDER = re.compile(r"%s")


def _pg_to_sqlite(sql: str) -> str:
    """Convert %s placeholders to ? for sqlite3."""
    return _PG_PLACEHOLDER.sub("?", sql)


class SqliteBackend:
    """Thread-safe SQLite backend with connection pooling.

    All connections use WAL mode and busy_timeout for concurrent access.
    """

    def __init__(
        self,
        db_path: str | Path = ":memory:",
        max_connections: int = 5,
        busy_timeout_ms: int = 5000,
    ) -> None:
        self._db_path = str(db_path)
        # :memory: databases are connection-scoped; pooling multiple connections
        # would create independent databases. Cap at 1 for correctness.
        if self._db_path == ":memory:":
            max_connections = 1
        self._max_connections = max_connections
        self._busy_timeout_ms = busy_timeout_ms
        self._pool: queue.Queue[sqlite3.Connection] = queue.Queue(maxsize=max_connections)
        self._all_connections: list[sqlite3.Connection] = []
        self._lock = threading.Lock()
        self._closed = False

    def _create_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(
            self._db_path,
            check_same_thread=False,
            timeout=self._busy_timeout_ms / 1000.0,
        )
        conn.row_factory = sqlite3.Row
        if self._db_path != ":memory:":
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute(f"PRAGMA busy_timeout={self._busy_timeout_ms}")
            conn.execute("PRAGMA synchronous=NORMAL")
        return conn

    def _get_conn(self) -> sqlite3.Connection:
        if self._closed:
            raise RuntimeError("Backend is closed")
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            with self._lock:
                if len(self._all_connections) < self._max_connections:
                    conn = self._create_connection()
                    self._all_connections.append(conn)
                    return conn
            return self._pool.get(timeout=self._busy_timeout_ms / 1000.0)

    def _return_conn(self, conn: sqlite3.Connection) -> None:
        if self._closed:
            try:
                conn.close()
            except Exception:
                pass
            return
        try:
            self._pool.put_nowait(conn)
        except queue.Full:
            try:
                conn.close()
            except Exception:
                pass

    def execute(self, sql: str, params: tuple = ()) -> int:
        """Execute a write statement. Returns rows affected."""
        conn = self._get_conn()
        try:
            cursor = conn.execute(_pg_to_sqlite(sql), params)
            conn.commit()
            return cursor.rowcount
        finally:
            self._return_conn(conn)

    def executemany(self, sql: str, params_list: list[tuple]) -> int:
        """Execute a write statement with many parameter sets."""
        conn = self._get_conn()
        try:
            cursor = conn.executemany(_pg_to_sqlite(sql), params_list)
            conn.commit()
            return cursor.rowcount
        finally:
            self._return_conn(conn)

    def fetch_one(self, sql: str, params: tuple = ()) -> Row | None:
        """Fetch a single row."""
        conn = self._get_conn()
        try:
            row = conn.execute(_pg_to_sqlite(sql), params).fetchone()
            return dict(row) if row else None
        finally:
            self._return_conn(conn)

    def fetch_all(self, sql: str, params: tuple = ()) -> list[Row]:
        """Fetch all matching rows."""
        conn = self._get_conn()
        try:
            rows = conn.execute(_pg_to_sqlite(sql), params).fetchall()
            return [dict(r) for r in rows]
        finally:
            self._return_conn(conn)

    def execute_script(self, sql: str) -> None:
        """Execute a multi-statement SQL script."""
        conn = self._get_conn()
        try:
            conn.executescript(sql)
            conn.commit()
        finally:
            self._return_conn(conn)

    def close(self) -> None:
        """Close all connections."""
        self._closed = True
        while True:
            try:
                conn = self._pool.get_nowait()
                try:
                    conn.close()
                except Exception:
                    pass
            except queue.Empty:
                break
        with self._lock:
            for conn in self._all_connections:
                try:
                    conn.close()
                except Exception:
                    pass
            self._all_connections.clear()
        logger.info("sqlite backend closed: %s", self._db_path)

    @property
    def dialect(self) -> str:
        return "sqlite"

    @property
    def is_closed(self) -> bool:
        return self._closed

    @property
    def db_path(self) -> str:
        return self._db_path

    @property
    def pool_size(self) -> int:
        with self._lock:
            return len(self._all_connections)

    @property
    def pool_available(self) -> int:
        return self._pool.qsize()
