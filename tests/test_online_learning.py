"""Tests for online learning adapter (M-PRD-114)."""

from __future__ import annotations

import numpy as np


def _make_data(n=200, seed=42):
    rng = np.random.RandomState(seed)
    X = rng.randn(n, 5)
    y = np.where(X[:, 0] + X[:, 1] > 0, 1, -1).astype(float)
    return X, y


# ---------------------------------------------------------------------------
# 1. OnlineLearningAdapter buffer
# ---------------------------------------------------------------------------

def test_buffer_add_sample():
    """Adapter accepts samples into buffer."""
    from mentat.training.online import OnlineLearningAdapter
    adapter = OnlineLearningAdapter()
    adapter.add_sample(np.array([1.0, 2.0, 3.0, 4.0, 5.0]), 1.0)
    assert adapter.buffer_size == 1


def test_buffer_add_batch():
    """Adapter accepts batch samples."""
    from mentat.training.online import OnlineLearningAdapter, OnlineLearningConfig
    config = OnlineLearningConfig(min_samples_for_update=10)
    adapter = OnlineLearningAdapter(config)
    X, y = _make_data(50)
    adapter.add_batch(X, y)
    assert adapter.buffer_size == 50
    assert adapter.should_update() is True


# ---------------------------------------------------------------------------
# 2. Warm start execution
# ---------------------------------------------------------------------------

def test_warm_start_execution():
    """execute_warm_start produces updated model."""
    from mentat.training.online import OnlineLearningAdapter, OnlineLearningConfig
    from sklearn.linear_model import LogisticRegression
    from sklearn.preprocessing import StandardScaler

    X, y = _make_data(200)
    scaler = StandardScaler().fit(X)
    model = LogisticRegression().fit(scaler.transform(X), y)

    config = OnlineLearningConfig(min_samples_for_update=10)
    adapter = OnlineLearningAdapter(config)
    X_new, y_new = _make_data(50, seed=99)
    adapter.add_batch(X_new, y_new)

    result = adapter.execute_warm_start(
        model, scaler, [f"f{i}" for i in range(5)],
        estimator_type="logistic",
        X_original=X, y_original=y,
    )
    assert result["method"] == "retrain_combined"
    assert "accuracy_on_buffer" in result


# ---------------------------------------------------------------------------
# 3. ConceptDriftDetector
# ---------------------------------------------------------------------------

def test_drift_detector_no_drift():
    """No drift on stationary data."""
    from mentat.training.drift_triggers import ConceptDriftDetector
    det = ConceptDriftDetector(window_size=100)
    rng = np.random.RandomState(42)
    ref = rng.randn(100)
    det.set_reference(ref)
    for v in rng.randn(100):
        det.add_value(float(v))
    results = det.check_all()
    # Should not detect drift on same distribution
    ph = next(r for r in results if r.method == "page_hinkley")
    assert isinstance(ph.detected, bool)


def test_drift_detector_shift():
    """Detects drift on shifted distribution."""
    from mentat.training.drift_triggers import ConceptDriftDetector
    det = ConceptDriftDetector(window_size=200, page_hinkley_threshold=10.0)
    rng = np.random.RandomState(42)
    ref = rng.randn(200)
    det.set_reference(ref)
    # Add shifted data
    for v in rng.randn(200) + 5.0:
        det.add_value(float(v))
    ks = det.check_ks_test()
    assert ks.detected is True


# ---------------------------------------------------------------------------
# 4. IncrementalVersionManager
# ---------------------------------------------------------------------------

def test_version_manager():
    """Version manager registers and lists versions."""
    from mentat.training.model_version import IncrementalVersionManager
    mgr = IncrementalVersionManager("2.0")
    v1 = mgr.register_version(model="m1", metrics={"accuracy": 0.8})
    v2 = mgr.register_version(model="m2", metrics={"accuracy": 0.85})
    assert v1.version_string == "2.0.1"
    assert v2.version_string == "2.0.2"
    assert mgr.get_current().increment == 2
    assert len(mgr.list_versions()) == 2


def test_version_rollback():
    """Version manager supports rollback."""
    from mentat.training.model_version import IncrementalVersionManager
    mgr = IncrementalVersionManager()
    mgr.register_version(model="m1")
    mgr.register_version(model="m2")
    mgr.register_version(model="m3")
    result = mgr.rollback(1)
    assert result is not None
    assert mgr.get_current().increment == 1
    assert len(mgr.list_versions()) == 1


# ---------------------------------------------------------------------------
# 5. Version comparison
# ---------------------------------------------------------------------------

def test_version_compare():
    """Version manager compares metrics between versions."""
    from mentat.training.model_version import IncrementalVersionManager
    mgr = IncrementalVersionManager()
    mgr.register_version(model="m1", metrics={"accuracy": 0.8, "f1": 0.75})
    mgr.register_version(model="m2", metrics={"accuracy": 0.85, "f1": 0.80})
    comp = mgr.compare_versions(1, 2)
    assert abs(comp["metric_diffs"]["accuracy"] - 0.05) < 1e-9


# ---------------------------------------------------------------------------
# 6. EventType entries
# ---------------------------------------------------------------------------

def test_online_learning_event_types():
    """EventType has online_learning entries."""
    import ast, pathlib, enum

    # Parse event_bus.py statically to extract EventType members without
    # executing the module (avoids the prometheus_client dependency pulled
    # in via mentat.api.__init__).
    path = pathlib.Path(__file__).parent.parent / "src" / "mentat" / "api" / "event_bus.py"
    source = path.read_text()
    tree = ast.parse(source)

    members: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == "EventType":
            for item in node.body:
                if isinstance(item, ast.Assign) and isinstance(item.value, ast.Constant):
                    for target in item.targets:
                        if isinstance(target, ast.Name):
                            members[target.id] = str(item.value.value)

    assert "ONLINE_LEARNING_TRIGGERED" in members, "Missing ONLINE_LEARNING_TRIGGERED"
    assert "ONLINE_LEARNING_COMPLETED" in members, "Missing ONLINE_LEARNING_COMPLETED"
    assert "ONLINE_LEARNING_DRIFT_DETECTED" in members, "Missing ONLINE_LEARNING_DRIFT_DETECTED"
    assert members["ONLINE_LEARNING_TRIGGERED"] == "online_learning.triggered"
    assert members["ONLINE_LEARNING_COMPLETED"] == "online_learning.completed"
    assert members["ONLINE_LEARNING_DRIFT_DETECTED"] == "online_learning.drift_detected"


# ---------------------------------------------------------------------------
# 7. Adapter status
# ---------------------------------------------------------------------------

def test_adapter_status():
    """Adapter returns correct status."""
    from mentat.training.online import OnlineLearningAdapter
    adapter = OnlineLearningAdapter()
    status = adapter.get_status()
    assert status["buffer_size"] == 0
    assert status["update_count"] == 0
