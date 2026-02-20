# API tests: health, list models, backtest.

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from mentat.api import app


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def test_health(client: TestClient) -> None:
    """GET /api/health returns 200 and version."""
    r = client.get("/api/health")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "ok"
    assert "version" in data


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
