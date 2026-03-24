# Tests for Polymarket analysis API endpoints.

import importlib
import json

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from mentat.api import app

api_app_module = importlib.import_module("mentat.api.app")
import mentat.api.singletons as _singletons


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture(autouse=True)
def _reset_cache() -> None:
    """Clear polymarket cache between tests."""
    _singletons._POLYMARKET_CACHE.clear()


def _write_trade_csv(path, n: int = 200, seed: int = 42) -> None:
    """Write a synthetic leader trades CSV."""
    rng = np.random.RandomState(seed)
    base_ts = 1709000000000
    deltas = rng.exponential(scale=60_000, size=n).astype(np.int64)
    timestamps = base_ts + np.cumsum(deltas)
    slugs = rng.choice(["btc-up-15m", "btc-down-15m"], size=n, p=[0.6, 0.4])
    prices = rng.uniform(0.1, 0.9, size=n).round(3)
    sizes = rng.uniform(10, 500, size=n).round(2)
    win_prob = 0.3 + 0.4 * prices
    wins = rng.random(n) < win_prob
    pnls = np.where(wins, rng.uniform(10, 100, n), rng.uniform(-100, -10, n)).round(4)
    sides = rng.choice(["buy", "sell"], size=n, p=[0.6, 0.4])
    df = pd.DataFrame({
        "timestamp": timestamps, "slug": slugs, "avg_price": prices,
        "total_bought": sizes, "realized_pnl": pnls, "side": sides,
    })
    df.to_csv(path, index=False)


# ──── POST /api/polymarket/analyze ────


def test_analyze_returns_all_sections(client: TestClient, tmp_path) -> None:
    """POST /api/polymarket/analyze returns edge_summary, leader_classification, etc."""
    csv_path = tmp_path / "trades.csv"
    _write_trade_csv(csv_path)

    r = client.post("/api/polymarket/analyze", json={
        "trade_data_path": str(csv_path),
        "strike": 50_000,
        "expiry_ts_ms": 1709100000000,
    })
    assert r.status_code == 200
    data = r.json()
    assert "edge_summary" in data
    assert "fair_prob_stats" in data
    assert "leader_classification" in data
    assert "temporal_arb" in data
    assert "config_recommendation" in data
    assert "leader_quality" in data
    assert "report" in data


def test_analyze_caches_by_address(client: TestClient, tmp_path) -> None:
    """POST with leader_address caches result for GET endpoints."""
    csv_path = tmp_path / "trades.csv"
    _write_trade_csv(csv_path)

    r = client.post("/api/polymarket/analyze", json={
        "trade_data_path": str(csv_path),
        "strike": 50_000,
        "expiry_ts_ms": 1709100000000,
        "leader_address": "0xabc123",
    })
    assert r.status_code == 200
    assert "0xabc123" in _singletons._POLYMARKET_CACHE


def test_analyze_missing_file(client: TestClient) -> None:
    """POST with bad path returns 404."""
    r = client.post("/api/polymarket/analyze", json={
        "trade_data_path": "/nonexistent/trades.csv",
    })
    assert r.status_code == 404


# ──── GET /api/polymarket/leaders/{address}/diagnostics ────


def test_diagnostics_not_found(client: TestClient) -> None:
    """GET diagnostics for unknown leader returns 404."""
    r = client.get("/api/polymarket/leaders/0xunknown/diagnostics")
    assert r.status_code == 404


def test_diagnostics_returns_contract(client: TestClient, tmp_path) -> None:
    """GET diagnostics returns CopyLeaderDiagnostics-compatible shape."""
    csv_path = tmp_path / "trades.csv"
    _write_trade_csv(csv_path)

    # First analyze
    client.post("/api/polymarket/analyze", json={
        "trade_data_path": str(csv_path),
        "strike": 50_000,
        "expiry_ts_ms": 1709100000000,
        "leader_address": "0xleader1",
    })

    # Then fetch diagnostics
    r = client.get("/api/polymarket/leaders/0xleader1/diagnostics")
    assert r.status_code == 200
    data = r.json()

    # Verify CopyLeaderDiagnostics contract fields
    assert "address" in data
    assert data["address"] == "0xleader1"
    assert "temporalArbLikelihood" in data
    assert "edgeSurvivalRate" in data
    assert "driftExceedRate" in data
    assert "confidence" in data
    assert "generatedAt" in data
    assert "sampleSize" in data
    assert "completeness" in data
    assert "basis" in data

    # Verify types
    assert isinstance(data["temporalArbLikelihood"], (int, float))
    assert isinstance(data["edgeSurvivalRate"], (int, float))
    assert isinstance(data["sampleSize"], int)
    assert 0 <= data["completeness"] <= 1.0


# ──── GET /api/polymarket/leaders/{address}/factors ────


def test_factors_not_found(client: TestClient) -> None:
    """GET factors for unknown leader returns 404."""
    r = client.get("/api/polymarket/leaders/0xunknown/factors")
    assert r.status_code == 404


def test_factors_returns_list(client: TestClient, tmp_path) -> None:
    """GET factors returns CopyLeaderFactor[] compatible list."""
    csv_path = tmp_path / "trades.csv"
    _write_trade_csv(csv_path)

    client.post("/api/polymarket/analyze", json={
        "trade_data_path": str(csv_path),
        "strike": 50_000,
        "expiry_ts_ms": 1709100000000,
        "leader_address": "0xleader2",
    })

    r = client.get("/api/polymarket/leaders/0xleader2/factors")
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data, list)
    assert len(data) > 0

    # Each factor has factor, weight, contribution
    for f in data:
        assert "factor" in f
        assert "weight" in f
        assert "contribution" in f
        assert isinstance(f["weight"], (int, float))
        assert isinstance(f["contribution"], (int, float))


# ──── GET /api/polymarket/leaders/{address}/quality ────


def test_quality_not_found(client: TestClient) -> None:
    """GET quality for unknown leader returns 404."""
    r = client.get("/api/polymarket/leaders/0xunknown/quality")
    assert r.status_code == 404


def test_quality_returns_score(client: TestClient, tmp_path) -> None:
    """GET quality returns leader quality score."""
    csv_path = tmp_path / "trades.csv"
    _write_trade_csv(csv_path)

    client.post("/api/polymarket/analyze", json={
        "trade_data_path": str(csv_path),
        "strike": 50_000,
        "expiry_ts_ms": 1709100000000,
        "leader_address": "0xleader3",
    })

    r = client.get("/api/polymarket/leaders/0xleader3/quality")
    assert r.status_code == 200
    data = r.json()
    assert "score" in data
    assert "grade" in data
    assert "components" in data
    assert 0 <= data["score"] <= 100


# ──── GET /api/polymarket/leaders/{address}/config ────


def test_config_returns_recommendations(client: TestClient, tmp_path) -> None:
    """GET config returns deployment parameter recommendations."""
    csv_path = tmp_path / "trades.csv"
    _write_trade_csv(csv_path)

    client.post("/api/polymarket/analyze", json={
        "trade_data_path": str(csv_path),
        "strike": 50_000,
        "expiry_ts_ms": 1709100000000,
        "leader_address": "0xleader4",
    })

    r = client.get("/api/polymarket/leaders/0xleader4/config")
    assert r.status_code == 200
    data = r.json()
    assert "drift_tier" in data
    assert "min_liquidity" in data
    assert "max_spread" in data
    assert "throttle_target" in data
    assert "daily_deploy_budget" in data


# ──── GET /api/polymarket/leaders ────


def test_list_leaders_empty(client: TestClient) -> None:
    """GET leaders returns empty list when no analyses exist."""
    r = client.get("/api/polymarket/leaders")
    assert r.status_code == 200
    assert r.json() == []


def test_list_leaders_after_analyze(client: TestClient, tmp_path) -> None:
    """GET leaders returns analyzed leaders sorted by score."""
    csv_path = tmp_path / "trades.csv"
    _write_trade_csv(csv_path)

    for addr in ["0xleaderA", "0xleaderB"]:
        client.post("/api/polymarket/analyze", json={
            "trade_data_path": str(csv_path),
            "strike": 50_000,
            "expiry_ts_ms": 1709100000000,
            "leader_address": addr,
        })

    r = client.get("/api/polymarket/leaders")
    assert r.status_code == 200
    data = r.json()
    assert len(data) == 2
    for leader in data:
        assert "address" in leader
        assert "score" in leader
        assert "grade" in leader
        assert "primaryFamily" in leader


# ──── GET /api/polymarket/leaders/{address}/report ────


def test_report_returns_markdown(client: TestClient, tmp_path) -> None:
    """GET report returns markdown report text."""
    csv_path = tmp_path / "trades.csv"
    _write_trade_csv(csv_path)

    client.post("/api/polymarket/analyze", json={
        "trade_data_path": str(csv_path),
        "strike": 50_000,
        "expiry_ts_ms": 1709100000000,
        "leader_address": "0xleader5",
    })

    r = client.get("/api/polymarket/leaders/0xleader5/report")
    assert r.status_code == 200
    data = r.json()
    assert "report" in data
    assert "# Polymarket Edge Report" in data["report"]
    assert "## Edge Summary" in data["report"]


# ──── Discovery endpoint updated ────


def test_api_info_includes_polymarket(client: TestClient) -> None:
    """GET /api includes polymarket links in discovery."""
    r = client.get("/api")
    assert r.status_code == 200
    data = r.json()
    assert "polymarket_analyze" in data["links"]
    assert "polymarket_leaders" in data["links"]
