"""Database backend protocol — the interface all backends implement."""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

# Row is a dict mapping column names to values.
Row = dict[str, Any]


@runtime_checkable
class DatabaseBackend(Protocol):
    """Protocol for database backends (SQLite, PostgreSQL).

    All methods use parameterized queries with %s placeholders.
    SQLite backends translate %s to ? internally.
    """

    def execute(self, sql: str, params: tuple = ()) -> int:
        """Execute a write statement. Returns rows affected."""
        ...

    def executemany(self, sql: str, params_list: list[tuple]) -> int:
        """Execute a write statement with many parameter sets. Returns rows affected."""
        ...

    def fetch_one(self, sql: str, params: tuple = ()) -> Row | None:
        """Fetch a single row. Returns None if not found."""
        ...

    def fetch_all(self, sql: str, params: tuple = ()) -> list[Row]:
        """Fetch all matching rows."""
        ...

    def execute_script(self, sql: str) -> None:
        """Execute a multi-statement SQL script (DDL, migrations)."""
        ...

    def close(self) -> None:
        """Release all connections."""
        ...

    @property
    def dialect(self) -> str:
        """Return 'sqlite' or 'postgresql'."""
        ...

    @property
    def is_closed(self) -> bool:
        ...
