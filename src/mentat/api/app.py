# FastAPI app: health probes, middleware, router registration.

from __future__ import annotations

from mentat.log_config import configure_logging

configure_logging()

import logging
import time
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.responses import Response
from starlette.middleware.base import BaseHTTPMiddleware

from mentat.api.lifespan import lifespan
from mentat.api.middleware import CorrelationIdMiddleware
from mentat.api.prometheus import (
    REGISTRY,
    REQUEST_LATENCY,
    REQUEST_COUNT,
    generate_latest,
    CONTENT_TYPE_LATEST,
)
from mentat.api.singletons import (
    MetricsMiddleware,
    _cors_origins,
    _get_shared_backend,
    _metrics_by_status,
    _metrics_latencies,
    _metrics_requests,
    _metrics_start_time,
    _models_dir,
    _version,
)

logger = logging.getLogger(__name__)


class PrometheusMiddleware(BaseHTTPMiddleware):
    """Record request metrics in Prometheus counters/histograms."""

    async def dispatch(self, request: Request, call_next: Any) -> Response:
        start = time.monotonic()
        response = await call_next(request)
        path = request.url.path or "/"
        method = request.method
        status = str(response.status_code)
        duration = time.monotonic() - start
        REQUEST_LATENCY.labels(method=method, path=path, status=status).observe(duration)
        REQUEST_COUNT.labels(method=method, path=path, status=status).inc()
        return response


app = FastAPI(
    title="Mentat API",
    description="Backtest and ML for Crank Control",
    version=_version(),
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins(),
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)
app.add_middleware(MetricsMiddleware)
app.add_middleware(PrometheusMiddleware)
app.add_middleware(CorrelationIdMiddleware)


# ---------------------------------------------------------------------------
# Health probes & service discovery (kept in app.py)
# ---------------------------------------------------------------------------


@app.get("/metrics", include_in_schema=False)
def prometheus_metrics() -> Response:
    """Prometheus scrape endpoint."""
    body = generate_latest(REGISTRY)
    return Response(content=body, media_type=CONTENT_TYPE_LATEST)


@app.get("/api")
def api_info() -> dict[str, Any]:
    """Discovery: service name, version, and links to health, auth, roles, docs, and OpenAPI schema."""
    return {
        "service": "Mentat API",
        "version": _version(),
        "links": {
            "health": "/api/health",
            "auth": "/api/auth/me",
            "roles": "/api/roles",
            "model_compare": "/api/models/compare",
            "parameter_search_jobs": "/api/backtest/parameter-search/jobs",
            "polymarket_analyze": "/api/polymarket/analyze",
            "polymarket_leaders": "/api/polymarket/leaders",
            "polymarket_portfolio": "/api/polymarket/portfolio/optimize",
            "polymarket_monitors": "/api/polymarket/monitors",
            "polymarket_alerts": "/api/polymarket/alerts",
            "ab_tests": "/api/ab-tests",
            "kalshi_bundle": "/api/kalshi/bundle",
            "execution_trades": "/api/execution/trades",
            "execution_metrics": "/api/execution/metrics/{model_id}",
            "retraining_requests": "/api/retraining/requests",
            "strategies_ab_roles": "/api/strategies/ab-roles",
            "inference_jobs": "/api/inference/jobs",
            "ruin_analyze": "/api/ruin/analyze",
            "retention_policies": "/api/retention/policies",
            "scheduler_status": "/api/scheduler/status",
            "snapshots_aggregate": "/api/snapshots/aggregate/{model_id}",
            "promotion_evaluate": "/api/promotion/evaluate",
            "promotion_history": "/api/promotion/history",
            "strategy_drift_check": "/api/strategy-drift/check",
            "kelly_sizing": "/api/kelly/sizing",
            "tail_risk_analyze": "/api/tail-risk/analyze",
            "exec_algos_compare": "/api/exec-algos/compare",
            "events_stream": "/api/events/stream",
            "events_history": "/api/events/history",
            "events_types": "/api/events/types",
            "governance_audit_log": "/api/governance/audit-log",
            "governance_lineage": "/api/governance/lineage/{model_id}",
            "governance_model_cards": "/api/governance/model-cards",
            "governance_promotion_decisions": "/api/governance/promotion-decisions",
            "alerting_rules": "/api/alerting/rules",
            "alerting_stats": "/api/alerting/stats",
            "dragonfly_subscriber_status": "/api/dragonfly/subscriber/status",
            "dragonfly_crank_state": "/api/dragonfly/state",
            "migrations_status": "/api/migrations/status",
            "docs": "/docs",
            "openapi": "/openapi.json",
        },
    }


@app.get("/api/ml")
def api_ml_info() -> dict[str, Any]:
    """Discovery at ML base path: service, version, and links for ML operations (health, models, backtest, auth, roles, docs)."""
    return {
        "service": "Mentat ML API",
        "version": _version(),
        "links": {
            "health": "/api/ml/health",
            "models": "/api/ml/models",
            "backtest": "/api/ml/backtest",
            "model_compare": "/api/ml/models/compare",
            "parameter_search_jobs": "/api/ml/backtest/parameter-search/jobs",
            "data_download_latest": "/api/data/download-latest",
            "auth": "/api/ml/auth/me",
            "roles": "/api/ml/roles",
            "docs": "/docs",
            "openapi": "/openapi.json",
        },
    }


@app.get("/api/health")
def health() -> dict[str, Any]:
    """Health and version for Crank Control connectivity check. Includes models_dir and models_dir_accessible for UI hints."""
    root = _models_dir()
    try:
        # Accessible if dir exists or parent exists (we can create the dir on first upload).
        models_accessible = root.is_dir() or (not root.exists() and root.parent.exists())
    except OSError:
        models_accessible = False

    checks: dict[str, Any] = {}

    # Check 1: DB connectivity — verify PostgreSQL backend is reachable
    try:
        backend = _get_shared_backend()
        backend.fetch_one("SELECT 1 AS ok")
        checks["db"] = {"status": "ok", "dialect": "postgresql"}
    except Exception as exc:
        checks["db"] = {"status": "error", "detail": str(exc)}

    # Check 2: Models directory — existence and model count (*.onnx files)
    try:
        if root.is_dir():
            model_count = len(list(root.glob("*.onnx")))
            checks["models"] = {"status": "ok", "count": model_count}
        else:
            checks["models"] = {"status": "ok", "count": 0}
    except Exception as exc:
        checks["models"] = {"status": "error", "detail": str(exc)}

    # Check 3: ONNX runtime availability
    try:
        import onnxruntime as _ort
        checks["onnx_runtime"] = {"status": "ok", "version": _ort.__version__}
    except ImportError:
        checks["onnx_runtime"] = {"status": "unavailable"}
    except Exception as exc:
        checks["onnx_runtime"] = {"status": "error", "detail": str(exc)}

    # Overall status: degraded if any check has an error
    overall = "ok"
    for check in checks.values():
        if check.get("status") == "error":
            overall = "degraded"
            break

    return {
        "status": overall,
        "version": _version(),
        "models_dir": str(root),
        "models_dir_accessible": models_accessible,
        "checks": checks,
    }


@app.get("/api/readyz")
def readyz() -> Response:
    """Readiness probe for Docker/K8s healthchecks.

    Returns 200 when the database is reachable, 503 otherwise.
    Unlike /api/health (which always returns 200 for Crank Control),
    this endpoint reflects actual operational readiness.
    """
    try:
        backend = _get_shared_backend()
        backend.fetch_one("SELECT 1 AS ok")
    except Exception as exc:
        return JSONResponse(
            status_code=503,
            content={"status": "unavailable", "detail": str(exc)},
        )
    return JSONResponse(
        status_code=200,
        content={"status": "ready"},
    )


@app.get("/api/livez")
def livez() -> dict[str, str]:
    """Liveness probe — confirms the process is running.

    Always returns 200. Use /api/readyz for dependency checks.
    """
    return {"status": "alive"}


@app.get("/api/metrics")
def metrics() -> dict[str, Any]:
    """Observability: uptime, request counts by path and status, and latency percentiles (p50, p95).

    Suitable for gateways or monitoring; does not expose Prometheus text format (use a sidecar if needed).
    """
    uptime = time.monotonic() - _metrics_start_time
    out: dict[str, Any] = {
        "uptime_seconds": round(uptime, 2),
        "requests_total": sum(_metrics_requests.values()),
        "requests_by_path": dict(_metrics_requests),
        "requests_by_status": {str(k): v for k, v in _metrics_by_status.items()},
    }
    if _metrics_latencies:
        s = sorted(_metrics_latencies)
        n = len(s)
        out["latency_seconds"] = {
            "p50": round(s[int(n * 0.5)] if n else 0, 4),
            "p95": round(s[int(n * 0.95)] if n else 0, 4),
        }
    return out


# ---------------------------------------------------------------------------
# Router registration
# ---------------------------------------------------------------------------

from mentat.api.routes.models import router as models_router  # noqa: E402
from mentat.api.routes.backtest import router as backtest_router  # noqa: E402
from mentat.api.routes.polymarket import router as polymarket_router  # noqa: E402
from mentat.api.routes.execution import router as execution_router  # noqa: E402
from mentat.api.routes.discovery import router as discovery_router  # noqa: E402
from mentat.api.routes.rebalancing import router as rebalancing_router  # noqa: E402
from mentat.api.routes.strategies import router as strategies_router  # noqa: E402
from mentat.api.routes.retraining import router as retraining_router  # noqa: E402
from mentat.api.routes.inference import router as inference_router  # noqa: E402
from mentat.api.routes.risk import router as risk_router  # noqa: E402
from mentat.api.routes.microstructure import router as microstructure_router  # noqa: E402
from mentat.api.routes.forecasting import router as forecasting_router  # noqa: E402
from mentat.api.routes.features import router as features_router  # noqa: E402
from mentat.api.routes.governance import router as governance_router  # noqa: E402
from mentat.api.routes.events import router as events_router  # noqa: E402
from mentat.api.routes.alerting import router as alerting_router  # noqa: E402
from mentat.api.routes.research import router as research_router  # noqa: E402
from mentat.api.routes.scheduler_routes import router as scheduler_router  # noqa: E402
from mentat.api.routes.retention_routes import router as retention_router  # noqa: E402
from mentat.api.routes.snapshots import router as snapshots_router  # noqa: E402
from mentat.api.routes.artifacts import router as artifacts_router  # noqa: E402
from mentat.api.routes.auth import router as auth_router  # noqa: E402
from mentat.api.routes.data import router as data_router  # noqa: E402

app.include_router(models_router)
app.include_router(backtest_router)
app.include_router(polymarket_router)
app.include_router(execution_router)
app.include_router(discovery_router)
app.include_router(rebalancing_router)
app.include_router(strategies_router)
app.include_router(retraining_router)
app.include_router(inference_router)
app.include_router(risk_router)
app.include_router(microstructure_router)
app.include_router(forecasting_router)
app.include_router(features_router)
app.include_router(governance_router)
app.include_router(events_router)
app.include_router(alerting_router)
app.include_router(research_router)
app.include_router(scheduler_router)
app.include_router(retention_router)
app.include_router(snapshots_router)
app.include_router(artifacts_router)
app.include_router(auth_router)
app.include_router(data_router)
