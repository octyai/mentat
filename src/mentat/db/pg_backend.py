"""PostgreSQL backend — psycopg3 with connection pooling.

Requires the `postgres` extra: uv sync --extra postgres
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)

Row = dict[str, Any]


class PgBackend:
    """PostgreSQL backend using psycopg3 connection pool.

    Thread-safe via psycopg_pool.ConnectionPool.
    """

    def __init__(
        self,
        conninfo: str,
        max_connections: int = 20,
        min_connections: int = 2,
    ) -> None:
        try:
            from psycopg_pool import ConnectionPool
            import psycopg
        except ImportError:
            raise ImportError(
                "PostgreSQL backend requires psycopg3. "
                "Install with: uv sync --extra postgres"
            )

        self._conninfo = conninfo
        self._closed = False
        self._pool = ConnectionPool(
            conninfo=conninfo,
            min_size=min_connections,
            max_size=max_connections,
            kwargs={"autocommit": False, "row_factory": psycopg.rows.dict_row},
        )
        logger.info(
            "pg backend initialized: pool_min=%d pool_max=%d",
            min_connections,
            max_connections,
        )

    def execute(self, sql: str, params: tuple = ()) -> int:
        """Execute a write statement. Returns rows affected."""
        with self._pool.connection() as conn:
            cursor = conn.execute(sql, params)
            conn.commit()
            return cursor.rowcount

    def executemany(self, sql: str, params_list: list[tuple]) -> int:
        """Execute a write statement with many parameter sets."""
        with self._pool.connection() as conn:
            cursor = conn.cursor()
            cursor.executemany(sql, params_list)
            conn.commit()
            return cursor.rowcount

    def fetch_one(self, sql: str, params: tuple = ()) -> Row | None:
        """Fetch a single row."""
        with self._pool.connection() as conn:
            row = conn.execute(sql, params).fetchone()
            return dict(row) if row else None

    def fetch_all(self, sql: str, params: tuple = ()) -> list[Row]:
        """Fetch all matching rows."""
        with self._pool.connection() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [dict(r) for r in rows]

    def execute_script(self, sql: str) -> None:
        """Execute a multi-statement SQL script."""
        with self._pool.connection() as conn:
            conn.execute(sql)
            conn.commit()

    def close(self) -> None:
        """Close the connection pool."""
        if not self._closed:
            self._pool.close()
            self._closed = True
            logger.info("pg backend closed")

    @property
    def dialect(self) -> str:
        return "postgresql"

    @property
    def is_closed(self) -> bool:
        return self._closed

    def ensure_schemas(self, schemas: list[str]) -> None:
        """Create schemas if they don't exist."""
        with self._pool.connection() as conn:
            for schema in schemas:
                conn.execute(
                    f"CREATE SCHEMA IF NOT EXISTS {schema}"
                )
            conn.commit()
