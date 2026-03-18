"""SQLite connection pool with WAL mode and busy timeout.

.. deprecated::
    Use ``mentat.db.sqlite_backend.SqliteBackend`` instead.
    This module is retained for backward compatibility and will be
    removed in a future release.
"""

from __future__ import annotations

import logging
import queue
import sqlite3
import threading
import warnings
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class ConnectionPool:
    """Thread-safe SQLite connection pool.

    All connections use WAL mode, check_same_thread=False, and busy_timeout.
    Connections are reused from a bounded pool.
    """

    def __init__(
        self,
        db_path: str | Path,
        max_connections: int = 5,
        busy_timeout_ms: int = 5000,
    ) -> None:
        warnings.warn(
            "ConnectionPool is deprecated. "
            "Use mentat.db.sqlite_backend.SqliteBackend instead.",
            DeprecationWarning,
            stacklevel=2,
        )
        self._db_path = str(db_path)
        self._max_connections = max_connections
        self._busy_timeout_ms = busy_timeout_ms
        self._pool: queue.Queue[sqlite3.Connection] = queue.Queue(maxsize=max_connections)
        self._all_connections: list[sqlite3.Connection] = []
        self._lock = threading.Lock()
        self._closed = False

    def _create_connection(self) -> sqlite3.Connection:
        """Create a new connection with WAL mode and busy timeout."""
        conn = sqlite3.connect(
            self._db_path,
            check_same_thread=False,
            timeout=self._busy_timeout_ms / 1000.0,
        )
        conn.row_factory = sqlite3.Row
        if self._db_path != ":memory:":
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute(f"PRAGMA busy_timeout={self._busy_timeout_ms}")
        return conn

    def get_connection(self) -> sqlite3.Connection:
        """Get a connection from the pool, creating one if needed."""
        if self._closed:
            raise RuntimeError("Pool is closed")
        try:
            return self._pool.get_nowait()
        except queue.Empty:
            with self._lock:
                if len(self._all_connections) < self._max_connections:
                    conn = self._create_connection()
                    self._all_connections.append(conn)
                    return conn
            # Pool is at capacity; wait for one to be returned
            return self._pool.get(timeout=self._busy_timeout_ms / 1000.0)

    def return_connection(self, conn: sqlite3.Connection) -> None:
        """Return a connection to the pool."""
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

    def close(self) -> None:
        """Close all connections in the pool."""
        self._closed = True
        # Drain the queue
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
        logger.info("connection pool closed: %s", self._db_path)

    @property
    def size(self) -> int:
        """Number of connections created."""
        with self._lock:
            return len(self._all_connections)

    @property
    def available(self) -> int:
        """Number of connections available in pool."""
        return self._pool.qsize()

    @property
    def is_closed(self) -> bool:
        return self._closed
