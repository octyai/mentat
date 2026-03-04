# Tests for Inference Job API (POST/GET /api/inference/jobs, promote).

from __future__ import annotations

import importlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from mentat.api import app

api_app_module = importlib.import_module("mentat.api.app")


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture(autouse=True)
def _reset_inference_jobs(monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory) -> None:
    jobs_file = tmp_path_factory.mktemp("inf_jobs") / "inference_jobs.json"
    monkeypatch.setenv("MENTAT_INFERENCE_JOBS_PATH", str(jobs_file))
    monkeypatch.setenv("MENTAT_ARTIFACTS_DIR", str(tmp_path_factory.mktemp("artifacts")))
    api_app_module._INFERENCE_JOBS.clear()
    api_app_module._INFERENCE_JOB_ORDER.clear()
    api_app_module._INFERENCE_JOBS_LOADED = False
    api_app_module._INFERENCE_JOBS_LOADED_FROM = None


def _make_trade_csv(path: Path, n: int = 100, seed: int = 42) -> Path:
    """Write a synthetic Polymarket-style trade CSV and return path."""
    rng = np.random.RandomState(seed)
    base_ts = 1_700_000_000_000
    rows = []
    for i in range(n):
        ts = base_ts + i * 60_000
        side = rng.choice(["buy", "sell"])
        price = round(rng.uniform(0.1, 0.9), 4)
        pnl = round(rng.uniform(-50, 80), 2)
        rows.append({
            "timestamp": ts,
            "market_id": f"cond_{i % 5}",
            "instrument": f"slug_{i % 3}",
            "side": side,
            "price": price,
            "size": round(rng.uniform(10, 500), 2),
            "realized_pnl": pnl,
            "fees": round(abs(pnl) * 0.01, 4),
            "outcome": "win" if pnl > 0 else "loss",
        })
    df = pd.DataFrame(rows)
    csv_path = path / "trades.csv"
    df.to_csv(csv_path, index=False)
    return csv_path


# ──── Submit ────

def test_submit_inference_job(client: TestClient, tmp_path: Path) -> None:
    """POST /api/inference/jobs with valid CSV returns completed job."""
    csv = _make_trade_csv(tmp_path)
    r = client.post("/api/inference/jobs", json={"trade_data_path": str(csv)})
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "completed"
    assert data["id"]
    assert data["bundle_path"]


def test_submit_bad_path(client: TestClient) -> None:
    """POST /api/inference/jobs with missing file returns 400."""
    r = client.post("/api/inference/jobs", json={"trade_data_path": "/nonexistent/trades.csv"})
    assert r.status_code == 400
    assert "not found" in r.json()["detail"].lower()


def test_submit_fields_present(client: TestClient, tmp_path: Path) -> None:
    """Completed job contains expected summary fields."""
    csv = _make_trade_csv(tmp_path)
    r = client.post("/api/inference/jobs", json={"trade_data_path": str(csv)})
    data = r.json()
    assert "n_trades" in data
    assert "win_rate" in data
    assert "n_significant" in data
    assert "account_stats" in data
    assert "hypothesis_results" in data


def test_submit_with_name(client: TestClient, tmp_path: Path) -> None:
    """Job name is preserved when provided."""
    csv = _make_trade_csv(tmp_path)
    r = client.post("/api/inference/jobs", json={"trade_data_path": str(csv), "name": "my_test"})
    data = r.json()
    assert data["name"] == "my_test"


def test_submit_with_overrides(client: TestClient, tmp_path: Path) -> None:
    """Override parameters are passed through."""
    csv = _make_trade_csv(tmp_path)
    r = client.post("/api/inference/jobs", json={
        "trade_data_path": str(csv),
        "alpha": 0.10,
        "n_folds": 3,
        "max_depth": 2,
        "run_rules": False,
        "run_validation": False,
    })
    data = r.json()
    assert data["status"] == "completed"
    assert data["request"]["alpha"] == 0.10
    assert data["request"]["n_folds"] == 3


# ──── List ────

def test_list_empty(client: TestClient) -> None:
    """GET /api/inference/jobs returns empty list initially."""
    r = client.get("/api/inference/jobs")
    assert r.status_code == 200
    assert r.json() == []


def test_list_after_submit(client: TestClient, tmp_path: Path) -> None:
    """GET /api/inference/jobs returns job after submission."""
    csv = _make_trade_csv(tmp_path)
    client.post("/api/inference/jobs", json={"trade_data_path": str(csv)})
    r = client.get("/api/inference/jobs")
    data = r.json()
    assert len(data) == 1
    assert "id" in data[0]
    assert "n_trades" in data[0]


def test_list_newest_first(client: TestClient, tmp_path: Path) -> None:
    """Jobs are listed newest-first."""
    csv = _make_trade_csv(tmp_path)
    r1 = client.post("/api/inference/jobs", json={"trade_data_path": str(csv), "name": "first"})
    r2 = client.post("/api/inference/jobs", json={"trade_data_path": str(csv), "name": "second"})
    jobs = client.get("/api/inference/jobs").json()
    assert jobs[0]["name"] == "second"
    assert jobs[1]["name"] == "first"


# ──── Get ────

def test_get_exists(client: TestClient, tmp_path: Path) -> None:
    """GET /api/inference/jobs/{id} returns full detail."""
    csv = _make_trade_csv(tmp_path)
    job = client.post("/api/inference/jobs", json={"trade_data_path": str(csv)}).json()
    r = client.get(f"/api/inference/jobs/{job['id']}")
    assert r.status_code == 200
    assert r.json()["id"] == job["id"]
    assert "bundle_path" in r.json()


def test_get_404(client: TestClient) -> None:
    """GET /api/inference/jobs/{id} returns 404 for unknown id."""
    r = client.get("/api/inference/jobs/nonexistent")
    assert r.status_code == 404


# ──── Promote ────

def test_promote_success(client: TestClient, tmp_path: Path) -> None:
    """POST /api/inference/jobs/{id}/promote creates artifact bundle."""
    csv = _make_trade_csv(tmp_path)
    job = client.post("/api/inference/jobs", json={"trade_data_path": str(csv)}).json()
    r = client.post(f"/api/inference/jobs/{job['id']}/promote")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "promoted"
    assert "artifact_path" in data


def test_promote_not_completed(client: TestClient) -> None:
    """Promoting a non-completed job returns 400."""
    # Inject a fake failed job; mark loaded so ensure_loaded won't reload from disk
    api_app_module._INFERENCE_JOBS_LOADED = True
    api_app_module._INFERENCE_JOBS_LOADED_FROM = api_app_module._inference_jobs_path()
    api_app_module._INFERENCE_JOBS["fake_fail"] = {"id": "fake_fail", "status": "failed", "request": {}}
    api_app_module._INFERENCE_JOB_ORDER.insert(0, "fake_fail")
    r = client.post("/api/inference/jobs/fake_fail/promote")
    assert r.status_code == 400


def test_promote_unknown_404(client: TestClient) -> None:
    """Promoting unknown job returns 404."""
    r = client.post("/api/inference/jobs/unknown/promote")
    assert r.status_code == 404


def test_promote_creates_artifact(client: TestClient, tmp_path: Path) -> None:
    """Promoted artifact bundle exists on disk."""
    csv = _make_trade_csv(tmp_path)
    job = client.post("/api/inference/jobs", json={"trade_data_path": str(csv)}).json()
    promote = client.post(f"/api/inference/jobs/{job['id']}/promote").json()
    assert Path(promote["artifact_path"]).is_dir()


# ──── Persistence ────

def test_persistence_survives_reset(client: TestClient, tmp_path: Path) -> None:
    """Job data persists across in-memory resets."""
    csv = _make_trade_csv(tmp_path)
    job = client.post("/api/inference/jobs", json={"trade_data_path": str(csv)}).json()

    # Simulate process restart: clear in-memory state
    api_app_module._INFERENCE_JOBS.clear()
    api_app_module._INFERENCE_JOB_ORDER.clear()
    api_app_module._INFERENCE_JOBS_LOADED = False

    # Jobs should reload from disk
    r = client.get("/api/inference/jobs")
    assert len(r.json()) == 1
    assert r.json()[0]["id"] == job["id"]


# ──── Discovery ────

def test_discovery_link(client: TestClient) -> None:
    """GET /api includes inference_jobs link."""
    r = client.get("/api")
    assert r.status_code == 200
    assert r.json()["links"]["inference_jobs"] == "/api/inference/jobs"
