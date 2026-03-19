"""Tests for Phase D: Research module integration wiring.

Covers:
- Event bus event types for research module
- Prometheus metrics for research module
- API endpoints for listing/running analyses and indexers
- Scheduler research backfill job registration
"""

import importlib
import time
from unittest.mock import MagicMock, patch

import pytest

_has_duckdb = importlib.util.find_spec("duckdb") is not None
_skip_no_duckdb = pytest.mark.skipif(not _has_duckdb, reason="research extra not installed")


class TestResearchEventTypes:
    """Verify research event types are registered in the event bus."""

    def test_research_event_types_exist(self):
        from mentat.api.event_bus import EventType

        assert EventType.RESEARCH_INDEXER_COMPLETED == "research.indexer.completed"
        assert EventType.RESEARCH_INDEXER_FAILED == "research.indexer.failed"
        assert EventType.RESEARCH_ANALYSIS_COMPLETED == "research.analysis.completed"
        assert EventType.RESEARCH_ANALYSIS_FAILED == "research.analysis.failed"

    def test_research_events_publishable(self):
        from mentat.api.event_bus import EventBus, EventType

        bus = EventBus(history_size=100)
        event = bus.publish(EventType.RESEARCH_ANALYSIS_COMPLETED, {
            "analysis_name": "test_analysis",
            "duration_seconds": 1.5,
            "rows": 100,
        })
        assert event.event_type == EventType.RESEARCH_ANALYSIS_COMPLETED
        assert event.payload["analysis_name"] == "test_analysis"

    def test_research_events_subscribable(self):
        from mentat.api.event_bus import EventBus, EventType

        bus = EventBus(history_size=100)
        sub = bus.subscribe(filter_types={
            EventType.RESEARCH_ANALYSIS_COMPLETED,
            EventType.RESEARCH_INDEXER_COMPLETED,
        })

        bus.publish(EventType.RESEARCH_ANALYSIS_COMPLETED, {"name": "test"})
        bus.publish(EventType.TRADE_INGESTED, {"ignored": True})  # Should be filtered
        bus.publish(EventType.RESEARCH_INDEXER_COMPLETED, {"name": "idx"})

        e1 = sub.get(timeout=1.0)
        e2 = sub.get(timeout=1.0)
        e3 = sub.get(timeout=0.1)  # Should be None (filtered)

        assert e1 is not None
        assert e1.event_type == EventType.RESEARCH_ANALYSIS_COMPLETED
        assert e2 is not None
        assert e2.event_type == EventType.RESEARCH_INDEXER_COMPLETED
        assert e3 is None

        bus.unsubscribe(sub)


class TestResearchPrometheusMetrics:
    """Verify research Prometheus metrics are registered."""

    def test_analysis_duration_metric(self):
        from mentat.api.prometheus import RESEARCH_ANALYSIS_DURATION
        RESEARCH_ANALYSIS_DURATION.labels(analysis_name="test").observe(1.5)

    def test_analysis_total_metric(self):
        from mentat.api.prometheus import RESEARCH_ANALYSIS_TOTAL
        RESEARCH_ANALYSIS_TOTAL.labels(analysis_name="test", status="ok").inc()

    def test_indexer_duration_metric(self):
        from mentat.api.prometheus import RESEARCH_INDEXER_DURATION
        RESEARCH_INDEXER_DURATION.labels(indexer_name="test").observe(2.0)

    def test_indexer_total_metric(self):
        from mentat.api.prometheus import RESEARCH_INDEXER_TOTAL
        RESEARCH_INDEXER_TOTAL.labels(indexer_name="test", status="ok").inc()

    def test_metrics_in_all(self):
        from mentat.api import prometheus
        assert "RESEARCH_ANALYSIS_DURATION" in prometheus.__all__
        assert "RESEARCH_ANALYSIS_TOTAL" in prometheus.__all__
        assert "RESEARCH_INDEXER_DURATION" in prometheus.__all__
        assert "RESEARCH_INDEXER_TOTAL" in prometheus.__all__


class TestResearchAPIEndpoints:
    """Test research API endpoints via FastAPI TestClient."""

    @pytest.fixture(autouse=True)
    def _reset_registries(self):
        """Reset research registries between tests."""
        import importlib
        app_mod = importlib.import_module("mentat.api.app")
        app_mod._research_registries_initialized = False
        yield
        app_mod._research_registries_initialized = False

    @pytest.fixture
    def client(self):
        from fastapi.testclient import TestClient
        from mentat.api.app import app
        return TestClient(app, raise_server_exceptions=False)

    @_skip_no_duckdb
    def test_list_analyses(self, client):
        resp = client.get("/api/research/analyses")
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)
        # Should find at least 22 analyses from Phase C
        assert len(data) >= 22
        names = {a["name"] for a in data}
        assert "maker_vs_taker_returns" in names
        assert "polymarket_win_rate_by_price" in names
        assert "win_rate_by_price_animated" in names

    def test_list_analyses_has_descriptions(self, client):
        resp = client.get("/api/research/analyses")
        assert resp.status_code == 200
        for item in resp.json():
            assert "name" in item
            assert "description" in item
            assert len(item["description"]) > 0

    def test_list_indexers(self, client):
        resp = client.get("/api/research/indexers")
        assert resp.status_code == 200
        data = resp.json()
        assert isinstance(data, list)
        # Returns empty list if research indexer deps (tenacity) not installed,
        # or populated list if they are
        for item in data:
            assert "name" in item
            assert "description" in item

    def test_run_analysis_not_found(self, client):
        resp = client.post("/api/research/analyses/nonexistent_xyz/run")
        assert resp.status_code == 404

    def test_run_indexer_not_found(self, client):
        resp = client.post("/api/research/indexers/nonexistent_xyz/run")
        assert resp.status_code == 404  # Either missing deps or unknown indexer

    def test_run_analysis_invalid_name(self, client):
        # Name with uppercase/spaces fails regex validation
        resp = client.post("/api/research/analyses/INVALID NAME/run")
        assert resp.status_code in (400, 422)

    def test_run_indexer_invalid_name(self, client):
        resp = client.post("/api/research/indexers/DROP TABLE/run")
        assert resp.status_code in (400, 422)

    def test_run_analysis_name_validation_good(self, client):
        # Valid names should pass validation (even if analysis doesn't exist / fails)
        resp = client.post("/api/research/analyses/maker_vs_taker_returns/run")
        # Will be 500 (no data) or 200 — NOT 400 (name is valid)
        assert resp.status_code != 400

    def test_run_analysis_mock_success(self, client):
        """Test successful analysis run with mocked analysis."""
        import pandas as pd
        from mentat.research.common.analysis import AnalysisOutput

        mock_output = AnalysisOutput(
            data=pd.DataFrame({"price": [10, 20], "value": [0.5, 0.6]}),
            metadata={"total_trades": 1000},
        )

        with patch("mentat.research.analysis.registry.get_analysis") as mock_get:
            mock_analysis = MagicMock()
            mock_analysis.run.return_value = mock_output
            mock_get.return_value = mock_analysis

            resp = client.post("/api/research/analyses/mock_test/run")
            assert resp.status_code == 200
            data = resp.json()
            assert data["analysis"] == "mock_test"
            assert data["status"] == "ok"
            assert data["rows"] == 2
            assert data["columns"] == ["price", "value"]
            assert data["metadata"]["total_trades"] == 1000
            assert "duration_seconds" in data

    def test_run_indexer_mock_success(self, client):
        """Test successful indexer run with mocked indexer."""
        # Patch at the app module level since it does a lazy import
        mock_registry_module = MagicMock()
        mock_indexer = MagicMock()
        mock_registry_module.get_indexer.return_value = mock_indexer

        with patch.dict("sys.modules", {
            "mentat.research.indexers.registry": mock_registry_module,
        }):
            resp = client.post("/api/research/indexers/mock_idx/run")
            assert resp.status_code == 200
            data = resp.json()
            assert data["indexer"] == "mock_idx"
            assert data["status"] == "ok"
            assert "duration_seconds" in data
            mock_indexer.run.assert_called_once()

    def test_run_analysis_mock_failure(self, client):
        """Test analysis failure returns 500 with error detail."""
        with patch("mentat.research.analysis.registry.get_analysis") as mock_get:
            mock_analysis = MagicMock()
            mock_analysis.run.side_effect = RuntimeError("No parquet files found")
            mock_get.return_value = mock_analysis

            resp = client.post("/api/research/analyses/failing_test/run")
            assert resp.status_code == 500
            assert "No parquet files found" in resp.json()["detail"]

    def test_run_analysis_emits_event(self, client):
        """Test that running an analysis emits an event bus event."""
        import pandas as pd
        from mentat.api.event_bus import EventType, init_event_bus, reset_event_bus

        reset_event_bus()
        bus = init_event_bus()
        sub = bus.subscribe(filter_types={EventType.RESEARCH_ANALYSIS_COMPLETED})

        mock_output = MagicMock()
        mock_output.data = pd.DataFrame({"x": [1]})
        mock_output.metadata = None
        mock_output.chart = None

        with patch("mentat.research.analysis.registry.get_analysis") as mock_get:
            mock_analysis = MagicMock()
            mock_analysis.run.return_value = mock_output
            mock_get.return_value = mock_analysis

            resp = client.post("/api/research/analyses/event_test/run")
            assert resp.status_code == 200

        event = sub.get(timeout=2.0)
        assert event is not None
        assert event.event_type == EventType.RESEARCH_ANALYSIS_COMPLETED
        assert event.payload["analysis_name"] == "event_test"
        assert event.payload["rows"] == 1

        bus.unsubscribe(sub)
        reset_event_bus()


class TestResearchSchedulerJob:
    """Verify research backfill job is registered in the scheduler."""

    def test_scheduler_has_research_backfill_job(self):
        from mentat.api.scheduler import create_default_scheduler
        scheduler = create_default_scheduler()
        status = scheduler.get_status()
        job_ids = {j["job_id"] for j in status["jobs"]}
        assert "research_backfill" in job_ids

    def test_research_backfill_disabled_by_default(self):
        from mentat.api.scheduler import create_default_scheduler
        scheduler = create_default_scheduler()
        status = scheduler.get_status()
        job = next(j for j in status["jobs"] if j["job_id"] == "research_backfill")
        assert job["enabled"] is False

    def test_research_backfill_configurable_interval(self):
        import os
        from mentat.api.scheduler import create_default_scheduler

        with patch.dict(os.environ, {"MENTAT_SCHED_RESEARCH_BACKFILL_SECONDS": "7200"}):
            scheduler = create_default_scheduler()
            status = scheduler.get_status()
            job = next(j for j in status["jobs"] if j["job_id"] == "research_backfill")
            assert job["interval_seconds"] == 7200

    def test_research_backfill_can_be_enabled(self):
        import os
        from mentat.api.scheduler import create_default_scheduler

        with patch.dict(os.environ, {"MENTAT_RESEARCH_BACKFILL_ENABLED": "1"}):
            scheduler = create_default_scheduler()
            status = scheduler.get_status()
            job = next(j for j in status["jobs"] if j["job_id"] == "research_backfill")
            assert job["enabled"] is True

    @_skip_no_duckdb
    def test_research_backfill_callback_noop_without_deps(self):
        """Backfill callback completes without making real API calls."""
        from unittest.mock import patch
        from mentat.api.scheduler import create_default_scheduler
        scheduler = create_default_scheduler()
        # Mock registry to prevent real network calls to Kalshi/Polymarket
        with patch("mentat.research.indexers.registry.INDEXER_REGISTRY", {}):
            result = scheduler.trigger_job("research_backfill")
        assert result is not None
        assert result["last_status"] == "ok"
