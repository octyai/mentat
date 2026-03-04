# Tests for Ruin Analysis API and generic artifact file serving.

from __future__ import annotations

import importlib
import json
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from mentat.api import app

api_app_module = importlib.import_module("mentat.api.app")


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture(autouse=True)
def _reset_ruin_jobs(monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory) -> None:
    jobs_file = tmp_path_factory.mktemp("ruin_jobs") / "ruin_jobs.json"
    artifacts_dir = tmp_path_factory.mktemp("artifacts")
    monkeypatch.setenv("MENTAT_RUIN_JOBS_PATH", str(jobs_file))
    monkeypatch.setenv("MENTAT_ARTIFACTS_DIR", str(artifacts_dir))
    api_app_module._RUIN_JOBS.clear()
    api_app_module._RUIN_JOB_ORDER.clear()
    api_app_module._RUIN_JOBS_LOADED = False
    api_app_module._RUIN_JOBS_LOADED_FROM = None


def _make_trade_pnls(n: int = 200, seed: int = 42) -> list[float]:
    """Generate synthetic trade PnLs with positive edge."""
    rng = np.random.RandomState(seed)
    pnls = []
    for _ in range(n):
        if rng.random() < 0.55:
            pnls.append(round(float(rng.uniform(50, 300)), 2))
        else:
            pnls.append(round(float(rng.uniform(-250, -50)), 2))
    rng.shuffle(pnls)
    return pnls


# ──── Submit ────

def test_submit_ruin_analysis(client: TestClient) -> None:
    """POST /api/ruin/analyze with valid PnLs returns completed job."""
    pnls = _make_trade_pnls()
    r = client.post("/api/ruin/analyze", json={"trade_pnls": pnls})
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "completed"
    assert data["id"]
    assert data["bundle_path"]


def test_submit_fields_present(client: TestClient) -> None:
    """Completed ruin job contains expected summary fields."""
    pnls = _make_trade_pnls()
    r = client.post("/api/ruin/analyze", json={"trade_pnls": pnls})
    data = r.json()
    assert "n_trades" in data
    assert "moderate_fraction" in data
    assert "ruin_curve" in data


def test_submit_bad_pnls_422(client: TestClient) -> None:
    """POST /api/ruin/analyze with <2 PnLs returns 422."""
    r = client.post("/api/ruin/analyze", json={"trade_pnls": [100.0]})
    assert r.status_code == 422


def test_submit_with_scenarios(client: TestClient) -> None:
    """Scenarios are passed through to the bundle builder."""
    pnls = _make_trade_pnls()
    scenarios = [{"name": "stress", "loss_multiplier": 2.0}]
    r = client.post("/api/ruin/analyze", json={"trade_pnls": pnls, "scenarios": scenarios})
    data = r.json()
    assert data["status"] == "completed"


def test_submit_custom_fractions(client: TestClient) -> None:
    """Custom fractions override default sweep."""
    pnls = _make_trade_pnls()
    r = client.post("/api/ruin/analyze", json={
        "trade_pnls": pnls,
        "fractions": [0.01, 0.05, 0.10],
        "name": "custom_frac",
    })
    data = r.json()
    assert data["status"] == "completed"
    assert data["name"] == "custom_frac"


# ──── List ────

def test_list_empty(client: TestClient) -> None:
    """GET /api/ruin/jobs returns empty list initially."""
    r = client.get("/api/ruin/jobs")
    assert r.status_code == 200
    assert r.json() == []


def test_list_after_submit(client: TestClient) -> None:
    """GET /api/ruin/jobs returns job after submission."""
    pnls = _make_trade_pnls()
    client.post("/api/ruin/analyze", json={"trade_pnls": pnls})
    r = client.get("/api/ruin/jobs")
    data = r.json()
    assert len(data) == 1
    assert "id" in data[0]
    assert "n_trades" in data[0]


def test_list_newest_first(client: TestClient) -> None:
    """Jobs are listed newest-first."""
    pnls = _make_trade_pnls()
    client.post("/api/ruin/analyze", json={"trade_pnls": pnls, "name": "first"})
    client.post("/api/ruin/analyze", json={"trade_pnls": pnls, "name": "second"})
    jobs = client.get("/api/ruin/jobs").json()
    assert jobs[0]["name"] == "second"
    assert jobs[1]["name"] == "first"


# ──── Get ────

def test_get_exists(client: TestClient) -> None:
    """GET /api/ruin/jobs/{id} returns full detail."""
    pnls = _make_trade_pnls()
    job = client.post("/api/ruin/analyze", json={"trade_pnls": pnls}).json()
    r = client.get(f"/api/ruin/jobs/{job['id']}")
    assert r.status_code == 200
    assert r.json()["id"] == job["id"]
    assert "ruin_curve" in r.json()


def test_get_404(client: TestClient) -> None:
    """GET /api/ruin/jobs/{id} returns 404 for unknown id."""
    r = client.get("/api/ruin/jobs/nonexistent")
    assert r.status_code == 404


# ──── Persistence ────

def test_persistence_survives_reset(client: TestClient) -> None:
    """Job data persists across in-memory resets."""
    pnls = _make_trade_pnls()
    job = client.post("/api/ruin/analyze", json={"trade_pnls": pnls}).json()

    # Simulate process restart
    api_app_module._RUIN_JOBS.clear()
    api_app_module._RUIN_JOB_ORDER.clear()
    api_app_module._RUIN_JOBS_LOADED = False

    r = client.get("/api/ruin/jobs")
    assert len(r.json()) == 1
    assert r.json()[0]["id"] == job["id"]


# ──── Artifact file serving ────

def test_artifact_file_served(client: TestClient) -> None:
    """GET /api/artifacts/{bundle}/files/{file} serves JSON."""
    artifacts_dir = api_app_module._artifacts_dir()
    bundle_dir = artifacts_dir / "test_bundle"
    bundle_dir.mkdir(parents=True, exist_ok=True)
    (bundle_dir / "data.json").write_text(json.dumps({"key": "value"}))

    r = client.get("/api/artifacts/test_bundle/files/data.json")
    assert r.status_code == 200
    assert r.json() == {"key": "value"}


def test_artifact_file_404_bundle(client: TestClient) -> None:
    """Returns 404 for non-existent bundle."""
    r = client.get("/api/artifacts/no_such_bundle/files/data.json")
    assert r.status_code == 404


def test_artifact_file_404_file(client: TestClient) -> None:
    """Returns 404 for non-existent file in existing bundle."""
    artifacts_dir = api_app_module._artifacts_dir()
    bundle_dir = artifacts_dir / "exists_bundle"
    bundle_dir.mkdir(parents=True, exist_ok=True)

    r = client.get("/api/artifacts/exists_bundle/files/missing.json")
    assert r.status_code == 404


def test_artifact_file_traversal_400(client: TestClient) -> None:
    """Path traversal attempts return 400."""
    # FastAPI URL-decodes %2F to /, so test with literal '..' in the path segment
    r = client.get("/api/artifacts/test..bundle/files/data.json")
    assert r.status_code == 400


def test_artifact_file_non_json_400(client: TestClient) -> None:
    """Non-JSON files return 400."""
    r = client.get("/api/artifacts/bundle/files/data.txt")
    assert r.status_code == 400
