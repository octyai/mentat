"""Singleton factories, shared state, and utility helpers for the Mentat API.

Extracted from app.py to break circular imports and enable route module
decomposition.  All lazy-init factories use the ``hasattr(func, '_instance')``
pattern for singleton caching.
"""

from __future__ import annotations

import logging
import os
import re
import time
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import HTTPException, Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

from mentat.api.job_store import JobStore

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Utility helpers
# ---------------------------------------------------------------------------


def _version() -> str:
    try:
        from importlib.metadata import version

        return version("mentat")
    except Exception:
        return "0.1.0"


def _models_dir() -> Path:
    base = os.environ.get("MENTAT_MODELS_DIR", "models")
    return Path(base).resolve()


def _base_dir() -> Path | None:
    raw = os.environ.get("MENTAT_BASE_DIR")
    if not raw:
        return None
    return Path(raw).resolve()


def _artifacts_dir() -> Path:
    """Resolve artifacts directory from env or default."""
    raw = os.environ.get("MENTAT_ARTIFACTS_DIR", "artifacts")
    return Path(raw).resolve()


def _db_error_status(exc: Exception) -> int:
    """Return HTTP status for a database exception.

    Returns 503 (Service Unavailable) for operational/transient PG errors
    (connection lost, I/O errors, pool exhaustion) so Crank's retry logic
    can distinguish them from application bugs (500).
    """
    try:
        import psycopg

        if isinstance(exc, psycopg.OperationalError):
            return 503
    except ImportError:
        pass
    err_str = str(exc).lower()
    if any(s in err_str for s in ("disk i/o error", "connection", "pool", "timeout")):
        return 503
    return 500


def _max_upload_bytes() -> int:
    """Max allowed upload body size (bytes). From MENTAT_MAX_UPLOAD_BYTES; default 50 MiB."""
    raw = os.environ.get("MENTAT_MAX_UPLOAD_BYTES", str(50 * 1024 * 1024))
    try:
        n = int(raw)
        return max(0, n) if n >= 0 else 50 * 1024 * 1024
    except ValueError:
        return 50 * 1024 * 1024


def _resolve_path(path_str: str, base: Path | None) -> Path:
    """Resolve path; if base is set, path must be under base (no escape)."""
    p = Path(path_str)
    if not p.is_absolute():
        p = (base or Path.cwd()) / p
    p = p.resolve()
    if base is not None:
        try:
            p.relative_to(base)
        except ValueError:
            raise HTTPException(
                status_code=400, detail=f"Path escapes base: {path_str}"
            )
    return p


_SAFE_NAME_RE = re.compile(r"^[a-zA-Z0-9_\-][a-zA-Z0-9_\-. ]{0,254}$")


def _validate_model_name(name: str) -> str:
    """Validate model_name to prevent path injection. Returns the name or raises 400."""
    if not _SAFE_NAME_RE.match(name):
        raise HTTPException(status_code=400, detail=f"Invalid model_name: {name!r}")
    return name


def _cors_origins() -> list[str]:
    raw = os.environ.get("MENTAT_CORS_ORIGINS", "http://localhost:3000")
    return [o.strip() for o in raw.split(",") if o.strip()]


def _now_iso8601() -> str:
    return (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


# ---------------------------------------------------------------------------
# RBAC (wire-ready for Crank Control Settings)
# ---------------------------------------------------------------------------

_RBAC_ROLES: list[dict[str, str]] = [
    {
        "id": "viewer",
        "name": "Viewer",
        "description": "Read-only: models, backtest results, feature contract.",
    },
    {
        "id": "operator",
        "name": "Operator",
        "description": "Run backtests, upload models; no delete or settings.",
    },
    {
        "id": "admin",
        "name": "Admin",
        "description": "Full access: delete models, change settings.",
    },
]

_RBAC_ROLE_PERMISSIONS: dict[str, list[str]] = {
    "viewer": ["models:read", "backtest:read", "contract:read"],
    "operator": [
        "models:read",
        "models:write",
        "backtest:read",
        "backtest:run",
        "contract:read",
    ],
    "admin": [
        "models:read",
        "models:write",
        "models:delete",
        "backtest:read",
        "backtest:run",
        "contract:read",
        "settings:read",
        "settings:write",
    ],
}


def _rbac_default_user() -> str:
    """Default user id when no auth header is present."""
    return os.environ.get("MENTAT_RBAC_DEFAULT_USER", "default").strip() or "default"


def _rbac_default_roles() -> list[str]:
    """Default roles when no auth header is present (comma-separated env)."""
    raw = os.environ.get("MENTAT_RBAC_DEFAULT_ROLES", "viewer").strip()
    return [r.strip() for r in raw.split(",") if r.strip()] or ["viewer"]


def _rbac_current_principal(request: Request) -> dict[str, Any]:
    """Current principal from headers (X-User-Id, X-Roles) or env defaults."""
    user_id = (
        request.headers.get("X-User-Id", "").strip() or _rbac_default_user()
    )
    roles_header = request.headers.get("X-Roles", "").strip()
    roles = (
        [r.strip() for r in roles_header.split(",") if r.strip()]
        if roles_header
        else _rbac_default_roles()
    )
    permissions: list[str] = []
    seen: set[str] = set()
    for r in roles:
        for p in _RBAC_ROLE_PERMISSIONS.get(r, []):
            if p not in seen:
                seen.add(p)
                permissions.append(p)
    return {
        "user_id": user_id,
        "display_name": user_id,
        "roles": roles,
        "permissions": permissions,
    }


# ---------------------------------------------------------------------------
# In-memory metrics state
# ---------------------------------------------------------------------------

_metrics_start_time: float = time.monotonic()
_metrics_requests: defaultdict[str, int] = defaultdict(int)
_metrics_by_status: defaultdict[int, int] = defaultdict(int)
_metrics_latencies: list[float] = []
_MAX_LATENCIES = 10_000


class MetricsMiddleware(BaseHTTPMiddleware):
    """Record request path, status, and duration for GET /api/metrics."""

    async def dispatch(self, request: Request, call_next: Any) -> Response:
        start = time.monotonic()
        response = await call_next(request)
        path = request.url.path or "/"
        status = response.status_code
        duration = time.monotonic() - start
        _metrics_requests[path] += 1
        _metrics_by_status[status] += 1
        _metrics_latencies.append(duration)
        if len(_metrics_latencies) > _MAX_LATENCIES:
            _metrics_latencies.pop(0)
        return response


# ---------------------------------------------------------------------------
# Job stores (thread-safe with JSON persistence)
# ---------------------------------------------------------------------------

_backtest_store = JobStore(
    "backtest",
    max_jobs=1000,
    env_var="MENTAT_BACKTEST_JOBS_PATH",
    default_filename="backtest_jobs.json",
)
_param_search_store = JobStore(
    "parameter_search",
    max_jobs=500,
    env_var="MENTAT_PARAMETER_SEARCH_JOBS_PATH",
    default_filename="parameter_search_jobs.json",
)
_inference_store = JobStore(
    "inference",
    max_jobs=1000,
    env_var="MENTAT_INFERENCE_JOBS_PATH",
    default_filename="inference_jobs.json",
)
_ruin_store = JobStore(
    "ruin",
    max_jobs=500,
    env_var="MENTAT_RUIN_JOBS_PATH",
    default_filename="ruin_jobs.json",
)


# ---------------------------------------------------------------------------
# In-memory caches (mutable shared state)
# ---------------------------------------------------------------------------

_POLYMARKET_CACHE: dict[str, dict[str, Any]] = {}
_PORTFOLIO_CURRENT: dict[str, Any] | None = None
_MONITOR_CONFIGS: dict[str, dict[str, Any]] = {}
_CROSS_VENUE_PORTFOLIO: dict[str, Any] | None = None


# ---------------------------------------------------------------------------
# Backend management
# ---------------------------------------------------------------------------

_shared_backend_shutdown_registered = False


def _get_shared_backend() -> Any:
    """Return the global shared PostgreSQL backend.

    Requires DATABASE_URL to be set.
    """
    from mentat.db.factory import get_backend

    return get_backend()


def _ensure_shared_backend_shutdown() -> None:
    """Register close_backend on shutdown once, only in PostgreSQL mode."""
    global _shared_backend_shutdown_registered
    if _shared_backend_shutdown_registered:
        return
    _shared_backend_shutdown_registered = True
    from mentat.api.lifespan import register_shutdown
    from mentat.db.factory import close_backend

    register_shutdown(close_backend)


# ---------------------------------------------------------------------------
# Singleton factories
# ---------------------------------------------------------------------------


def _get_monitor_db() -> Any:
    """Lazy-init monitor DB singleton (backend handles thread safety)."""
    if not hasattr(_get_monitor_db, "_instance"):
        from mentat.polymarket.monitor_db import MonitorDB

        shared = _get_shared_backend()
        _get_monitor_db._instance = MonitorDB(shared)  # type: ignore[attr-defined]
        _ensure_shared_backend_shutdown()
    return _get_monitor_db._instance  # type: ignore[attr-defined]


def _get_reputation_engine() -> Any:
    """Lazy-init reputation engine singleton."""
    if not hasattr(_get_reputation_engine, "_instance"):
        from mentat.polymarket.reputation import ReputationEngine

        _get_reputation_engine._instance = ReputationEngine()  # type: ignore[attr-defined]
        try:
            db = _get_reputation_db()
            _get_reputation_engine._instance.load_from_db(db)
        except Exception:
            pass
    return _get_reputation_engine._instance  # type: ignore[attr-defined]


def _get_reputation_db() -> Any:
    """Lazy-init reputation DB singleton (backend handles thread safety)."""
    if not hasattr(_get_reputation_db, "_instance"):
        from mentat.polymarket.reputation_db import ReputationDB

        shared = _get_shared_backend()
        _get_reputation_db._instance = ReputationDB(shared)  # type: ignore[attr-defined]
        _ensure_shared_backend_shutdown()
    return _get_reputation_db._instance  # type: ignore[attr-defined]


def _get_strategy_registry() -> Any:
    """Get a StrategyRegistry scanning the artifacts directory."""
    from mentat.inference.registry import StrategyRegistry

    reg = StrategyRegistry(_artifacts_dir())
    reg.scan()
    return reg


def _get_execution_db() -> Any:
    """Lazy-init ExecutionDB singleton (backend handles thread safety)."""
    if not hasattr(_get_execution_db, "_instance"):
        from mentat.execution.db import ExecutionDB

        shared = _get_shared_backend()
        _get_execution_db._instance = ExecutionDB(shared)  # type: ignore[attr-defined]
        _ensure_shared_backend_shutdown()
    return _get_execution_db._instance  # type: ignore[attr-defined]


def _get_retraining_queue() -> Any:
    """Lazy-init RetrainingQueue singleton."""
    if not hasattr(_get_retraining_queue, "_instance"):
        from mentat.execution.retraining import RetrainingQueue

        shared = _get_shared_backend()
        _get_retraining_queue._instance = RetrainingQueue(shared)  # type: ignore[attr-defined]
        _ensure_shared_backend_shutdown()
    return _get_retraining_queue._instance  # type: ignore[attr-defined]


def _get_ab_registry() -> Any:
    """Lazy-init ABTestRegistry singleton."""
    if not hasattr(_get_ab_registry, "_instance"):
        base = os.environ.get("MENTAT_AB_TESTS_DIR", "ab_tests")
        from mentat.inference.ab_registry import ABTestRegistry

        _get_ab_registry._instance = ABTestRegistry(Path(base))  # type: ignore[attr-defined]
    return _get_ab_registry._instance  # type: ignore[attr-defined]


def _get_discovery_pipeline() -> Any:
    """Lazy-init discovery pipeline singleton."""
    if not hasattr(_get_discovery_pipeline, "_instance"):
        from mentat.polymarket.discovery import DiscoveryPipeline

        db = None
        try:
            from mentat.polymarket.discovery_db import DiscoveryDB

            shared = _get_shared_backend()
            db = DiscoveryDB(shared)
            _ensure_shared_backend_shutdown()
        except Exception:
            logger.warning("discovery DB unavailable, using in-memory only")
        _get_discovery_pipeline._instance = DiscoveryPipeline(db=db)  # type: ignore[attr-defined]
    return _get_discovery_pipeline._instance  # type: ignore[attr-defined]


def _get_migration_tracker() -> Any:
    """Lazy-init migration tracker singleton."""
    if not hasattr(_get_migration_tracker, "_instance"):
        from mentat.polymarket.migration_tracker import MigrationDB, MigrationTracker

        db = None
        try:
            shared = _get_shared_backend()
            db = MigrationDB(shared)
            _ensure_shared_backend_shutdown()
        except Exception:
            logger.warning("migration DB unavailable, scanning without persistence")
        _get_migration_tracker._instance = MigrationTracker(db=db)  # type: ignore[attr-defined]
    return _get_migration_tracker._instance  # type: ignore[attr-defined]


def _get_rebalancing_reactor() -> Any:
    """Lazy-init rebalancing reactor singleton."""
    if not hasattr(_get_rebalancing_reactor, "_instance"):
        from mentat.polymarket.rebalancing import RebalancingReactor

        shared = _get_shared_backend()
        _get_rebalancing_reactor._instance = RebalancingReactor(  # type: ignore[attr-defined]
            backend=shared,
        )
        _ensure_shared_backend_shutdown()
    return _get_rebalancing_reactor._instance  # type: ignore[attr-defined]


def _get_portfolio_tracker() -> Any:
    """Lazy-init portfolio tracker singleton."""
    if not hasattr(_get_portfolio_tracker, "_instance"):
        from mentat.polymarket.portfolio_tracker import PortfolioTracker

        shared = _get_shared_backend()
        _get_portfolio_tracker._instance = PortfolioTracker(  # type: ignore[attr-defined]
            backend=shared,
        )
        _ensure_shared_backend_shutdown()
    return _get_portfolio_tracker._instance  # type: ignore[attr-defined]


def _get_vol_forecast_service() -> Any:
    """Lazy-init VolTransitionService singleton."""
    if not hasattr(_get_vol_forecast_service, "_instance"):
        from mentat.forecasting.vol_transition_service import VolTransitionService

        ttl = int(os.environ.get("MENTAT_VOL_FORECAST_TTL", "3600"))
        _get_vol_forecast_service._instance = VolTransitionService(  # type: ignore[attr-defined]
            _artifacts_dir(),
            ttl_seconds=ttl,
        )
    return _get_vol_forecast_service._instance  # type: ignore[attr-defined]


def _get_retention_manager() -> Any:
    """Lazy-init RetentionManager singleton."""
    if not hasattr(_get_retention_manager, "_instance"):
        from mentat.api.retention import RetentionManager

        _get_retention_manager._instance = RetentionManager()  # type: ignore[attr-defined]
    return _get_retention_manager._instance  # type: ignore[attr-defined]


def _get_scheduler() -> Any:
    """Lazy-init MentatScheduler singleton."""
    if not hasattr(_get_scheduler, "_instance"):
        from mentat.api.lifespan import register_shutdown
        from mentat.api.scheduler import create_default_scheduler

        sched = create_default_scheduler()
        register_shutdown(sched.stop)
        _get_scheduler._instance = sched  # type: ignore[attr-defined]
    return _get_scheduler._instance  # type: ignore[attr-defined]


def _get_snapshot_aggregator() -> Any:
    """Lazy-init SnapshotAggregator singleton."""
    if not hasattr(_get_snapshot_aggregator, "_instance"):
        from mentat.execution.snapshot_aggregator import SnapshotAggregator

        _get_snapshot_aggregator._instance = SnapshotAggregator()  # type: ignore[attr-defined]
    return _get_snapshot_aggregator._instance  # type: ignore[attr-defined]


def _get_retrain_executor() -> Any:
    """Lazy-init RetrainExecutor singleton."""
    if not hasattr(_get_retrain_executor, "_instance"):
        from mentat.execution.retrain_executor import RetrainExecutor

        _get_retrain_executor._instance = RetrainExecutor()  # type: ignore[attr-defined]
    return _get_retrain_executor._instance  # type: ignore[attr-defined]


def _get_model_promoter() -> Any:
    """Lazy-init ModelPromoter singleton."""
    if not hasattr(_get_model_promoter, "_instance"):
        from mentat.execution.promoter import ModelPromoter

        _get_model_promoter._instance = ModelPromoter()  # type: ignore[attr-defined]
    return _get_model_promoter._instance  # type: ignore[attr-defined]


def _get_alerting_pipeline() -> Any:
    """Lazy-init singleton for alerting pipeline."""
    if not hasattr(_get_alerting_pipeline, "_instance"):
        _get_alerting_pipeline._instance = None  # type: ignore[attr-defined]
    return _get_alerting_pipeline._instance  # type: ignore[attr-defined]


def _init_alerting_pipeline() -> Any:
    """Initialize and start alerting if enabled."""
    enabled = os.environ.get("MENTAT_ALERTING_ENABLED", "").lower() in (
        "1",
        "true",
        "yes",
    )
    if not enabled:
        return None
    from mentat.alerting.pipeline import AlertingPipeline
    from mentat.api.lifespan import register_shutdown

    pipeline = AlertingPipeline()
    pipeline.start()
    _get_alerting_pipeline._instance = pipeline  # type: ignore[attr-defined]
    register_shutdown(pipeline.stop)
    return pipeline


def _get_feature_store_db() -> Any:
    """Lazy-init singleton for feature store DB."""
    if not hasattr(_get_feature_store_db, "_instance"):
        from mentat.feature_store.db import FeatureStoreDB

        shared = _get_shared_backend()
        _get_feature_store_db._instance = FeatureStoreDB(shared)  # type: ignore[attr-defined]
        _ensure_shared_backend_shutdown()
    return _get_feature_store_db._instance  # type: ignore[attr-defined]


def _get_feature_registry() -> Any:
    """Lazy-init singleton for feature registry."""
    if not hasattr(_get_feature_registry, "_instance"):
        from mentat.feature_store.registry import FeatureRegistry

        _get_feature_registry._instance = FeatureRegistry(_get_feature_store_db())  # type: ignore[attr-defined]
    return _get_feature_registry._instance  # type: ignore[attr-defined]


def _get_streaming_engine() -> Any:
    """Lazy-init singleton for streaming feature engine."""
    if not hasattr(_get_streaming_engine, "_instance"):
        from mentat.feature_store.streaming import MultiEntityFeatureEngine

        _get_streaming_engine._instance = MultiEntityFeatureEngine()  # type: ignore[attr-defined]
    return _get_streaming_engine._instance  # type: ignore[attr-defined]


def _get_feature_cache() -> Any:
    if not hasattr(_get_feature_cache, "_instance"):
        from mentat.feature_store.cache import FeatureCache

        _get_feature_cache._instance = FeatureCache(max_size=10000, ttl_seconds=1.0)  # type: ignore[attr-defined]
    return _get_feature_cache._instance  # type: ignore[attr-defined]


def _get_serving_metrics() -> Any:
    if not hasattr(_get_serving_metrics, "_instance"):
        from mentat.feature_store.serving import ServingMetrics

        _get_serving_metrics._instance = ServingMetrics()  # type: ignore[attr-defined]
    return _get_serving_metrics._instance  # type: ignore[attr-defined]
