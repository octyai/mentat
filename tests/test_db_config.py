"""Tests for database configuration parsing (PG-only architecture)."""

from __future__ import annotations

import os
from unittest.mock import patch

import pytest

from mentat.db.config import DatabaseConfig, get_config, parse_database_url, reset_config


# ---------------------------------------------------------------------------
# parse_database_url — empty / invalid raises ValueError
# ---------------------------------------------------------------------------


class TestParseDatabaseUrlInvalid:
    def test_empty_url_raises(self):
        """Empty DATABASE_URL is no longer accepted — PG is required."""
        with pytest.raises(ValueError, match="DATABASE_URL is required"):
            parse_database_url("")

    def test_none_like_raises(self):
        with pytest.raises(ValueError, match="DATABASE_URL is required"):
            parse_database_url("   "[:0])  # empty string

    def test_invalid_scheme_raises(self):
        with pytest.raises(ValueError, match="Unsupported DATABASE_URL scheme"):
            parse_database_url("mysql://user:pass@host/db")

    def test_sqlite_scheme_raises(self):
        with pytest.raises(ValueError, match="Unsupported DATABASE_URL scheme"):
            parse_database_url("sqlite:///tmp/mentat")

    def test_bare_sqlite_raises(self):
        with pytest.raises(ValueError, match="Unsupported DATABASE_URL scheme"):
            parse_database_url("sqlite")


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

    def test_url_preserved(self):
        url = "postgres://u:p@h:1234/d"
        cfg = parse_database_url(url)
        assert cfg.url == url

    def test_backend_is_postgresql(self):
        cfg = parse_database_url("postgresql://u:p@h/d")
        assert cfg.backend == "postgresql"

    def test_no_sqlite_dir_field(self):
        """DatabaseConfig no longer has a sqlite_dir field."""
        cfg = parse_database_url("postgresql://u:p@h/d")
        assert not hasattr(cfg, "sqlite_dir")


# ---------------------------------------------------------------------------
# DatabaseConfig defaults
# ---------------------------------------------------------------------------


class TestDatabaseConfigDefaults:
    def test_default_backend_is_postgresql(self):
        cfg = DatabaseConfig()
        assert cfg.backend == "postgresql"

    def test_default_max_connections(self):
        cfg = DatabaseConfig()
        assert cfg.max_connections == 20

    def test_default_schemas(self):
        cfg = DatabaseConfig()
        assert cfg.schema_mentat == "mentat"
        assert cfg.schema_crank == "crank"
        assert cfg.schema_timeseries == "timeseries"


# ---------------------------------------------------------------------------
# get_config — singleton with env vars
# ---------------------------------------------------------------------------


class TestGetConfig:
    def setup_method(self):
        reset_config()

    def teardown_method(self):
        reset_config()

    def test_postgresql_from_env(self):
        env = {"DATABASE_URL": "postgresql://u:p@h:5432/d"}
        with patch.dict(os.environ, env, clear=False):
            cfg = get_config()
            assert cfg.backend == "postgresql"
            assert cfg.host == "h"

    def test_max_connections_override(self):
        env = {"DATABASE_URL": "postgresql://u:p@h/d", "DATABASE_MAX_CONNECTIONS": "50"}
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

    def test_no_database_url_raises(self):
        """get_config() raises ValueError when DATABASE_URL is absent."""
        env = dict(os.environ)
        env.pop("DATABASE_URL", None)
        env.pop("DATABASE_MAX_CONNECTIONS", None)
        env.pop("DATABASE_SCHEMA_MENTAT", None)
        env.pop("DATABASE_SCHEMA_CRANK", None)
        env.pop("DATABASE_SCHEMA_TIMESERIES", None)
        env.pop("DATABASE_SSL_MODE", None)
        with patch.dict(os.environ, env, clear=True):
            with pytest.raises(ValueError, match="DATABASE_URL is required"):
                get_config()

    def test_empty_database_url_raises(self):
        with patch.dict(os.environ, {"DATABASE_URL": ""}, clear=False):
            with pytest.raises(ValueError, match="DATABASE_URL is required"):
                get_config()

    def test_singleton_returns_same_instance(self):
        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://u:p@h/d"}, clear=False):
            c1 = get_config()
            c2 = get_config()
            assert c1 is c2

    def test_reset_clears_cache(self):
        with patch.dict(os.environ, {"DATABASE_URL": "postgresql://u:p@h/d"}, clear=False):
            c1 = get_config()
            reset_config()
            c2 = get_config()
            assert c1 is not c2
