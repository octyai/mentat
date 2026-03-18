"""Tests for database configuration parsing (Phase E hardening)."""

from __future__ import annotations

import os
from unittest.mock import patch

import pytest

from mentat.db.config import DatabaseConfig, get_config, parse_database_url, reset_config


# ---------------------------------------------------------------------------
# parse_database_url — SQLite variants
# ---------------------------------------------------------------------------


class TestParseSqlite:
    def test_empty_url(self):
        cfg = parse_database_url("")
        assert cfg.backend == "sqlite"
        assert cfg.sqlite_dir == ""
        assert cfg.url == ""

    def test_sqlite_scheme(self):
        cfg = parse_database_url("sqlite:///tmp/mentat")
        assert cfg.backend == "sqlite"
        assert cfg.sqlite_dir == "tmp/mentat"

    def test_sqlite_bare_prefix(self):
        cfg = parse_database_url("sqlite")
        assert cfg.backend == "sqlite"

    def test_sqlite_defaults(self):
        cfg = parse_database_url("")
        assert cfg.host == "localhost"
        assert cfg.port == 5432
        assert cfg.max_connections == 20


# ---------------------------------------------------------------------------
# parse_database_url — PostgreSQL variants
# ---------------------------------------------------------------------------


class TestParsePostgresql:
    def test_full_url(self):
        cfg = parse_database_url("postgresql://user:pass@db.host:5433/mydb?sslmode=require")
        assert cfg.backend == "postgresql"
        assert cfg.username == "user"
        assert cfg.password == "pass"
        assert cfg.host == "db.host"
        assert cfg.port == 5433
        assert cfg.database == "mydb"
        assert cfg.ssl_mode == "require"

    def test_postgres_scheme(self):
        """postgres:// (no 'ql') is commonly used by Heroku, etc."""
        cfg = parse_database_url("postgres://u:p@host:5432/db")
        assert cfg.backend == "postgresql"
        assert cfg.username == "u"
        assert cfg.password == "p"
        assert cfg.host == "host"
        assert cfg.database == "db"

    def test_default_port(self):
        cfg = parse_database_url("postgresql://user:pass@host/db")
        assert cfg.port == 5432

    def test_no_password(self):
        cfg = parse_database_url("postgresql://user@host/db")
        assert cfg.username == "user"
        assert cfg.password == ""

    def test_no_auth(self):
        cfg = parse_database_url("postgresql://host:5432/db")
        assert cfg.host == "host"
        assert cfg.port == 5432
        assert cfg.database == "db"

    def test_special_chars_in_password(self):
        cfg = parse_database_url("postgresql://user:p%40ss@host/db")
        assert cfg.password == "p%40ss"

    def test_no_query_params(self):
        cfg = parse_database_url("postgresql://user:pass@host/db")
        assert cfg.ssl_mode == "prefer"

    def test_multiple_query_params(self):
        cfg = parse_database_url("postgresql://user:pass@host/db?sslmode=disable&other=val")
        assert cfg.ssl_mode == "disable"

    def test_invalid_scheme(self):
        with pytest.raises(ValueError, match="Unsupported DATABASE_URL scheme"):
            parse_database_url("mysql://user:pass@host/db")

    def test_url_preserved(self):
        url = "postgres://u:p@h:1234/d"
        cfg = parse_database_url(url)
        assert cfg.url == url


# ---------------------------------------------------------------------------
# get_config — singleton with env vars
# ---------------------------------------------------------------------------


class TestGetConfig:
    def setup_method(self):
        reset_config()

    def teardown_method(self):
        reset_config()

    def test_defaults_no_env(self):
        with patch.dict(os.environ, {}, clear=True):
            # Remove DATABASE_URL if set
            os.environ.pop("DATABASE_URL", None)
            os.environ.pop("DATABASE_MAX_CONNECTIONS", None)
            os.environ.pop("DATABASE_SCHEMA_MENTAT", None)
            os.environ.pop("DATABASE_SCHEMA_CRANK", None)
            os.environ.pop("DATABASE_SCHEMA_TIMESERIES", None)
            os.environ.pop("DATABASE_SSL_MODE", None)
            cfg = get_config()
            assert cfg.backend == "sqlite"
            assert cfg.max_connections == 20
            assert cfg.schema_mentat == "mentat"

    def test_postgresql_from_env(self):
        env = {"DATABASE_URL": "postgresql://u:p@h:5432/d"}
        with patch.dict(os.environ, env, clear=False):
            cfg = get_config()
            assert cfg.backend == "postgresql"
            assert cfg.host == "h"

    def test_max_connections_override(self):
        env = {"DATABASE_URL": "", "DATABASE_MAX_CONNECTIONS": "50"}
        with patch.dict(os.environ, env, clear=False):
            cfg = get_config()
            assert cfg.max_connections == 50

    def test_schema_overrides(self):
        env = {
            "DATABASE_URL": "postgresql://u:p@h/d",
            "DATABASE_SCHEMA_MENTAT": "custom_m",
            "DATABASE_SCHEMA_CRANK": "custom_c",
            "DATABASE_SCHEMA_TIMESERIES": "custom_ts",
        }
        with patch.dict(os.environ, env, clear=False):
            cfg = get_config()
            assert cfg.schema_mentat == "custom_m"
            assert cfg.schema_crank == "custom_c"
            assert cfg.schema_timeseries == "custom_ts"

    def test_ssl_mode_override(self):
        env = {"DATABASE_URL": "postgresql://u:p@h/d", "DATABASE_SSL_MODE": "verify-full"}
        with patch.dict(os.environ, env, clear=False):
            cfg = get_config()
            assert cfg.ssl_mode == "verify-full"

    def test_singleton_returns_same_instance(self):
        with patch.dict(os.environ, {"DATABASE_URL": ""}, clear=False):
            c1 = get_config()
            c2 = get_config()
            assert c1 is c2

    def test_reset_clears_cache(self):
        with patch.dict(os.environ, {"DATABASE_URL": ""}, clear=False):
            c1 = get_config()
            reset_config()
            c2 = get_config()
            assert c1 is not c2
