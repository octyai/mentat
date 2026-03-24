# Integration tests validating endpoint response shapes for the Mentat API.
#
# Each test targets a specific endpoint and asserts that the response body
# contains the expected top-level keys (and, where relevant, that values have
# the expected types). Tests do not assert on exact values so they remain
# stable across data changes.

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import sys
from mentat.api.app import app

# Get the actual module object (not the FastAPI 'app' instance).
_app_module = sys.modules["mentat.api.app"]
import mentat.api.singletons as _singletons


# ---------------------------------------------------------------------------
# Shared fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture(autouse=True)
def _isolate_retraining_queue() -> None:
    """Isolate the retraining queue singleton for each test.

    Injects a stateful in-memory _FakeQueue so no live PostgreSQL is needed.
    The fake implements the exact interface the /api/retraining/* endpoints use:
      submit(RetrainingRequest) -> str
      list_requests(status, model_id, limit) -> list[dict]
    """
    from unittest.mock import MagicMock

    from mentat.db.config import reset_config
    from mentat.db.factory import reset_backend

    # Tear down any prior singleton.
    if hasattr(_singletons._get_retraining_queue, "_instance"):
        try:
            _singletons._get_retraining_queue._instance.close()
        except Exception:
            pass
        delattr(_singletons._get_retraining_queue, "_instance")

    _store: list[dict] = []

    class _FakeQueue:
        """In-memory RetrainingQueue substitute for API shape tests."""

        _backend = MagicMock()
        _backend.dialect = "postgresql"

        def submit(self, request: object) -> str:
            """Accept a RetrainingRequest and store its dict representation."""
            d = request.to_dict()  # type: ignore[attr-defined]
            _store.append(d)
            return d["request_id"]

        def list_requests(
            self,
            status: str | None = None,
            model_id: str | None = None,
            limit: int = 50,
        ) -> list[dict]:
            rows = list(_store)
            if status:
                rows = [r for r in rows if r.get("status") == status]
            if model_id:
                rows = [r for r in rows if r.get("model_id") == model_id]
            return rows[:limit]

        def close(self) -> None:
            pass

    _singletons._get_retraining_queue._instance = _FakeQueue()  # type: ignore[attr-defined]

    yield

    if hasattr(_singletons._get_retraining_queue, "_instance"):
        try:
            _singletons._get_retraining_queue._instance.close()
        except Exception:
            pass
        delattr(_singletons._get_retraining_queue, "_instance")
    reset_config()
    reset_backend()


@pytest.fixture(autouse=True)
def _isolate_governance_service() -> None:
    """Reset the governance singleton before and after each test."""
    from mentat.governance.service import reset_governance_service
    reset_governance_service()
    yield
    reset_governance_service()


@pytest.fixture()
def governance_client() -> TestClient:
    """TestClient with a fresh in-memory governance service pre-initialised."""
    from unittest.mock import MagicMock

    from mentat.governance.db import GovernanceDB
    from mentat.governance.service import init_governance_service, reset_governance_service

    # Build a mock backend that satisfies GovernanceDB's constructor.
    mock_backend = MagicMock()
    mock_backend.dialect = "postgresql"
    mock_backend.is_closed = False
    mock_backend.execute_script = MagicMock()
    mock_backend.fetch_all = MagicMock(return_value=[])
    mock_backend.fetch_one = MagicMock(return_value=None)
    mock_backend.execute = MagicMock(return_value=0)

    reset_governance_service()
    db = GovernanceDB(mock_backend)
    init_governance_service(db)
    return TestClient(app, raise_server_exceptions=False)


# ---------------------------------------------------------------------------
# 1. Health
# ---------------------------------------------------------------------------


def test_health_response_shape(client: TestClient) -> None:
    """GET /api/health returns the expected top-level keys."""
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.json()
    assert "status" in data
    assert "version" in data
    assert "models_dir" in data
    assert "models_dir_accessible" in data
    assert isinstance(data["status"], str)
    assert isinstance(data["version"], str)
    assert isinstance(data["models_dir"], str)
    assert isinstance(data["models_dir_accessible"], bool)


# ---------------------------------------------------------------------------
# 2. Event types
# ---------------------------------------------------------------------------


def test_events_types_response_shape(client: TestClient) -> None:
    """GET /api/events/types returns a list of event type strings with at least 10 entries."""
    resp = client.get("/api/events/types")
    assert resp.status_code == 200
    data = resp.json()
    assert "event_types" in data
    types = data["event_types"]
    assert isinstance(types, list)
    assert len(types) >= 10, f"Expected at least 10 event types, got {len(types)}: {types}"
    for t in types:
        assert isinstance(t, str), f"Event type entry is not a string: {t!r}"


# ---------------------------------------------------------------------------
# 3. Retraining — create
# ---------------------------------------------------------------------------


def test_retraining_create_response_shape(client: TestClient) -> None:
    """POST /api/retraining/requests returns the expected retraining request fields."""
    payload = {"model_id": "test_model", "reason": "manual"}
    resp = client.post("/api/retraining/requests", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert "request_id" in data, f"Missing 'request_id' in {data}"
    assert "model_id" in data, f"Missing 'model_id' in {data}"
    assert "status" in data, f"Missing 'status' in {data}"
    assert "reason" in data, f"Missing 'reason' in {data}"
    assert "priority" in data, f"Missing 'priority' in {data}"
    assert "created_at" in data, f"Missing 'created_at' in {data}"
    # Verify the values match what was submitted
    assert data["model_id"] == "test_model"
    assert data["reason"] == "manual"
    assert isinstance(data["request_id"], str)
    assert isinstance(data["status"], str)
    assert isinstance(data["created_at"], str)


# ---------------------------------------------------------------------------
# 4. Retraining — list
# ---------------------------------------------------------------------------


def test_retraining_list_response_shape(client: TestClient) -> None:
    """GET /api/retraining/requests returns a list (empty initially, non-empty after creation)."""
    # Empty list before any requests
    resp = client.get("/api/retraining/requests")
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)

    # Create a request then verify it appears in the list
    client.post("/api/retraining/requests", json={"model_id": "list_model", "reason": "manual"})
    resp2 = client.get("/api/retraining/requests")
    assert resp2.status_code == 200
    items = resp2.json()
    assert isinstance(items, list)
    assert len(items) == 1
    assert "request_id" in items[0]
    assert "model_id" in items[0]


# ---------------------------------------------------------------------------
# 5. Governance — model cards list
# ---------------------------------------------------------------------------


def test_governance_model_cards_list_shape(governance_client: TestClient) -> None:
    """GET /api/governance/model-cards returns a dict with 'cards' list and 'count' int."""
    resp = governance_client.get("/api/governance/model-cards")
    assert resp.status_code == 200
    data = resp.json()
    assert "cards" in data, f"Missing 'cards' key in {data}"
    assert "count" in data, f"Missing 'count' key in {data}"
    assert isinstance(data["cards"], list)
    assert isinstance(data["count"], int)
    assert data["count"] == len(data["cards"])


# ---------------------------------------------------------------------------
# 6. Governance — audit log
# ---------------------------------------------------------------------------


def test_governance_audit_log_shape(governance_client: TestClient) -> None:
    """GET /api/governance/audit-log returns a dict with 'entries' list and 'count' int."""
    resp = governance_client.get("/api/governance/audit-log")
    assert resp.status_code == 200
    data = resp.json()
    assert "entries" in data, f"Missing 'entries' key in {data}"
    assert "count" in data, f"Missing 'count' key in {data}"
    assert isinstance(data["entries"], list)
    assert isinstance(data["count"], int)
    assert data["count"] == len(data["entries"])


# ---------------------------------------------------------------------------
# 7. Discovery
# ---------------------------------------------------------------------------


def test_discovery_response_shape(client: TestClient) -> None:
    """GET /api returns service name, version, and a links map."""
    resp = client.get("/api")
    assert resp.status_code == 200
    data = resp.json()
    assert "service" in data, f"Missing 'service' in {data}"
    assert "version" in data, f"Missing 'version' in {data}"
    assert "links" in data, f"Missing 'links' in {data}"
    assert isinstance(data["service"], str)
    assert isinstance(data["version"], str)
    assert isinstance(data["links"], dict)
    # Spot-check a handful of known link keys
    links = data["links"]
    assert "health" in links
    assert "retraining_requests" in links
    assert "governance_audit_log" in links
    assert "events_types" in links


# ---------------------------------------------------------------------------
# 8. Metrics
# ---------------------------------------------------------------------------


def test_metrics_response_shape(client: TestClient) -> None:
    """GET /api/metrics returns uptime_seconds (float) and requests_total (int)."""
    # Issue a request first so request counters are non-trivially populated.
    client.get("/api/health")
    resp = client.get("/api/metrics")
    assert resp.status_code == 200
    data = resp.json()
    assert "uptime_seconds" in data, f"Missing 'uptime_seconds' in {data}"
    assert "requests_total" in data, f"Missing 'requests_total' in {data}"
    assert isinstance(data["uptime_seconds"], (int, float))
    assert isinstance(data["requests_total"], int)
    assert data["uptime_seconds"] >= 0
    assert data["requests_total"] >= 0


# ---------------------------------------------------------------------------
# Phase 18C: Features latest endpoint
# ---------------------------------------------------------------------------


def test_features_latest_response_shape(client: TestClient) -> None:
    """GET /api/features/latest/{entity_id} returns entity_id, features, and source."""
    resp = client.get("/api/features/latest/polymarket")
    assert resp.status_code == 200
    data = resp.json()
    assert "entity_id" in data
    assert data["entity_id"] == "polymarket"
    assert "features" in data
    assert "source" in data
    assert isinstance(data["source"], str)


def test_features_latest_unknown_entity(client: TestClient) -> None:
    """Unknown entity returns valid response with null/empty features."""
    resp = client.get("/api/features/latest/nonexistent_venue")
    assert resp.status_code == 200
    data = resp.json()
    assert data["entity_id"] == "nonexistent_venue"
