# Tests for leader discovery pipeline, DiscoveryDB, and related metrics.

from __future__ import annotations

import json
import threading
from typing import Any

import pytest


# ---------------------------------------------------------------------------
# In-memory mock DatabaseBackend for DiscoveryDB tests
# ---------------------------------------------------------------------------


class _DiscMockBackend:
    """In-memory mock DatabaseBackend that simulates the DiscoveryDB SQL operations."""

    def __init__(self) -> None:
        self._closed = False
        self._lock = threading.Lock()
        # mentat.discovered_leaders keyed by (leader_address, venue)
        self._leaders: dict[tuple[str, str], dict[str, Any]] = {}
        # timeseries.discovery_run_log list
        self._runs: list[dict[str, Any]] = []

    @property
    def dialect(self) -> str:
        return "postgresql"

    def execute_script(self, sql: str) -> None:
        pass  # DDL is a no-op in the mock

    def execute(self, sql: str, params: tuple = ()) -> int:
        if self._closed:
            raise RuntimeError("closed")
        s = sql.strip().lower()
        with self._lock:
            # discovered_leaders upsert
            if "discovered_leaders" in s and s.startswith("insert"):
                (discovery_id, leader_address, venue, quality_score, win_rate,
                 n_trades, total_pnl, avg_trade_size, crawler_source,
                 discovered_at_ms, discovery_confidence,
                 reputation_initialized) = params
                key = (leader_address, venue)
                if key in self._leaders:
                    # ON CONFLICT DO UPDATE — refresh mutable fields
                    existing = self._leaders[key]
                    existing["quality_score"] = quality_score
                    existing["win_rate"] = win_rate
                    existing["n_trades"] = n_trades
                    existing["total_pnl"] = total_pnl
                    existing["avg_trade_size"] = avg_trade_size
                    existing["discovered_at_ms"] = discovered_at_ms
                    existing["discovery_confidence"] = discovery_confidence
                    existing["reputation_initialized"] = reputation_initialized
                else:
                    self._leaders[key] = {
                        "discovery_id": discovery_id,
                        "leader_address": leader_address,
                        "venue": venue,
                        "quality_score": quality_score,
                        "win_rate": win_rate,
                        "n_trades": n_trades,
                        "total_pnl": total_pnl,
                        "avg_trade_size": avg_trade_size,
                        "crawler_source": crawler_source,
                        "discovered_at_ms": discovered_at_ms,
                        "discovery_confidence": discovery_confidence,
                        "reputation_initialized": reputation_initialized,
                    }
                return 1

            # discovery_run_log insert
            if "discovery_run_log" in s and s.startswith("insert"):
                (run_id, run_at, duration_ms, venues_scanned,
                 candidates_found, new_leaders_count, errors_json) = params
                self._runs.append({
                    "run_id": run_id,
                    "run_at": run_at,
                    "duration_ms": duration_ms,
                    "venues_scanned": venues_scanned,
                    "candidates_found": candidates_found,
                    "new_leaders_count": new_leaders_count,
                    "errors_json": errors_json,
                })
                return 1

        return 0

    def fetch_one(self, sql: str, params: tuple = ()) -> dict[str, Any] | None:
        if self._closed:
            raise RuntimeError("closed")
        s = sql.strip().lower()
        with self._lock:
            if "discovered_leaders" in s and "where leader_address" in s and "venue" in s:
                leader_address, venue = params[0], params[1]
                return self._leaders.get((leader_address, venue))
        return None

    def fetch_all(self, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
        if self._closed:
            raise RuntimeError("closed")
        s = sql.strip().lower()
        with self._lock:
            # list all leaders (no WHERE venue filter)
            if "discovered_leaders" in s and "where venue" not in s and "where leader_address" not in s:
                limit = params[0] if params else 100
                rows = sorted(
                    self._leaders.values(),
                    key=lambda r: r["discovered_at_ms"],
                    reverse=True,
                )
                return list(rows)[:limit]

            # list leaders filtered by venue
            if "discovered_leaders" in s and "where venue" in s:
                venue, limit = params[0], params[1]
                rows = [r for r in self._leaders.values() if r["venue"] == venue]
                rows.sort(key=lambda r: r["discovered_at_ms"], reverse=True)
                return rows[:limit]

            # list run log
            if "discovery_run_log" in s:
                limit = params[0] if params else 20
                rows = sorted(self._runs, key=lambda r: r["run_at"], reverse=True)
                return rows[:limit]

        return []

    def executemany(self, sql: str, params_list: list) -> int:
        return sum(self.execute(sql, p) for p in params_list)

    def close(self) -> None:
        self._closed = True


def _make_disc_db():
    from mentat.polymarket.discovery_db import DiscoveryDB
    return DiscoveryDB(_DiscMockBackend())


# ---------------------------------------------------------------------------
# DiscoveryStatus dataclass
# ---------------------------------------------------------------------------


class TestDiscoveryStatus:
    def test_default_status(self):
        from mentat.polymarket.discovery import DiscoveryStatus
        status = DiscoveryStatus()
        assert status.running is False
        assert status.last_scan_at is None
        assert status.candidates_found == 0

    def test_to_dict(self):
        from mentat.polymarket.discovery import DiscoveryStatus
        status = DiscoveryStatus(
            running=True, last_scan_at="2026-03-15T00:00:00Z",
            candidates_found=10, candidates_passing=5,
        )
        d = status.to_dict()
        assert d["running"] is True
        assert d["candidates_found"] == 10
        assert d["candidates_passing"] == 5


# ---------------------------------------------------------------------------
# DiscoveryCandidate dataclass
# ---------------------------------------------------------------------------


class TestDiscoveryCandidate:
    def test_to_dict(self):
        from mentat.polymarket.discovery import DiscoveryCandidate
        c = DiscoveryCandidate(
            address="0x1", handle="leader1", venue="polymarket",
            quality_score=75.0, quality_grade="B",
            recommendation="copy", pnl_usd=10000.0,
            win_rate=0.65, n_trades=100,
            discovered_at="2026-03-15T00:00:00Z",
            strategy_family="directional",
        )
        d = c.to_dict()
        assert d["address"] == "0x1"
        assert d["quality_grade"] == "B"
        assert d["pnl_usd"] == 10000.0

    def test_pnl_rounded(self):
        from mentat.polymarket.discovery import DiscoveryCandidate
        c = DiscoveryCandidate(
            address="0x1", handle="h", venue="p",
            quality_score=50.0, quality_grade="C",
            recommendation="monitor", pnl_usd=1234.567,
            win_rate=0.55556, n_trades=10,
            discovered_at="2026-03-15T00:00:00Z",
        )
        d = c.to_dict()
        assert d["pnl_usd"] == 1234.57
        assert d["win_rate"] == 0.5556


# ---------------------------------------------------------------------------
# DiscoveryPipeline (in-memory, db=None)
# ---------------------------------------------------------------------------


class TestDiscoveryPipeline:
    def test_pipeline_init(self):
        from mentat.polymarket.discovery import DiscoveryPipeline
        pipeline = DiscoveryPipeline()
        status = pipeline.status
        assert status.running is False
        assert status.candidates_found == 0

    def test_candidates_empty_initially(self):
        from mentat.polymarket.discovery import DiscoveryPipeline
        pipeline = DiscoveryPipeline()
        assert pipeline.candidates == []

    def test_status_is_copy(self):
        """Status returns a copy, not a reference."""
        from mentat.polymarket.discovery import DiscoveryPipeline
        pipeline = DiscoveryPipeline()
        s1 = pipeline.status
        s2 = pipeline.status
        assert s1 is not s2

    def test_known_addresses_tracking(self):
        """Pipeline tracks known addresses to identify new candidates."""
        from mentat.polymarket.discovery import DiscoveryPipeline
        pipeline = DiscoveryPipeline()
        assert len(pipeline._known_addresses) == 0

    def test_min_quality_filter(self):
        from mentat.polymarket.discovery import DiscoveryPipeline
        pipeline = DiscoveryPipeline(min_quality=60.0)
        assert pipeline.min_quality == 60.0

    def test_pipeline_no_db_still_works(self):
        """Pipeline with db=None operates entirely in-memory without errors."""
        from mentat.polymarket.discovery import DiscoveryPipeline
        pipeline = DiscoveryPipeline(db=None)
        assert pipeline._db is None
        assert pipeline.candidates == []
        assert pipeline.status.running is False


# ---------------------------------------------------------------------------
# DiscoveryPipeline with DB bootstrapping
# ---------------------------------------------------------------------------


class TestDiscoveryPipelineWithDB:
    def test_pipeline_with_db_loads_known_addresses(self):
        """Pipeline bootstraps known addresses from DB on init."""
        db = _make_disc_db()
        db.upsert_candidate(
            leader_address="0xAAA",
            venue="polymarket",
            quality_score=75.0,
            discovered_at_ms=1_000_000,
        )
        db.upsert_candidate(
            leader_address="0xBBB",
            venue="polymarket",
            quality_score=60.0,
            discovered_at_ms=1_000_001,
        )

        from mentat.polymarket.discovery import DiscoveryPipeline
        pipeline = DiscoveryPipeline(db=db)
        assert "0xAAA" in pipeline._known_addresses
        assert "0xBBB" in pipeline._known_addresses
        assert len(pipeline._known_addresses) == 2

    def test_pipeline_with_db_stored(self):
        """Pipeline stores the db reference."""
        db = _make_disc_db()
        from mentat.polymarket.discovery import DiscoveryPipeline
        pipeline = DiscoveryPipeline(db=db)
        assert pipeline._db is db

    def test_pipeline_empty_db_no_addresses(self):
        """Pipeline with empty DB starts with zero known addresses."""
        db = _make_disc_db()
        from mentat.polymarket.discovery import DiscoveryPipeline
        pipeline = DiscoveryPipeline(db=db)
        assert len(pipeline._known_addresses) == 0


# ---------------------------------------------------------------------------
# DiscoveryDB CRUD
# ---------------------------------------------------------------------------


class TestDiscoveryDB:
    def test_init(self):
        db = _make_disc_db()
        assert db.list_candidates() == []
        db.close()

    def test_upsert_and_get_candidate(self):
        db = _make_disc_db()
        db.upsert_candidate(
            leader_address="0x1",
            venue="polymarket",
            quality_score=80.0,
            win_rate=0.65,
            n_trades=200,
            total_pnl=5000.0,
            avg_trade_size=25.0,
            discovered_at_ms=1_000_000,
            reputation_initialized=True,
        )
        row = db.get_candidate("0x1", "polymarket")
        assert row is not None
        assert row["leader_address"] == "0x1"
        assert row["quality_score"] == 80.0
        assert row["win_rate"] == 0.65
        assert row["n_trades"] == 200
        assert row["reputation_initialized"] is True
        db.close()

    def test_get_candidate_nonexistent(self):
        db = _make_disc_db()
        assert db.get_candidate("0xNONE", "polymarket") is None
        db.close()

    def test_upsert_updates_existing(self):
        """ON CONFLICT behaviour: second upsert updates mutable fields."""
        db = _make_disc_db()
        db.upsert_candidate(
            leader_address="0x1",
            venue="polymarket",
            quality_score=60.0,
            discovered_at_ms=1_000_000,
        )
        db.upsert_candidate(
            leader_address="0x1",
            venue="polymarket",
            quality_score=85.0,
            win_rate=0.70,
            discovered_at_ms=2_000_000,
        )
        row = db.get_candidate("0x1", "polymarket")
        assert row is not None
        assert row["quality_score"] == 85.0
        assert row["win_rate"] == 0.70
        assert row["discovered_at_ms"] == 2_000_000
        db.close()

    def test_list_candidates_no_filter(self):
        db = _make_disc_db()
        db.upsert_candidate("0x1", "polymarket", 80.0, discovered_at_ms=1_000)
        db.upsert_candidate("0x2", "polymarket", 70.0, discovered_at_ms=2_000)
        db.upsert_candidate("0x3", "kalshi", 65.0, discovered_at_ms=3_000)
        rows = db.list_candidates()
        assert len(rows) == 3
        # Most recent first
        assert rows[0]["discovered_at_ms"] >= rows[1]["discovered_at_ms"]
        db.close()

    def test_list_candidates_with_venue_filter(self):
        db = _make_disc_db()
        db.upsert_candidate("0x1", "polymarket", 80.0, discovered_at_ms=1_000)
        db.upsert_candidate("0x2", "polymarket", 70.0, discovered_at_ms=2_000)
        db.upsert_candidate("0x3", "kalshi", 65.0, discovered_at_ms=3_000)

        poly_rows = db.list_candidates(venue="polymarket")
        assert len(poly_rows) == 2
        assert all(r["venue"] == "polymarket" for r in poly_rows)

        kalshi_rows = db.list_candidates(venue="kalshi")
        assert len(kalshi_rows) == 1
        assert kalshi_rows[0]["leader_address"] == "0x3"
        db.close()

    def test_list_candidates_limit(self):
        db = _make_disc_db()
        for i in range(5):
            db.upsert_candidate(f"0x{i}", "polymarket", 50.0 + i, discovered_at_ms=i)
        rows = db.list_candidates(limit=3)
        assert len(rows) == 3
        db.close()

    def test_is_known_true(self):
        db = _make_disc_db()
        db.upsert_candidate("0xABC", "polymarket", 75.0, discovered_at_ms=1_000)
        assert db.is_known("0xABC", "polymarket") is True
        db.close()

    def test_is_known_false(self):
        db = _make_disc_db()
        assert db.is_known("0xNONE", "polymarket") is False
        db.close()

    def test_is_known_venue_scoped(self):
        """is_known is scoped to (address, venue) pair."""
        db = _make_disc_db()
        db.upsert_candidate("0xABC", "polymarket", 75.0, discovered_at_ms=1_000)
        assert db.is_known("0xABC", "polymarket") is True
        assert db.is_known("0xABC", "kalshi") is False
        db.close()

    def test_record_run_and_list_runs(self):
        db = _make_disc_db()
        db.record_run(
            run_id="run-abc",
            duration_ms=1234.5,
            venues_scanned=["polymarket"],
            candidates_found=50,
            new_leaders_count=3,
        )
        runs = db.list_runs()
        assert len(runs) == 1
        run = runs[0]
        assert run["run_id"] == "run-abc"
        assert run["duration_ms"] == 1234.5
        assert run["candidates_found"] == 50
        assert run["new_leaders_count"] == 3
        db.close()

    def test_record_run_with_errors(self):
        db = _make_disc_db()
        db.record_run(
            run_id="run-err",
            duration_ms=500.0,
            venues_scanned=["polymarket"],
            candidates_found=0,
            new_leaders_count=0,
            errors={"polymarket": "timeout"},
        )
        runs = db.list_runs()
        assert len(runs) == 1
        # errors_json stored as JSON string in the mock
        assert runs[0]["errors_json"] == json.dumps({"polymarket": "timeout"})
        db.close()

    def test_list_runs_limit(self):
        db = _make_disc_db()
        for i in range(5):
            db.record_run(
                run_id=f"run-{i}",
                duration_ms=float(i * 100),
                venues_scanned=["polymarket"],
                candidates_found=i,
                new_leaders_count=0,
            )
        runs = db.list_runs(limit=3)
        assert len(runs) == 3
        db.close()

    def test_upsert_returns_discovery_id(self):
        db = _make_disc_db()
        disc_id = db.upsert_candidate("0x1", "polymarket", 70.0, discovered_at_ms=1_000)
        assert disc_id.startswith("disc-")
        assert len(disc_id) == len("disc-") + 12
        db.close()

    def test_close_idempotent(self):
        db = _make_disc_db()
        db.close()
        db.close()  # Must not raise


# ---------------------------------------------------------------------------
# Prometheus counter
# ---------------------------------------------------------------------------


class TestPrometheusDiscoveryCounter:
    def test_discovery_candidates_counter_exists(self):
        from mentat.api.prometheus import DISCOVERY_CANDIDATES
        assert DISCOVERY_CANDIDATES is not None

    def test_discovery_new_leaders_counter_exists(self):
        from mentat.api.prometheus import DISCOVERY_NEW_LEADERS
        assert DISCOVERY_NEW_LEADERS is not None

    def test_discovery_new_leaders_in_all(self):
        import mentat.api.prometheus as prom
        assert "DISCOVERY_NEW_LEADERS" in prom.__all__

    def test_discovery_new_leaders_is_counter(self):
        from prometheus_client import Counter
        from mentat.api.prometheus import DISCOVERY_NEW_LEADERS
        assert isinstance(DISCOVERY_NEW_LEADERS, Counter)


# ---------------------------------------------------------------------------
# API endpoints (smoke tests)
# ---------------------------------------------------------------------------


class TestDiscoveryAPI:
    @pytest.fixture
    def client(self):
        import os
        import sys
        os.environ.setdefault("MENTAT_REPUTATION_DB", ":memory:")
        import mentat.api.app  # noqa: F401
        mod = sys.modules["mentat.api.app"]
        from starlette.testclient import TestClient
        return TestClient(mod.app)

    def test_status_endpoint(self, client):
        resp = client.get("/api/discovery/status")
        assert resp.status_code == 200
        data = resp.json()
        assert "running" in data
        assert "candidates_found" in data

    def test_candidates_empty(self, client):
        resp = client.get("/api/discovery/candidates")
        assert resp.status_code == 200
        assert resp.json() == []

    def test_candidates_with_quality_filter(self, client):
        resp = client.get("/api/discovery/candidates?min_quality=90")
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)
