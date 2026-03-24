# API tests: health, list models, backtest, model upload.

import zipfile
import importlib
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch, MagicMock

import pytest
from fastapi.testclient import TestClient

from mentat.api import app
api_app_module = importlib.import_module("mentat.api.app")
import mentat.api.singletons as _singletons
import mentat.api.routes.backtest as _backtest_mod


class _HealthMockBackend:
    """Minimal mock backend for health-check DB test."""

    @property
    def dialect(self) -> str:
        return "postgresql"

    def execute_script(self, sql: str) -> None:
        pass

    def execute(self, sql: str, params: tuple = ()) -> int:
        return 0

    def executemany(self, sql: str, params_list: list) -> int:
        return 0

    def fetch_one(self, sql: str, params: tuple = ()) -> dict[str, Any] | None:
        return {"ok": 1}

    def fetch_all(self, sql: str, params: tuple = ()) -> list[dict[str, Any]]:
        return []

    def close(self) -> None:
        pass


@pytest.fixture
def _mock_shared_backend(monkeypatch: pytest.MonkeyPatch):
    """Patch _get_shared_backend in app to return a mock backend."""
    mock_backend = _HealthMockBackend()
    monkeypatch.setattr(api_app_module, "_get_shared_backend", lambda: mock_backend)
    return mock_backend


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture(autouse=True)
def _reset_backtest_jobs(monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory) -> None:
    jobs_file = tmp_path_factory.mktemp("jobs") / "backtest_jobs.json"
    ps_jobs_file = tmp_path_factory.mktemp("ps_jobs") / "parameter_search_jobs.json"
    monkeypatch.setenv("MENTAT_BACKTEST_JOBS_PATH", str(jobs_file))
    monkeypatch.setenv("MENTAT_PARAMETER_SEARCH_JOBS_PATH", str(ps_jobs_file))
    _singletons._backtest_store._jobs.clear()
    _singletons._backtest_store._order.clear()
    _singletons._backtest_store._loaded = False
    _singletons._param_search_store._jobs.clear()
    _singletons._param_search_store._order.clear()
    _singletons._param_search_store._loaded = False


def test_api_info(client: TestClient) -> None:
    """GET /api returns service, version, and links for discovery (including auth, roles for Settings)."""
    r = client.get("/api")
    assert r.status_code == 200
    data = r.json()
    assert data["service"] == "Mentat API"
    assert "version" in data
    assert data["links"]["health"] == "/api/health"
    assert data["links"]["auth"] == "/api/auth/me"
    assert data["links"]["roles"] == "/api/roles"
    assert data["links"]["model_compare"] == "/api/models/compare"
    assert data["links"]["parameter_search_jobs"] == "/api/backtest/parameter-search/jobs"
    assert data["links"]["docs"] == "/docs"
    assert data["links"]["openapi"] == "/openapi.json"


def test_api_ml_info(client: TestClient) -> None:
    """GET /api/ml returns ML discovery with links under /api/ml (including auth, roles for Settings)."""
    r = client.get("/api/ml")
    assert r.status_code == 200
    data = r.json()
    assert data["service"] == "Mentat ML API"
    assert data["links"]["health"] == "/api/ml/health"
    assert data["links"]["models"] == "/api/ml/models"
    assert data["links"]["backtest"] == "/api/ml/backtest"
    assert data["links"]["model_compare"] == "/api/ml/models/compare"
    assert data["links"]["parameter_search_jobs"] == "/api/ml/backtest/parameter-search/jobs"
    assert data["links"]["auth"] == "/api/ml/auth/me"
    assert data["links"]["roles"] == "/api/ml/roles"
    assert data["links"]["docs"] == "/docs"
    assert data["links"]["openapi"] == "/openapi.json"


def test_auth_me_default(client: TestClient) -> None:
    """GET /api/auth/me returns default principal (user_id, roles, permissions) when no headers."""
    r = client.get("/api/auth/me")
    assert r.status_code == 200
    data = r.json()
    assert "user_id" in data
    assert data["user_id"] == "default"
    assert "display_name" in data
    assert "roles" in data
    assert data["roles"] == ["viewer"]
    assert "permissions" in data
    assert "models:read" in data["permissions"]


def test_auth_me_headers(client: TestClient) -> None:
    """GET /api/auth/me uses X-User-Id and X-Roles when provided."""
    r = client.get(
        "/api/auth/me",
        headers={"X-User-Id": "alice", "X-Roles": "operator,viewer"},
    )
    assert r.status_code == 200
    data = r.json()
    assert data["user_id"] == "alice"
    assert data["display_name"] == "alice"
    assert "operator" in data["roles"]
    assert "viewer" in data["roles"]
    assert "backtest:run" in data["permissions"]


def test_list_roles(client: TestClient) -> None:
    """GET /api/roles returns role definitions (id, name, description) for Settings."""
    r = client.get("/api/roles")
    assert r.status_code == 200
    data = r.json()
    assert "roles" in data
    roles = data["roles"]
    ids = [x["id"] for x in roles]
    assert "viewer" in ids
    assert "operator" in ids
    assert "admin" in ids
    for role in roles:
        assert "id" in role
        assert "name" in role
        assert "description" in role


def test_ml_auth_me(client: TestClient) -> None:
    """GET /api/ml/auth/me is alias for GET /api/auth/me."""
    r = client.get("/api/ml/auth/me")
    assert r.status_code == 200
    data = r.json()
    assert "user_id" in data
    assert "roles" in data
    assert "permissions" in data


def test_ml_roles(client: TestClient) -> None:
    """GET /api/ml/roles is alias for GET /api/roles."""
    r = client.get("/api/ml/roles")
    assert r.status_code == 200
    data = r.json()
    assert "roles" in data
    assert len(data["roles"]) >= 3


def test_health(client: TestClient, _mock_shared_backend: Any) -> None:
    """GET /api/health returns 200, version, models_dir, and models_dir_accessible."""
    r = client.get("/api/health")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "ok"
    assert "version" in data
    assert "models_dir" in data
    assert "models_dir_accessible" in data
    assert isinstance(data["models_dir_accessible"], bool)


def test_ml_health_alias(client: TestClient, _mock_shared_backend: Any) -> None:
    """GET /api/ml/health is alias for GET /api/health."""
    r = client.get("/api/ml/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert "version" in r.json()


def test_readyz_ok(client: TestClient, _mock_shared_backend: Any) -> None:
    """GET /api/readyz returns 200 when DB is reachable."""
    r = client.get("/api/readyz")
    assert r.status_code == 200
    assert r.json()["status"] == "ready"


def test_readyz_unavailable(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """GET /api/readyz returns 503 when DB is unreachable."""

    def _fail_backend():
        raise ConnectionError("PG connection refused")

    monkeypatch.setattr(api_app_module, "_get_shared_backend", _fail_backend)
    r = client.get("/api/readyz")
    assert r.status_code == 503
    assert r.json()["status"] == "unavailable"
    assert "PG connection refused" in r.json()["detail"]


def test_livez(client: TestClient) -> None:
    """GET /api/livez always returns 200."""
    r = client.get("/api/livez")
    assert r.status_code == 200
    assert r.json()["status"] == "alive"


def test_metrics(client: TestClient) -> None:
    """GET /api/metrics returns uptime, request counts by path/status, and optional latency percentiles."""
    client.get("/api/health")
    client.get("/api/health")
    r = client.get("/api/metrics")
    assert r.status_code == 200
    data = r.json()
    assert "uptime_seconds" in data
    assert data["requests_total"] >= 3  # at least 2 health + 1 metrics
    assert "/api/health" in data["requests_by_path"]
    assert data["requests_by_path"]["/api/health"] >= 2
    assert "200" in data["requests_by_status"]
    assert "latency_seconds" in data
    assert "p50" in data["latency_seconds"] and "p95" in data["latency_seconds"]


def test_models_empty(client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """GET /api/models returns [] when models dir has no .onnx."""
    monkeypatch.setenv("MENTAT_MODELS_DIR", str(tmp_path))
    r = client.get("/api/models")
    assert r.status_code == 200
    assert r.json() == []


def test_models_list(client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """GET /api/models returns list when models dir has .onnx and optional artifacts."""
    (tmp_path / "m.onnx").write_bytes(b"\x00")
    (tmp_path / "m_feature_config.json").write_text("{}")
    monkeypatch.setenv("MENTAT_MODELS_DIR", str(tmp_path))
    # Force app to use new env by re-creating client after env change (TestClient uses app at import time).
    # Actually _models_dir() is called at request time, so it reads os.environ at request time. So we need
    # the env set before the request. Monkeypatch.setenv already does that for the test process.
    r = client.get("/api/models")
    assert r.status_code == 200
    data = r.json()
    assert len(data) == 1
    assert data[0]["name"] == "m"
    assert data[0]["onnx"] == "m.onnx"
    assert data[0]["feature_config"] is True
    assert data[0]["short_doc"] is False
    assert data[0]["feature_stats"] is False
    assert data[0]["data_manifest"] is False
    assert data[0]["manifest"] is False


def test_models_list_pagination(client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """GET /api/models with limit/offset returns slice and X-Total-Count header."""
    for i in range(5):
        (tmp_path / f"m{i}.onnx").write_bytes(b"\x00")
        (tmp_path / f"m{i}_feature_config.json").write_text("{}")
    monkeypatch.setenv("MENTAT_MODELS_DIR", str(tmp_path))
    r = client.get("/api/models?limit=2&offset=1")
    assert r.status_code == 200
    data = r.json()
    assert len(data) == 2
    assert data[0]["name"] == "m1"
    assert data[1]["name"] == "m2"
    assert r.headers.get("X-Total-Count") == "5"
    # No params: full list, header still set
    r_all = client.get("/api/models")
    assert r_all.status_code == 200
    assert len(r_all.json()) == 5
    assert r_all.headers.get("X-Total-Count") == "5"


def test_get_model(client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """GET /api/models/{name} returns single model metadata; 404 when missing."""
    (tmp_path / "my_model.onnx").write_bytes(b"\x00")
    (tmp_path / "my_model_feature_config.json").write_text("{}")
    monkeypatch.setenv("MENTAT_MODELS_DIR", str(tmp_path))
    r = client.get("/api/models/my_model")
    assert r.status_code == 200
    data = r.json()
    assert data["name"] == "my_model"
    assert data["onnx"] == "my_model.onnx"
    assert data["feature_config"] is True
    r404 = client.get("/api/models/nonexistent")
    assert r404.status_code == 404


def test_backtest_success(
    client: TestClient,
    tmp_path: Path,
) -> None:
    """POST /api/backtest with valid fixture paths returns BacktestResult-shaped JSON."""
    from mentat.export import export_sklearn_to_onnx
    from mentat.features import export_feature_config, feature_names
    from mentat.loaders import load_snapshots
    import numpy as np
    from sklearn.linear_model import LogisticRegression

    # Fixture data
    fixture_path = Path(__file__).resolve().parent / "fixtures" / "snapshots.parquet"
    data_path = tmp_path / "data.parquet"
    if fixture_path.exists():
        import shutil
        shutil.copy(fixture_path, data_path)
    else:
        pytest.skip("fixtures/snapshots.parquet not found")
    # Minimal ONNX + feature config
    n_features = len(feature_names())
    clf = LogisticRegression()
    X = np.random.randn(50, n_features).astype(np.float32)
    y = np.array([1, -1] * 25)
    clf.fit(X, y)
    onnx_path = tmp_path / "m.onnx"
    export_sklearn_to_onnx(clf, num_features=n_features, path=onnx_path)
    fc_path = tmp_path / "m_feature_config.json"
    export_feature_config(fc_path)

    r = client.post(
        "/api/backtest",
        json={
            "data_path": str(data_path),
            "onnx_path": str(onnx_path),
            "feature_config_path": str(fc_path),
            "include_equity_curve": False,
        },
    )
    assert r.status_code == 200
    data = r.json()
    assert "sharpe_ratio" in data
    assert "net_pnl" in data
    assert "num_trades" in data
    assert "equity_curve" not in data
    assert "trade_pnls" not in data


def test_backtest_with_monte_carlo(
    client: TestClient,
    tmp_path: Path,
) -> None:
    """POST /api/backtest with run_monte_carlo=true returns monte_carlo (wire-ready for Crank Control)."""
    from mentat.export import export_sklearn_to_onnx
    from mentat.features import export_feature_config, feature_names
    import numpy as np
    from sklearn.linear_model import LogisticRegression

    fixture_path = Path(__file__).resolve().parent / "fixtures" / "snapshots.parquet"
    data_path = tmp_path / "data.parquet"
    if fixture_path.exists():
        import shutil
        shutil.copy(fixture_path, data_path)
    else:
        pytest.skip("fixtures/snapshots.parquet not found")
    n_features = len(feature_names())
    clf = LogisticRegression()
    X = np.random.randn(50, n_features).astype(np.float32)
    y = np.array([1, -1] * 25)
    clf.fit(X, y)
    onnx_path = tmp_path / "m.onnx"
    export_sklearn_to_onnx(clf, num_features=n_features, path=onnx_path)
    fc_path = tmp_path / "m_feature_config.json"
    export_feature_config(fc_path)

    r = client.post(
        "/api/backtest",
        json={
            "data_path": str(data_path),
            "onnx_path": str(onnx_path),
            "feature_config_path": str(fc_path),
            "include_equity_curve": False,
            "run_monte_carlo": True,
            "num_monte_carlo_runs": 20,
        },
    )
    assert r.status_code == 200
    data = r.json()
    assert "monte_carlo" in data
    mc = data["monte_carlo"]
    assert mc["num_runs"] == 20
    assert "pnl_percentiles" in mc
    assert mc["pnl_percentiles"].keys() >= {"p5", "p50", "p95"}
    assert "sharpe_percentiles" in mc
    assert mc["sharpe_percentiles"].keys() >= {"p5", "p50", "p95"}
    assert "confidence_interval_95" in mc
    assert len(mc["confidence_interval_95"]) == 2
    assert "equity_curve" not in data
    assert "trade_pnls" not in data


def test_backtest_400_missing_file(client: TestClient, tmp_path: Path) -> None:
    """POST /api/backtest with missing file returns 400."""
    r = client.post(
        "/api/backtest",
        json={
            "data_path": str(tmp_path / "nonexistent.parquet"),
            "onnx_path": str(tmp_path / "n.onnx"),
            "feature_config_path": str(tmp_path / "n.json"),
            "include_equity_curve": False,
        },
    )
    assert r.status_code == 400


def test_delete_model(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """DELETE /api/models/{name} and DELETE /api/ml/models/{id} remove model artifacts; 404 when missing."""
    monkeypatch.setenv("MENTAT_MODELS_DIR", str(tmp_path))
    (tmp_path / "del_me.onnx").write_bytes(b"\x00")
    (tmp_path / "del_me_feature_config.json").write_text("{}")
    r = client.delete("/api/models/del_me")
    assert r.status_code == 200
    assert r.json()["name"] == "del_me"
    assert r.json()["status"] == "deleted"
    assert not (tmp_path / "del_me.onnx").exists()
    assert not (tmp_path / "del_me_feature_config.json").exists()
    r404 = client.delete("/api/models/nonexistent")
    assert r404.status_code == 404
    (tmp_path / "ml_del.onnx").write_bytes(b"\x00")
    r2 = client.delete("/api/ml/models/ml_del")
    assert r2.status_code == 200
    assert r2.json()["status"] == "deleted"
    assert not (tmp_path / "ml_del.onnx").exists()


def test_ml_backtest_alias(
    client: TestClient, tmp_path: Path
) -> None:
    """POST /api/ml/backtest is alias for POST /api/backtest; same request/response."""
    from mentat.export import export_sklearn_to_onnx
    from mentat.features import export_feature_config, feature_names
    import numpy as np
    from sklearn.linear_model import LogisticRegression

    fixture_path = Path(__file__).resolve().parent / "fixtures" / "snapshots.parquet"
    data_path = tmp_path / "data.parquet"
    if fixture_path.exists():
        import shutil
        shutil.copy(fixture_path, data_path)
    else:
        pytest.skip("fixtures/snapshots.parquet not found")
    n_features = len(feature_names())
    clf = LogisticRegression()
    X = np.random.randn(50, n_features).astype(np.float32)
    y = np.array([1, -1] * 25)
    clf.fit(X, y)
    onnx_path = tmp_path / "m.onnx"
    export_sklearn_to_onnx(clf, num_features=n_features, path=onnx_path)
    fc_path = tmp_path / "m_feature_config.json"
    export_feature_config(fc_path)

    r = client.post(
        "/api/ml/backtest",
        json={
            "data_path": str(data_path),
            "onnx_path": str(onnx_path),
            "feature_config_path": str(fc_path),
            "include_equity_curve": False,
        },
    )
    assert r.status_code == 200
    assert "sharpe_ratio" in r.json()
    assert "net_pnl" in r.json()


def test_backtest_jobs_list_empty(client: TestClient) -> None:
    """GET /api/backtest/jobs returns empty list initially."""
    r = client.get("/api/backtest/jobs")
    assert r.status_code == 200
    assert r.json() == {"jobs": []}


def test_backtest_jobs_submit_and_get(client: TestClient, tmp_path: Path) -> None:
    """POST /api/backtest/jobs creates a completed job; GET /api/backtest/jobs/{id} returns full job."""
    from mentat.export import export_sklearn_to_onnx
    from mentat.features import export_feature_config, feature_names
    import numpy as np
    from sklearn.linear_model import LogisticRegression

    fixture_path = Path(__file__).resolve().parent / "fixtures" / "snapshots.parquet"
    data_path = tmp_path / "data.parquet"
    if fixture_path.exists():
        import shutil
        shutil.copy(fixture_path, data_path)
    else:
        pytest.skip("fixtures/snapshots.parquet not found")
    n_features = len(feature_names())
    clf = LogisticRegression()
    X = np.random.randn(50, n_features).astype(np.float32)
    y = np.array([1, -1] * 25)
    clf.fit(X, y)
    onnx_path = tmp_path / "m.onnx"
    export_sklearn_to_onnx(clf, num_features=n_features, path=onnx_path)
    fc_path = tmp_path / "m_feature_config.json"
    export_feature_config(fc_path)

    submit = client.post(
        "/api/backtest/jobs",
        json={
            "data_path": str(data_path),
            "onnx_path": str(onnx_path),
            "feature_config_path": str(fc_path),
            "include_equity_curve": False,
            "symbol": "BTCUSDT",
            "start_date": "2025-01-01",
            "end_date": "2025-01-31",
        },
    )
    assert submit.status_code == 200
    job = submit.json()
    assert job["status"] == "completed"
    assert "id" in job
    assert job["symbol"] == "BTCUSDT"
    assert job["start_date"] == "2025-01-01"
    assert job["end_date"] == "2025-01-31"
    assert "result" in job and isinstance(job["result"], dict)

    r_list = client.get("/api/backtest/jobs")
    assert r_list.status_code == 200
    jobs = r_list.json()["jobs"]
    assert len(jobs) == 1
    assert jobs[0]["id"] == job["id"]
    assert jobs[0]["status"] == "completed"
    assert "sharpe" in jobs[0]
    assert "sortino" in jobs[0]

    r_get = client.get(f"/api/backtest/jobs/{job['id']}")
    assert r_get.status_code == 200
    got = r_get.json()
    assert got["id"] == job["id"]
    assert got["status"] == "completed"
    assert "request" in got
    assert "result" in got


def test_backtest_run_records_job(client: TestClient, tmp_path: Path) -> None:
    """POST /api/backtest auto-records a completed job visible in GET /api/backtest/jobs."""
    from mentat.export import export_sklearn_to_onnx
    from mentat.features import export_feature_config, feature_names
    import numpy as np
    from sklearn.linear_model import LogisticRegression

    fixture_path = Path(__file__).resolve().parent / "fixtures" / "snapshots.parquet"
    data_path = tmp_path / "data.parquet"
    if fixture_path.exists():
        import shutil
        shutil.copy(fixture_path, data_path)
    else:
        pytest.skip("fixtures/snapshots.parquet not found")
    n_features = len(feature_names())
    clf = LogisticRegression()
    X = np.random.randn(50, n_features).astype(np.float32)
    y = np.array([1, -1] * 25)
    clf.fit(X, y)
    onnx_path = tmp_path / "m.onnx"
    export_sklearn_to_onnx(clf, num_features=n_features, path=onnx_path)
    fc_path = tmp_path / "m_feature_config.json"
    export_feature_config(fc_path)

    r = client.post(
        "/api/backtest",
        json={
            "data_path": str(data_path),
            "onnx_path": str(onnx_path),
            "feature_config_path": str(fc_path),
            "include_equity_curve": False,
        },
    )
    assert r.status_code == 200

    jobs = client.get("/api/backtest/jobs").json()["jobs"]
    assert len(jobs) == 1
    assert jobs[0]["status"] == "completed"


def test_backtest_jobs_ml_aliases(client: TestClient) -> None:
    """GET /api/ml/backtest/jobs and GET /api/ml/backtest/jobs/{id} alias base backtest jobs endpoints."""
    r_list = client.get("/api/ml/backtest/jobs")
    assert r_list.status_code == 200
    assert r_list.json() == {"jobs": []}

    r_404 = client.get("/api/ml/backtest/jobs/does-not-exist")
    assert r_404.status_code == 404


def test_backtest_jobs_compare_endpoint(client: TestClient) -> None:
    """GET /api/backtest/jobs/compare returns metrics comparison and leaderboard."""
    req = _backtest_mod.BacktestRequest(
        data_path="d.parquet",
        onnx_path="m.onnx",
        feature_config_path="m_feature_config.json",
    )
    j1 = _backtest_mod._record_backtest_job(
        req,
        status="completed",
        result={"net_pnl": 10.0, "sharpe_ratio": 0.2, "sortino_ratio": 0.3, "num_trades": 1, "max_drawdown": 1.0},
    )
    j2 = _backtest_mod._record_backtest_job(
        req,
        status="completed",
        result={"net_pnl": 20.0, "sharpe_ratio": 0.5, "sortino_ratio": 0.7, "num_trades": 2, "max_drawdown": 0.8},
    )

    r = client.get("/api/backtest/jobs/compare")
    assert r.status_code == 200
    data = r.json()
    assert len(data["jobs"]) >= 2
    assert data["best_job_id"] == j2["id"]
    assert data["leaderboard"][0]["id"] == j2["id"]

    r_ids = client.get(f"/api/ml/backtest/jobs/compare?job_ids={j1['id']}")
    assert r_ids.status_code == 200
    d_ids = r_ids.json()
    assert len(d_ids["jobs"]) == 1
    assert d_ids["jobs"][0]["id"] == j1["id"]


def test_backtest_jobs_persist_to_disk(client: TestClient, tmp_path: Path) -> None:
    """Backtest jobs are persisted and reloaded from disk after in-memory reset."""
    from mentat.export import export_sklearn_to_onnx
    from mentat.features import export_feature_config, feature_names
    import numpy as np
    from sklearn.linear_model import LogisticRegression

    fixture_path = Path(__file__).resolve().parent / "fixtures" / "snapshots.parquet"
    data_path = tmp_path / "data.parquet"
    if fixture_path.exists():
        import shutil
        shutil.copy(fixture_path, data_path)
    else:
        pytest.skip("fixtures/snapshots.parquet not found")
    n_features = len(feature_names())
    clf = LogisticRegression()
    X = np.random.randn(50, n_features).astype(np.float32)
    y = np.array([1, -1] * 25)
    clf.fit(X, y)
    onnx_path = tmp_path / "m.onnx"
    export_sklearn_to_onnx(clf, num_features=n_features, path=onnx_path)
    fc_path = tmp_path / "m_feature_config.json"
    export_feature_config(fc_path)

    r = client.post(
        "/api/backtest",
        json={
            "data_path": str(data_path),
            "onnx_path": str(onnx_path),
            "feature_config_path": str(fc_path),
            "include_equity_curve": False,
        },
    )
    assert r.status_code == 200
    before = client.get("/api/backtest/jobs").json()["jobs"]
    assert len(before) == 1
    job_id = before[0]["id"]

    # Simulate process restart: reset in-memory state without touching disk file.
    _singletons._backtest_store._jobs.clear()
    _singletons._backtest_store._order.clear()
    _singletons._backtest_store._loaded = False

    after = client.get("/api/backtest/jobs").json()["jobs"]
    assert len(after) == 1
    assert after[0]["id"] == job_id


def test_parameter_search_jobs_submit_and_list(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """POST /api/backtest/parameter-search/jobs runs search and appears in list/detail endpoints."""
    fake_best_result = SimpleNamespace(
        backtest_result=SimpleNamespace(
            sharpe_ratio=1.23,
            net_pnl=456.0,
            sortino_ratio=1.11,
            num_trades=12,
            max_drawdown=78.9,
        )
    )
    fake_trial = SimpleNamespace(
        trial_id=0,
        params={"C": 1.0},
        sharpe_ratio=1.23,
        net_pnl=456.0,
        num_trades=12,
        max_drawdown=78.9,
        success=True,
        error=None,
    )

    def _fake_grid(base_config, search_space, *, metric, keep_trials):
        assert search_space["C"] == [0.1, 1.0]
        return base_config, fake_best_result, [fake_trial]

    monkeypatch.setattr(_backtest_mod, "run_grid_search", _fake_grid)

    submit = client.post(
        "/api/backtest/parameter-search/jobs",
        json={
            "data_path": "data/snapshots.parquet",
            "search_space": {"C": [0.1, 1.0]},
            "method": "grid",
            "metric": "sharpe_ratio",
            "model_name": "grid_model",
            "pipeline_overrides": {"train_ratio": 0.6, "val_ratio": 0.2, "test_ratio": 0.2},
        },
    )
    assert submit.status_code == 200
    job = submit.json()
    assert job["status"] == "completed"
    assert job["num_succeeded"] == 1
    assert job["best_sharpe"] == pytest.approx(1.23)
    assert "result" in job and "trials" in job["result"]

    listing = client.get("/api/backtest/parameter-search/jobs")
    assert listing.status_code == 200
    jobs = listing.json()["jobs"]
    assert len(jobs) == 1
    assert jobs[0]["id"] == job["id"]

    detail = client.get(f"/api/backtest/parameter-search/jobs/{job['id']}")
    assert detail.status_code == 200
    assert detail.json()["id"] == job["id"]


def test_parameter_search_jobs_alias_and_invalid_param(client: TestClient) -> None:
    """ML alias works; unsupported search parameter returns 400."""
    r_alias = client.get("/api/ml/backtest/parameter-search/jobs")
    assert r_alias.status_code == 200
    assert r_alias.json() == {"jobs": []}

    bad = client.post(
        "/api/backtest/parameter-search/jobs",
        json={
            "data_path": "data/snapshots.parquet",
            "search_space": {"not_allowed": [1, 2]},
            "method": "grid",
        },
    )
    assert bad.status_code == 400


def test_model_compare_roc_auc(client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """GET /api/models/compare ranks models by roc_auc when roc_report artifacts exist."""
    monkeypatch.setenv("MENTAT_MODELS_DIR", str(tmp_path))
    (tmp_path / "m1.onnx").write_bytes(b"\x00")
    (tmp_path / "m1_feature_config.json").write_text("{}")
    (tmp_path / "m1_roc_report.json").write_text('{"roc_auc": 0.71, "roc_curve": {"fpr": [0.0, 1.0], "tpr": [0.0, 1.0], "thresholds": [1.0, 0.0]}}')
    (tmp_path / "m2.onnx").write_bytes(b"\x00")
    (tmp_path / "m2_feature_config.json").write_text("{}")
    (tmp_path / "m2_roc_report.json").write_text('{"roc_auc": 0.89, "roc_curve": {"fpr": [0.0, 1.0], "tpr": [0.0, 1.0], "thresholds": [1.0, 0.0]}}')

    r = client.get("/api/models/compare")
    assert r.status_code == 200
    data = r.json()
    assert data["metric"] == "roc_auc"
    assert data["best_model_id"] == "m2"
    assert data["ranked_model_ids"][0] == "m2"
    assert data["models"][0]["id"] == "m2"
    assert data["models"][0]["roc_auc"] == pytest.approx(0.89)

    r_alias = client.get("/api/ml/models/compare?model_ids=m1,m2&include_curves=true")
    assert r_alias.status_code == 200
    data_alias = r_alias.json()
    assert len(data_alias["models"]) == 2
    assert "roc_curve" in data_alias["models"][0]


def test_upload_model(
    client: TestClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """POST /api/models/upload with valid ZIP extracts to models dir and returns name + status."""
    from mentat.export import export_sklearn_to_onnx
    from mentat.features import export_feature_config, feature_names
    import numpy as np
    from sklearn.linear_model import LogisticRegression

    monkeypatch.setenv("MENTAT_MODELS_DIR", str(tmp_path))
    # Build minimal valid bundle in a temp dir
    bundle_dir = tmp_path / "bundle_src"
    bundle_dir.mkdir()
    n_features = len(feature_names())
    clf = LogisticRegression()
    X = np.random.randn(20, n_features).astype(np.float32)
    y = np.array([1, -1] * 10)
    clf.fit(X, y)
    export_sklearn_to_onnx(clf, num_features=n_features, path=bundle_dir / "up_model.onnx")
    export_feature_config(bundle_dir / "up_model_feature_config.json")
    (bundle_dir / "up_model_short_doc.md").write_text("# Short doc\n")

    zip_path = tmp_path / "bundle.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in bundle_dir.iterdir():
            zf.write(f, f.name)

    with open(zip_path, "rb") as f:
        r = client.post("/api/models/upload", files={"bundle": ("bundle.zip", f, "application/zip")})
    assert r.status_code == 200
    data = r.json()
    assert data["name"] == "up_model"
    assert data["status"] == "uploaded"
    assert (tmp_path / "up_model.onnx").is_file()
    assert (tmp_path / "up_model_feature_config.json").is_file()
    assert (tmp_path / "up_model_short_doc.md").is_file()

    r2 = client.get("/api/models")
    assert r2.status_code == 200
    names = [m["name"] for m in r2.json()]
    assert "up_model" in names


def test_upload_model_400_not_zip(client: TestClient) -> None:
    """POST /api/models/upload with non-ZIP returns 400."""
    r = client.post("/api/models/upload", files={"bundle": ("x.txt", b"hello", "text/plain")})
    assert r.status_code == 400


def test_upload_model_413_over_max_size(
    client: TestClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """POST /api/models/upload with body larger than MENTAT_MAX_UPLOAD_BYTES returns 413."""
    from mentat.export import export_sklearn_to_onnx
    from mentat.features import export_feature_config, feature_names
    import numpy as np
    from sklearn.linear_model import LogisticRegression

    monkeypatch.setenv("MENTAT_MODELS_DIR", str(tmp_path))
    monkeypatch.setenv("MENTAT_MAX_UPLOAD_BYTES", "100")
    bundle_dir = tmp_path / "bundle_src"
    bundle_dir.mkdir()
    n_features = len(feature_names())
    clf = LogisticRegression()
    X = np.random.randn(20, n_features).astype(np.float32)
    y = np.array([1, -1] * 10)
    clf.fit(X, y)
    export_sklearn_to_onnx(clf, num_features=n_features, path=bundle_dir / "up_model.onnx")
    export_feature_config(bundle_dir / "up_model_feature_config.json")
    (bundle_dir / "up_model_short_doc.md").write_text("# Short doc\n")
    zip_path = tmp_path / "bundle.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in bundle_dir.iterdir():
            zf.write(f, f.name)
    with open(zip_path, "rb") as f:
        r = client.post("/api/models/upload", files={"bundle": ("bundle.zip", f, "application/zip")})
    assert r.status_code == 413
    assert "max size" in r.json().get("detail", "").lower()


def test_upload_ml_models_alias(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """POST /api/ml/models accepts same ZIP as /api/models/upload and returns name + status."""
    from mentat.export import export_sklearn_to_onnx
    from mentat.features import export_feature_config, feature_names
    import numpy as np
    from sklearn.linear_model import LogisticRegression

    monkeypatch.setenv("MENTAT_MODELS_DIR", str(tmp_path))
    bundle_dir = tmp_path / "ml_bundle_src"
    bundle_dir.mkdir()
    n_features = len(feature_names())
    clf = LogisticRegression()
    X = np.random.randn(20, n_features).astype(np.float32)
    y = np.array([1, -1] * 10)
    clf.fit(X, y)
    export_sklearn_to_onnx(clf, num_features=n_features, path=bundle_dir / "ml_model.onnx")
    export_feature_config(bundle_dir / "ml_model_feature_config.json")
    (bundle_dir / "ml_model_short_doc.md").write_text("# Short doc\n")
    zip_path = tmp_path / "ml_bundle.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in bundle_dir.iterdir():
            zf.write(f, f.name)
    with open(zip_path, "rb") as f:
        r = client.post("/api/ml/models", files={"bundle": ("bundle.zip", f, "application/zip")})
    assert r.status_code == 200
    assert r.json()["name"] == "ml_model"
    assert r.json()["status"] == "uploaded"
    assert (tmp_path / "ml_model.onnx").is_file()


def test_get_contract(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """GET /api/models/{name}/contract returns feature_names, features (name, type, optional normalization/expected_range)."""
    monkeypatch.setenv("MENTAT_MODELS_DIR", str(tmp_path))
    (tmp_path / "c.onnx").write_bytes(b"\x00")
    (tmp_path / "c_feature_config.json").write_text(
        '{"feature_names": ["imbalance", "spread_pct"], "window_length": 1, "normalization": {"imbalance": {"mean": 0, "std": 0.5}}}'
    )
    (tmp_path / "c_feature_stats.json").write_text(
        '{"imbalance": {"mean": 0, "std": 0.5, "q25": -0.2, "q75": 0.2}, "spread_pct": {"mean": 0.01, "std": 0.02}}'
    )
    r = client.get("/api/models/c/contract")
    assert r.status_code == 200
    data = r.json()
    assert data["feature_names"] == ["imbalance", "spread_pct"]
    assert data["window_length"] == 1
    assert len(data["features"]) == 2
    assert data["features"][0]["name"] == "imbalance"
    assert data["features"][0]["type"] == "float"
    assert data["features"][0].get("normalization") == {"mean": 0, "std": 0.5}
    assert "expected_range" in data["features"][0]
    assert data["features"][1]["name"] == "spread_pct"
    r404 = client.get("/api/models/nonexistent/contract")
    assert r404.status_code == 404


def test_get_ml_model_contract_alias(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """GET /api/ml/models/{id}/contract returns same shape as /api/models/{name}/contract."""
    monkeypatch.setenv("MENTAT_MODELS_DIR", str(tmp_path))
    (tmp_path / "d.onnx").write_bytes(b"\x00")
    (tmp_path / "d_feature_config.json").write_text('{"feature_names": ["x"], "window_length": 1}')
    r = client.get("/api/ml/models/d/contract")
    assert r.status_code == 200
    assert r.json()["feature_names"] == ["x"]
    assert r.json()["features"][0]["name"] == "x"
    assert r.json()["features"][0]["type"] == "float"


def test_ml_models_list_and_get(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """GET /api/ml/models and GET /api/ml/models/{id} are aliases for list and single model."""
    monkeypatch.setenv("MENTAT_MODELS_DIR", str(tmp_path))
    (tmp_path / "ml_a.onnx").write_bytes(b"\x00")
    (tmp_path / "ml_a_feature_config.json").write_text("{}")
    r_list = client.get("/api/ml/models")
    assert r_list.status_code == 200
    data = r_list.json()
    assert isinstance(data, list)
    assert any(m["name"] == "ml_a" for m in data)
    r_one = client.get("/api/ml/models/ml_a")
    assert r_one.status_code == 200
    assert r_one.json()["name"] == "ml_a"
    assert r_one.json()["onnx"] == "ml_a.onnx"
    r404 = client.get("/api/ml/models/nonexistent")
    assert r404.status_code == 404


def test_ml_models_feature_stats_and_drift(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """GET /api/ml/models/{id}/feature_stats and POST /api/ml/models/{id}/drift are aliases."""
    monkeypatch.setenv("MENTAT_MODELS_DIR", str(tmp_path))
    (tmp_path / "fs.onnx").write_bytes(b"\x00")
    (tmp_path / "fs_feature_stats.json").write_text('{"a": {"mean": 0, "std": 1}}')
    r = client.get("/api/ml/models/fs/feature_stats")
    assert r.status_code == 200
    assert r.json()["a"]["mean"] == 0
    r_drift = client.post("/api/ml/models/fs/drift", json={"feature_stats": {"a": {"mean": 0.1, "std": 1.0}}})
    assert r_drift.status_code == 200
    assert "overall_drift_score" in r_drift.json()
    assert "per_feature" in r_drift.json()


def test_get_feature_stats(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """GET /api/models/{name}/feature_stats returns stored stats; 404 when missing."""
    monkeypatch.setenv("MENTAT_MODELS_DIR", str(tmp_path))
    (tmp_path / "m.onnx").write_bytes(b"\x00")
    (tmp_path / "m_feature_stats.json").write_text('{"imbalance": {"mean": 0.1, "std": 0.5}, "spread_pct": {"mean": 0.02, "std": 0.01}}')
    r = client.get("/api/models/m/feature_stats")
    assert r.status_code == 200
    assert r.json()["imbalance"]["mean"] == 0.1
    assert r.json()["spread_pct"]["std"] == 0.01
    r404 = client.get("/api/models/nonexistent/feature_stats")
    assert r404.status_code == 404


def test_post_drift(
    client: TestClient, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """POST /api/models/{name}/drift compares current stats to baseline; returns per_feature and overall_drift_score."""
    monkeypatch.setenv("MENTAT_MODELS_DIR", str(tmp_path))
    (tmp_path / "m.onnx").write_bytes(b"\x00")
    baseline = {"imbalance": {"mean": 0.0, "std": 1.0}, "spread_pct": {"mean": 0.0, "std": 0.5}}
    (tmp_path / "m_feature_stats.json").write_text('{"imbalance": {"mean": 0.0, "std": 1.0}, "spread_pct": {"mean": 0.0, "std": 0.5}}')
    current = {"imbalance": {"mean": 0.5, "std": 1.0}, "spread_pct": {"mean": 0.0, "std": 0.6}}
    r = client.post("/api/models/m/drift", json={"feature_stats": current})
    assert r.status_code == 200
    data = r.json()
    assert "per_feature" in data
    assert "overall_drift_score" in data
    assert data["per_feature"]["imbalance"]["mean_diff"] == 0.5
    assert data["features"] == ["imbalance", "spread_pct"]
    r404 = client.post("/api/models/nonexistent/drift", json={"feature_stats": current})
    assert r404.status_code == 404
