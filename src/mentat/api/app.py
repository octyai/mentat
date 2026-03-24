# FastAPI app: health, list models, backtest, model upload. CORS for Crank Control (browser).

from __future__ import annotations

from mentat.log_config import configure_logging

configure_logging()

import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
from collections import defaultdict
from dataclasses import asdict, fields
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

from fastapi import FastAPI, File, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.responses import Response, StreamingResponse
from pydantic import BaseModel, Field
from starlette.middleware.base import BaseHTTPMiddleware

from mentat.api.lifespan import lifespan, register_shutdown
from mentat.api.middleware import CorrelationIdMiddleware
from mentat.api.prometheus import (
    REGISTRY,
    REQUEST_LATENCY,
    REQUEST_COUNT,
    ACTIVE_SSE_CONNECTIONS,
    generate_latest,
    CONTENT_TYPE_LATEST,
)
from mentat.backtest import run_backtest_onnx, run_monte_carlo
from mentat.export.feature_stats import compare_feature_stats
from mentat.export.validate_export import validate_onnx_feature_config
from mentat.pipeline.run import PipelineConfig
from mentat.tuning.search import TUNEABLE_PARAMS, run_grid_search, run_random_search

logger = logging.getLogger(__name__)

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


def _get_shared_backend() -> "DatabaseBackend":
    """Return the global shared PostgreSQL backend.

    Requires DATABASE_URL to be set.
    """
    from mentat.db.factory import get_backend
    return get_backend()


_shared_backend_shutdown_registered = False


def _ensure_shared_backend_shutdown() -> None:
    """Register close_backend on shutdown once, only in PostgreSQL mode."""
    global _shared_backend_shutdown_registered
    if _shared_backend_shutdown_registered:
        return
    _shared_backend_shutdown_registered = True
    from mentat.db.factory import close_backend
    register_shutdown(close_backend)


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
            raise HTTPException(status_code=400, detail=f"Path escapes base: {path_str}")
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


# --- RBAC (wire-ready for Crank Control Settings) ---
# When no real auth is configured, defaults from env allow Settings to call real APIs.
# Later: swap for API key / JWT; same response contract.

# Role definitions for GET /api/roles (id, name, description).
_RBAC_ROLES: list[dict[str, str]] = [
    {"id": "viewer", "name": "Viewer", "description": "Read-only: models, backtest results, feature contract."},
    {"id": "operator", "name": "Operator", "description": "Run backtests, upload models; no delete or settings."},
    {"id": "admin", "name": "Admin", "description": "Full access: delete models, change settings."},
]

# Role -> permissions (scopes) for /api/auth/me.
_RBAC_ROLE_PERMISSIONS: dict[str, list[str]] = {
    "viewer": ["models:read", "backtest:read", "contract:read"],
    "operator": ["models:read", "models:write", "backtest:read", "backtest:run", "contract:read"],
    "admin": ["models:read", "models:write", "models:delete", "backtest:read", "backtest:run", "contract:read", "settings:read", "settings:write"],
}


def _rbac_default_user() -> str:
    """Default user id when no auth header is present (for Settings placeholder wiring)."""
    return os.environ.get("MENTAT_RBAC_DEFAULT_USER", "default").strip() or "default"


def _rbac_default_roles() -> list[str]:
    """Default roles when no auth header is present (comma-separated env)."""
    raw = os.environ.get("MENTAT_RBAC_DEFAULT_ROLES", "viewer").strip()
    return [r.strip() for r in raw.split(",") if r.strip()] or ["viewer"]


def _rbac_current_principal(request: Request) -> dict[str, Any]:
    """Current principal from headers (X-User-Id, X-Roles) or env defaults. For Settings API wiring."""
    user_id = request.headers.get("X-User-Id", "").strip() or _rbac_default_user()
    roles_header = request.headers.get("X-Roles", "").strip()
    roles = [r.strip() for r in roles_header.split(",") if r.strip()] if roles_header else _rbac_default_roles()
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


# In-memory metrics for GET /api/metrics (request counts, uptime, latency percentiles).
_metrics_start_time: float = time.monotonic()
_metrics_requests: defaultdict[str, int] = defaultdict(int)
_metrics_by_status: defaultdict[int, int] = defaultdict(int)
_metrics_latencies: list[float] = []
_MAX_LATENCIES = 10_000

# Thread-safe job stores with JSON persistence (replaces 4 duplicated patterns).
from mentat.api.job_store import JobStore

_backtest_store = JobStore("backtest", max_jobs=1000, env_var="MENTAT_BACKTEST_JOBS_PATH", default_filename="backtest_jobs.json")
_param_search_store = JobStore("parameter_search", max_jobs=500, env_var="MENTAT_PARAMETER_SEARCH_JOBS_PATH", default_filename="parameter_search_jobs.json")
_inference_store = JobStore("inference", max_jobs=1000, env_var="MENTAT_INFERENCE_JOBS_PATH", default_filename="inference_jobs.json")
_ruin_store = JobStore("ruin", max_jobs=500, env_var="MENTAT_RUIN_JOBS_PATH", default_filename="ruin_jobs.json")
_PIPELINE_CONFIG_FIELDS = {f.name for f in fields(PipelineConfig)}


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


# --- Data: download latest historical (for Crank Control) ---

def _data_scripts_dir() -> Path:
    base = _base_dir() or Path.cwd()
    # Scripts may live at repo root (mentat/scripts/) or next to api (mentat/src/mentat/api/ -> ../../.. = mentat)
    for candidate in [base / "scripts", base, Path(__file__).resolve().parent.parent.parent / "scripts"]:
        if (candidate / "download_binance_historical.py").is_file():
            return candidate
    return base / "scripts"


class DownloadLatestRequest(BaseModel):
    """Optional overrides for download-latest (default: use scripts/binance_download_config.toml)."""
    config_path: str | None = Field(None, description="Relative or absolute path to TOML config (default: binance_download_config.toml under scripts)")
    force: bool = Field(False, description="Re-download existing zips")
    timeout_seconds: int = Field(600, ge=60, le=3600, description="Max time to wait for download (60–3600)")


@app.post("/api/data/download-latest")
def post_data_download_latest(req: DownloadLatestRequest | None = None) -> dict[str, Any]:
    """Run the Binance historical download script (latest data). Uses monthly for completed months and daily for the current month.
    Intended for Crank Control to trigger 'download latest'. Blocks until done or timeout; returns status and message."""
    req = req or DownloadLatestRequest()
    scripts_dir = _data_scripts_dir()
    script = scripts_dir / "download_binance_historical.py"
    if not script.is_file():
        raise HTTPException(status_code=503, detail="Download script not found; set MENTAT_BASE_DIR to repo root")
    config_name = req.config_path or "binance_download_config.toml"
    config_path = Path(config_name)
    if not config_path.is_absolute():
        config_path = scripts_dir / config_path.name
    if not config_path.is_file():
        raise HTTPException(status_code=400, detail=f"Config not found: {config_path}")
    cwd = scripts_dir.parent
    cmd = [sys.executable, str(script), "--config", str(config_path)]
    if req.force:
        cmd.append("--force")
    try:
        result = subprocess.run(
            cmd,
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=max(60, min(3600, req.timeout_seconds)),
        )
        out = (result.stdout or "").strip()
        err = (result.stderr or "").strip()
        if result.returncode == 0:
            return {"status": "ok", "message": "Download completed", "stdout": out, "stderr": err}
        return {
            "status": "failed",
            "message": err or f"Exit code {result.returncode}",
            "exit_code": result.returncode,
            "stdout": out,
            "stderr": err,
        }
    except subprocess.TimeoutExpired:
        return {"status": "timeout", "message": "Download timed out; may still be running on the server"}
    except Exception as e:
        logger.exception("Data download-latest failed")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/auth/me")
def auth_me(request: Request) -> dict[str, Any]:
    """Current principal (user_id, display_name, roles, permissions). Wire-ready for Settings.

    When no real auth is configured, uses MENTAT_RBAC_DEFAULT_USER and MENTAT_RBAC_DEFAULT_ROLES.
    Optional headers: X-User-Id, X-Roles (comma-separated) for gateway or test overrides.
    """
    return _rbac_current_principal(request)


@app.get("/api/roles")
def list_roles() -> dict[str, Any]:
    """List role definitions (id, name, description). Wire-ready for Settings role picker."""
    return {"roles": _RBAC_ROLES}


@app.get("/api/ml/auth/me")
def ml_auth_me(request: Request) -> dict[str, Any]:
    """Alias for GET /api/auth/me so Crank Control Settings can use base path /api/ml."""
    return auth_me(request)


@app.get("/api/ml/roles")
def ml_list_roles() -> dict[str, Any]:
    """Alias for GET /api/roles so Crank Control Settings can use base path /api/ml."""
    return list_roles()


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


def _model_item(root: Path, base: str) -> dict[str, Any] | None:
    """Build one model metadata dict; returns None if ONNX not present."""
    onnx_path = root / f"{base}.onnx"
    if not onnx_path.is_file():
        return None
    fc = root / f"{base}_feature_config.json"
    doc = root / f"{base}_short_doc.md"
    manifest_path = root / f"{base}_manifest.json"
    feature_stats_path = root / f"{base}_feature_stats.json"
    data_manifest_path = root / f"{base}_data_manifest.json"
    version: str | None = None
    if manifest_path.is_file():
        try:
            with open(manifest_path) as f:
                manifest = json.load(f)
                version = manifest.get("version")
        except (json.JSONDecodeError, OSError):
            pass
    item: dict[str, Any] = {
        "name": base,
        "onnx": onnx_path.name,
        "feature_config": fc.is_file(),
        "short_doc": doc.is_file(),
        "feature_stats": feature_stats_path.is_file(),
        "data_manifest": data_manifest_path.is_file(),
        "manifest": manifest_path.is_file(),
    }
    if version is not None:
        item["version"] = version
    return item


def _list_models_raw() -> list[dict[str, Any]]:
    """Build full list of model items (for list_models / list_ml_models)."""
    root = _models_dir()
    if not root.is_dir():
        return []
    result: list[dict[str, Any]] = []
    for onnx_path in sorted(root.glob("*.onnx")):
        base = onnx_path.stem
        item = _model_item(root, base)
        if item is not None:
            result.append(item)
    return result


@app.get("/api/models")
def list_models(
    limit: int | None = Query(None, ge=0, description="Max number of models to return (default: all)."),
    offset: int | None = Query(None, ge=0, description="Number of models to skip (default: 0)."),
) -> JSONResponse:
    """List exported models (ONNX + feature_config + short_doc). Optional limit/offset for pagination; X-Total-Count header set to total."""
    from mentat.api.prometheus import MODEL_COUNT

    raw = _list_models_raw()
    total = len(raw)
    MODEL_COUNT.set(total)
    if limit is not None or offset is not None:
        off = offset if offset is not None else 0
        lim = limit if limit is not None else total
        raw = raw[off : off + lim]
    return JSONResponse(content=raw, headers={"X-Total-Count": str(total)})


@app.get("/api/models/{model_name}")
def get_model(model_name: str, request: Request) -> dict[str, Any]:
    """Return metadata for a single model (same shape as one element of GET /api/models). 404 if not found."""
    if model_name == "compare":
        include_curves = request.query_params.get("include_curves", "").strip().lower() in ("1", "true", "yes", "on")
        return compare_models(model_ids=request.query_params.get("model_ids"), include_curves=include_curves)
    root = _models_dir()
    # Restrict to stem-like name (no path segments)
    _validate_model_name(model_name)
    item = _model_item(root, model_name.strip()) if root.is_dir() else None
    if item is None:
        raise HTTPException(status_code=404, detail=f"Model not found: {model_name}")
    return item


# Known artifact suffixes for a model bundle; delete only these to avoid removing unrelated files.
_MODEL_ARTIFACT_SUFFIXES = [
    ".onnx",
    "_feature_config.json",
    "_short_doc.md",
    "_feature_stats.json",
    "_data_manifest.json",
    "_manifest.json",
    "_feature_importance.json",
    "_cv_report.json",
    "_calibration_params.json",
    "_roc_report.json",
]


def _delete_model_artifacts(model_name: str) -> dict[str, Any]:
    """Remove all known artifact files for the model from the models dir. 404 if model (onnx) missing."""
    root = _models_dir()
    _validate_model_name(model_name)
    base = model_name.strip()
    onnx_path = root / f"{base}.onnx"
    if not onnx_path.is_file():
        raise HTTPException(status_code=404, detail=f"Model not found: {model_name}")
    for suffix in _MODEL_ARTIFACT_SUFFIXES:
        p = root / f"{base}{suffix}"
        if p.is_file():
            p.unlink()
    return {"name": base, "status": "deleted"}


@app.delete("/api/models/{model_name}")
def delete_model(model_name: str) -> dict[str, Any]:
    """Remove a model and its artifacts from the registry. For Crank Control ML page."""
    return _delete_model_artifacts(model_name)


@app.delete("/api/ml/models/{model_id}")
def delete_ml_model(model_id: str) -> dict[str, Any]:
    """Alias for DELETE /api/models/{name} so Crank Control can use base path /api/ml."""
    return _delete_model_artifacts(model_id)


def _upload_bundle_bytes(contents: bytes) -> dict[str, Any]:
    """Validate and extract ZIP bundle to models dir. Raises HTTPException on failure."""
    root = _models_dir()
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="mentat_upload_") as tmpdir:
        tmp = Path(tmpdir)
        zip_path = tmp / "bundle.zip"
        zip_path.write_bytes(contents)
        try:
            with zipfile.ZipFile(zip_path, "r") as zf:
                zf.extractall(tmp / "extract")
        except zipfile.BadZipFile as e:
            raise HTTPException(status_code=400, detail=f"Invalid ZIP: {e}")
        extract_dir = tmp / "extract"
        onnx_files = list(extract_dir.glob("*.onnx"))
        if len(onnx_files) != 1:
            raise HTTPException(
                status_code=400,
                detail="ZIP must contain exactly one .onnx file at top level",
            )
        onnx_path = onnx_files[0]
        model_name = _validate_model_name(onnx_path.stem)
        feature_config_path = extract_dir / f"{model_name}_feature_config.json"
        short_doc_path = extract_dir / f"{model_name}_short_doc.md"
        if not feature_config_path.is_file():
            raise HTTPException(
                status_code=400,
                detail=f"Bundle must contain {model_name}_feature_config.json",
            )
        if not short_doc_path.is_file():
            raise HTTPException(
                status_code=400,
                detail=f"Bundle must contain {model_name}_short_doc.md",
            )
        if not validate_onnx_feature_config(onnx_path, feature_config_path):
            raise HTTPException(
                status_code=400,
                detail="Validation failed: ONNX inference or shape check failed",
            )
        for f in extract_dir.iterdir():
            if f.is_file():
                dest = root / f.name
                shutil.copy2(f, dest)
    return {"name": model_name, "status": "uploaded"}


@app.post("/api/models/upload")
async def upload_model(bundle: UploadFile = File(..., description="ZIP bundle (ONNX + feature_config + short_doc)")) -> dict[str, Any]:
    """Upload a model bundle (ZIP). Validate ONNX + feature config + short doc, then extract to models directory."""
    if not bundle.filename or not bundle.filename.lower().endswith(".zip"):
        raise HTTPException(status_code=400, detail="Upload must be a .zip file")
    try:
        contents = await bundle.read()
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to read upload: {e}")
    max_bytes = _max_upload_bytes()
    if max_bytes > 0 and len(contents) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"Upload exceeds max size ({max_bytes} bytes). Set MENTAT_MAX_UPLOAD_BYTES to allow larger uploads.",
        )
    return _upload_bundle_bytes(contents)


@app.get("/api/ml/health")
def ml_health() -> dict[str, Any]:
    """Alias for GET /api/health so Crank Control can use base path /api/ml for health check."""
    return health()


@app.get("/api/ml/models")
def list_ml_models(
    limit: int | None = Query(None, ge=0, description="Max number of models to return (default: all)."),
    offset: int | None = Query(None, ge=0, description="Number of models to skip (default: 0)."),
) -> JSONResponse:
    """List models; alias for GET /api/models so Crank Control can use base path /api/ml/ (same pagination)."""
    raw = _list_models_raw()
    total = len(raw)
    if limit is not None or offset is not None:
        off = offset if offset is not None else 0
        lim = limit if limit is not None else total
        raw = raw[off : off + lim]
    return JSONResponse(content=raw, headers={"X-Total-Count": str(total)})


@app.get("/api/ml/models/{model_id}")
def get_ml_model(model_id: str, request: Request) -> dict[str, Any]:
    """Single model metadata; alias for GET /api/models/{name} for Crank Control."""
    if model_id == "compare":
        include_curves = request.query_params.get("include_curves", "").strip().lower() in ("1", "true", "yes", "on")
        return compare_ml_models(model_ids=request.query_params.get("model_ids"), include_curves=include_curves)
    return get_model(model_id, request)


@app.post("/api/ml/models")
async def upload_ml_model(bundle: UploadFile = File(..., description="ZIP bundle (ONNX + feature_config + short_doc); alias for POST /api/models/upload")) -> dict[str, Any]:
    """Upload a model bundle (ZIP). Same contract as POST /api/models/upload for Crank Control ML page."""
    if not bundle.filename or not bundle.filename.lower().endswith(".zip"):
        raise HTTPException(status_code=400, detail="Upload must be a .zip file")
    try:
        contents = await bundle.read()
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to read upload: {e}")
    max_bytes = _max_upload_bytes()
    if max_bytes > 0 and len(contents) > max_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"Upload exceeds max size ({max_bytes} bytes). Set MENTAT_MAX_UPLOAD_BYTES to allow larger uploads.",
        )
    return _upload_bundle_bytes(contents)


def _get_model_contract(model_name: str) -> dict[str, Any]:
    """Build per-model feature contract from feature_config + optional feature_stats."""
    root = _models_dir()
    _validate_model_name(model_name)
    if not (root / f"{model_name}.onnx").is_file():
        raise HTTPException(status_code=404, detail=f"Model not found: {model_name}")
    fc_path = root / f"{model_name}_feature_config.json"
    if not fc_path.is_file():
        raise HTTPException(status_code=404, detail=f"Feature config not found for model {model_name}")
    try:
        with open(fc_path) as f:
            fc = json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        raise HTTPException(status_code=500, detail=str(e))
    names: list[str] = fc.get("feature_names") or []
    window_length = fc.get("window_length", 1)
    norm = fc.get("normalization") or {}
    stats_path = root / f"{model_name}_feature_stats.json"
    stats: dict[str, dict[str, float]] = {}
    if stats_path.is_file():
        try:
            with open(stats_path) as f:
                stats = json.load(f)
        except (json.JSONDecodeError, OSError):
            pass
    features: list[dict[str, Any]] = []
    for name in names:
        entry: dict[str, Any] = {"name": name, "type": "float"}
        if name in norm:
            entry["normalization"] = norm[name]
        if name in stats:
            s = stats[name]
            entry["expected_range"] = {k: v for k, v in s.items() if k in ("mean", "std", "q25", "q50", "q75")}
        features.append(entry)
    return {
        "feature_names": names,
        "window_length": window_length,
        "features": features,
        "normalization": norm if norm else None,
    }


@app.get("/api/models/{model_name}/contract")
def get_model_contract(model_name: str) -> dict[str, Any]:
    """Per-model feature contract (name, type, expected range, normalization). See API_CONTRACT."""
    return _get_model_contract(model_name)


@app.get("/api/ml/models/{model_id}/contract")
def get_ml_model_contract(model_id: str) -> dict[str, Any]:
    """Alias for GET /api/models/{name}/contract for Crank Control (feature contract table)."""
    return _get_model_contract(model_id)


@app.get("/api/models/compare")
def compare_models(
    model_ids: str | None = Query(None, description="Comma-separated model ids. If omitted, compare all models in registry."),
    include_curves: bool = Query(False, description="Include ROC curve arrays when available."),
) -> dict[str, Any]:
    """Compare models by ROC/AUC when roc_report artifacts are present."""
    all_models = {m["name"] for m in _list_models_raw()}
    selected = [m.strip() for m in model_ids.split(",")] if model_ids else sorted(all_models)
    selected = [m for m in selected if m]
    missing = [m for m in selected if m not in all_models]
    entries = [_compare_model_entry(m, include_curves=include_curves) for m in selected if m in all_models]
    entries.sort(key=lambda e: (e.get("roc_auc") is None, -(e.get("roc_auc") or 0.0), e["id"]))
    ranked = [e["id"] for e in entries if isinstance(e.get("roc_auc"), (int, float))]
    out: dict[str, Any] = {
        "metric": "roc_auc",
        "models": entries,
        "ranked_model_ids": ranked,
    }
    if ranked:
        out["best_model_id"] = ranked[0]
    if missing:
        out["missing_models"] = missing
    return out


@app.get("/api/ml/models/compare")
def compare_ml_models(
    model_ids: str | None = Query(None, description="Comma-separated model ids. If omitted, compare all models in registry."),
    include_curves: bool = Query(False, description="Include ROC curve arrays when available."),
) -> dict[str, Any]:
    """Alias for GET /api/models/compare for Crank Control ML base path."""
    return compare_models(model_ids=model_ids, include_curves=include_curves)


@app.get("/api/models/{model_name}/feature_stats")
def get_model_feature_stats(model_name: str) -> dict[str, Any]:
    """Return stored train-set feature stats (baseline for drift). 404 if model or feature_stats missing."""
    root = _models_dir()
    path = root / f"{model_name}_feature_stats.json"
    if not path.is_file():
        raise HTTPException(status_code=404, detail=f"Feature stats not found for model {model_name}")
    try:
        with open(path) as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        raise HTTPException(status_code=500, detail=str(e))


class DriftRequest(BaseModel):
    """Current feature stats (mean, std per feature) to compare to stored baseline."""

    feature_stats: dict[str, dict[str, float]]


@app.post("/api/models/{model_name}/drift")
def post_model_drift(model_name: str, req: DriftRequest) -> dict[str, Any]:
    """Compare current feature stats to stored train-set baseline; returns per-feature and overall drift score."""
    root = _models_dir()
    path = root / f"{model_name}_feature_stats.json"
    if not path.is_file():
        raise HTTPException(status_code=404, detail=f"Feature stats not found for model {model_name}")
    try:
        with open(path) as f:
            baseline = json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        raise HTTPException(status_code=500, detail=str(e))
    return compare_feature_stats(baseline, req.feature_stats)


@app.get("/api/ml/models/{model_id}/feature_stats")
def get_ml_model_feature_stats(model_id: str) -> dict[str, Any]:
    """Alias for GET /api/models/{name}/feature_stats (baseline for drift)."""
    return get_model_feature_stats(model_id)


@app.post("/api/ml/models/{model_id}/drift")
def post_ml_model_drift(model_id: str, req: DriftRequest) -> dict[str, Any]:
    """Alias for POST /api/models/{name}/drift (compare current stats to baseline)."""
    return post_model_drift(model_id, req)


class BacktestRequest(BaseModel):
    data_path: str
    onnx_path: str
    feature_config_path: str
    include_equity_curve: bool = False
    run_monte_carlo: bool = False
    num_monte_carlo_runs: int = 100
    symbol: str | None = None
    start_date: str | None = None
    end_date: str | None = None


class ParameterSearchRequest(BaseModel):
    """Request for hyperparameter search (grid/random) over pipeline config."""

    data_path: str
    search_space: dict[str, list[Any]]
    method: Literal["grid", "random"] = "grid"
    n_trials: int = 20  # only used when method == "random"
    metric: Literal["sharpe_ratio", "net_pnl", "-max_drawdown"] = "sharpe_ratio"
    random_state: int = 42
    keep_trials: bool = True
    output_dir: str | None = None
    model_name: str = "model"
    pipeline_overrides: dict[str, Any] = Field(default_factory=dict)


def _now_iso8601() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _normalize_search_space(search_space: dict[str, list[Any]]) -> dict[str, list[Any]]:
    if not search_space:
        raise HTTPException(status_code=400, detail="search_space must include at least one parameter")
    normalized: dict[str, list[Any]] = {}
    for key, values in search_space.items():
        if key not in TUNEABLE_PARAMS:
            raise HTTPException(status_code=400, detail=f"Unsupported search parameter: {key}")
        if not isinstance(values, list) or not values:
            raise HTTPException(status_code=400, detail=f"search_space[{key}] must be a non-empty array")
        casted: list[Any] = []
        caster = TUNEABLE_PARAMS[key]
        for v in values:
            try:
                casted.append(caster(v))
            except (TypeError, ValueError):
                raise HTTPException(status_code=400, detail=f"Invalid value for search_space[{key}]: {v!r}")
        normalized[key] = casted
    return normalized


def _build_pipeline_config_for_search(req: ParameterSearchRequest, job_id: str) -> PipelineConfig:
    kwargs: dict[str, Any] = {
        "data_path": req.data_path,
        "output_dir": req.output_dir or str((Path.cwd() / ".mentat" / "search_jobs" / job_id).resolve()),
        "model_name": req.model_name,
    }
    for key, value in req.pipeline_overrides.items():
        if key not in _PIPELINE_CONFIG_FIELDS:
            raise HTTPException(status_code=400, detail=f"Unknown pipeline override: {key}")
        if key in ("data_path", "output_dir", "model_name"):
            raise HTTPException(status_code=400, detail=f"pipeline_overrides cannot set reserved field: {key}")
        if key == "hidden_layer_sizes" and isinstance(value, list):
            value = tuple(int(v) for v in value)
        kwargs[key] = value
    try:
        return PipelineConfig(**kwargs)
    except (TypeError, ValueError) as e:
        raise HTTPException(status_code=400, detail=f"Invalid pipeline overrides: {e}")


def _parameter_search_job_list_item(job: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": job["id"],
        "status": job["status"],
        "created_at": job["created_at"],
        "method": job.get("method"),
        "metric": job.get("metric"),
        "num_trials": job.get("num_trials"),
        "num_succeeded": job.get("num_succeeded"),
        "best_sharpe": job.get("best_sharpe"),
        "best_net_pnl": job.get("best_net_pnl"),
    }


def _record_parameter_search_job(
    req: ParameterSearchRequest,
    *,
    status: Literal["pending", "running", "completed", "failed"],
) -> dict[str, Any]:
    job: dict[str, Any] = {
        "id": str(uuid4()),
        "status": status,
        "created_at": _now_iso8601(),
        "method": req.method,
        "metric": req.metric,
        "num_trials": req.n_trials if req.method == "random" else None,
        "request": req.model_dump(),
    }
    _param_search_store.insert(str(job["id"]), job)
    logger.info("parameter_search job %s status=%s method=%s", job["id"], status, req.method)
    return job


def _run_parameter_search_job(req: ParameterSearchRequest, job: dict[str, Any]) -> dict[str, Any]:
    search_space = _normalize_search_space(req.search_space)
    base_config = _build_pipeline_config_for_search(req, str(job["id"]))
    if req.method == "random":
        n_trials = max(1, int(req.n_trials))
        best_config, best_result, trials = run_random_search(
            base_config,
            search_space,
            n_trials=n_trials,
            metric=req.metric,
            random_state=req.random_state,
            keep_trials=req.keep_trials,
        )
    else:
        best_config, best_result, trials = run_grid_search(
            base_config,
            search_space,
            metric=req.metric,
            keep_trials=req.keep_trials,
        )
    trials_out = [
        {
            "trial_id": int(t.trial_id),
            "params": dict(t.params),
            "sharpe_ratio": float(t.sharpe_ratio),
            "net_pnl": float(t.net_pnl),
            "num_trades": int(t.num_trades),
            "max_drawdown": float(t.max_drawdown),
            "success": bool(t.success),
            "error": t.error,
        }
        for t in trials
    ]
    num_succeeded = sum(1 for t in trials if t.success)
    result: dict[str, Any] = {
        "best_config": {
            "output_dir": str(best_config.output_dir),
            "model_name": best_config.model_name,
        },
        "best_metrics": {
            "sharpe_ratio": float(best_result.backtest_result.sharpe_ratio),
            "net_pnl": float(best_result.backtest_result.net_pnl),
            "sortino_ratio": float(best_result.backtest_result.sortino_ratio),
            "num_trades": int(best_result.backtest_result.num_trades),
            "max_drawdown": float(best_result.backtest_result.max_drawdown),
        },
        "trials": trials_out,
        "num_trials": len(trials_out),
        "num_succeeded": num_succeeded,
    }
    job["status"] = "completed"
    job["result"] = result
    job["num_trials"] = len(trials_out)
    job["num_succeeded"] = num_succeeded
    job["best_sharpe"] = result["best_metrics"]["sharpe_ratio"]
    job["best_net_pnl"] = result["best_metrics"]["net_pnl"]
    _param_search_store.insert(str(job["id"]), job)
    return job


def _read_json_file(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else None
    except (OSError, json.JSONDecodeError):
        return None


def _compare_model_entry(model_id: str, include_curves: bool = False) -> dict[str, Any]:
    root = _models_dir()
    entry: dict[str, Any] = {"id": model_id}
    manifest = _read_json_file(root / f"{model_id}_manifest.json")
    if manifest and isinstance(manifest.get("version"), str):
        entry["version"] = manifest["version"]
    cv_report = _read_json_file(root / f"{model_id}_cv_report.json")
    if cv_report:
        entry["cv_metric"] = cv_report.get("metric")
        entry["cv_val_mean"] = cv_report.get("val_mean")
        entry["cv_val_std"] = cv_report.get("val_std")
    roc_report = _read_json_file(root / f"{model_id}_roc_report.json")
    roc_auc: float | None = None
    if roc_report:
        raw_auc = roc_report.get("roc_auc")
        if isinstance(raw_auc, (int, float)):
            roc_auc = float(raw_auc)
            entry["roc_auc"] = roc_auc
        curve = roc_report.get("roc_curve")
        if include_curves and isinstance(curve, dict):
            fpr = curve.get("fpr")
            tpr = curve.get("tpr")
            thresholds = curve.get("thresholds")
            if isinstance(fpr, list) and isinstance(tpr, list):
                entry["roc_curve"] = {
                    "fpr": fpr,
                    "tpr": tpr,
                    "thresholds": thresholds if isinstance(thresholds, list) else None,
                }
    return entry




def _job_list_item(job: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": job["id"],
        "status": job["status"],
        "created_at": job["created_at"],
        "sharpe": job.get("sharpe"),
        "sortino": job.get("sortino"),
        "start_date": job.get("start_date"),
        "end_date": job.get("end_date"),
        "symbol": job.get("symbol"),
    }


def _compare_backtest_jobs_response(
    *,
    selected_ids: list[str] | None = None,
    limit: int = 5,
    include_equity: bool = False,
) -> dict[str, Any]:
    all_jobs = _backtest_store.list_jobs()
    if selected_ids:
        selected_set = set(selected_ids)
        picked = [j for j in all_jobs if str(j.get("id", "")) in selected_set]
    else:
        picked = all_jobs[: max(1, limit)]
    compared: list[dict[str, Any]] = []
    leaderboard: list[dict[str, Any]] = []
    for job in picked:
        jid = str(job.get("id", ""))
        _raw = job.get("result")
        result: dict[str, Any] = _raw if isinstance(_raw, dict) else {}
        entry: dict[str, Any] = {
            "id": jid,
            "status": job.get("status"),
            "created_at": job.get("created_at"),
            "net_pnl": result.get("net_pnl"),
            "sharpe_ratio": result.get("sharpe_ratio"),
            "sortino_ratio": result.get("sortino_ratio"),
            "num_trades": result.get("num_trades"),
            "max_drawdown": result.get("max_drawdown"),
        }
        if include_equity:
            entry["equity_curve"] = result.get("equity_curve")
            entry["trade_pnls"] = result.get("trade_pnls")
        compared.append(entry)
        if isinstance(entry.get("sharpe_ratio"), (int, float)):
            leaderboard.append({"id": jid, "metric": "sharpe_ratio", "value": float(entry["sharpe_ratio"])})
    leaderboard.sort(key=lambda x: x["value"], reverse=True)
    out: dict[str, Any] = {"jobs": compared, "leaderboard": leaderboard}
    if leaderboard:
        out["best_job_id"] = leaderboard[0]["id"]
    return out


def _record_backtest_job(
    req: BacktestRequest,
    *,
    status: str,
    result: dict[str, Any] | None = None,
    error: str | None = None,
) -> dict[str, Any]:
    job: dict[str, Any] = {
        "id": str(uuid4()),
        "status": status,
        "created_at": _now_iso8601(),
        "symbol": req.symbol,
        "start_date": req.start_date,
        "end_date": req.end_date,
        "request": req.model_dump(),
        "result": result,
        "error": error,
    }
    if result is not None:
        job["sharpe"] = result.get("sharpe_ratio")
        job["sortino"] = result.get("sortino_ratio")
    _backtest_store.insert(str(job["id"]), job)
    logger.info("backtest job %s status=%s", job["id"], status)
    return job


def _execute_backtest(req: BacktestRequest) -> dict[str, Any]:
    """Run backtest request and return response payload. Raises HTTPException(400) on input/runtime issues."""
    base = _base_dir()
    try:
        data_path = _resolve_path(req.data_path, base)
        onnx_path = _resolve_path(req.onnx_path, base)
        feature_config_path = _resolve_path(req.feature_config_path, base)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))

    if not data_path.is_file():
        raise HTTPException(status_code=400, detail=f"Data file not found: {data_path}")
    if not onnx_path.is_file():
        raise HTTPException(status_code=400, detail=f"ONNX file not found: {onnx_path}")
    if not feature_config_path.is_file():
        raise HTTPException(status_code=400, detail=f"Feature config not found: {feature_config_path}")

    # When Monte Carlo is requested we need trade_pnls; request equity curve for that run only if needed.
    need_equity_for_mc = req.run_monte_carlo and not req.include_equity_curve
    return_curve = req.include_equity_curve or need_equity_for_mc

    try:
        result = run_backtest_onnx(
            data_path,
            onnx_path,
            feature_config_path,
            return_equity_curve=return_curve,
        )
    except (ValueError, FileNotFoundError, NotADirectoryError) as e:
        raise HTTPException(status_code=400, detail=str(e))

    out = asdict(result)
    if not req.include_equity_curve:
        out.pop("equity_curve", None)
        out.pop("trade_pnls", None)

    if req.run_monte_carlo:
        num_runs = max(0, min(req.num_monte_carlo_runs, 10_000))
        starting_equity = result.final_equity - result.net_pnl
        monte_carlo_result = run_monte_carlo(result, num_runs, starting_equity)
        out["monte_carlo"] = asdict(monte_carlo_result)

    return out


@app.get("/api/backtest/jobs")
def list_backtest_jobs() -> dict[str, Any]:
    """List recent backtest jobs for Backtest Lab table (newest first)."""
    jobs = [_job_list_item(j) for j in _backtest_store.list_jobs()]
    return {"jobs": jobs}


@app.get("/api/backtest/jobs/compare")
def compare_backtest_jobs(
    job_ids: str | None = Query(None, description="Comma-separated backtest job ids to compare. Default: newest jobs."),
    limit: int = Query(5, ge=1, le=50, description="Number of recent jobs to compare when job_ids is omitted."),
    include_equity: bool = Query(False, description="Include equity_curve/trade_pnls when present."),
) -> dict[str, Any]:
    """Compare backtest jobs by key metrics (and optional curves) for leaderboard/workflow UIs."""
    selected = [j.strip() for j in job_ids.split(",")] if job_ids else None
    return _compare_backtest_jobs_response(selected_ids=selected, limit=limit, include_equity=include_equity)


@app.get("/api/backtest/jobs/{job_id}")
def get_backtest_job(job_id: str) -> dict[str, Any]:
    """Get one backtest job, including request, optional result, and optional error."""
    job = _backtest_store.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Backtest job not found: {job_id}")
    return job


@app.post("/api/backtest/jobs")
def submit_backtest_job(req: BacktestRequest) -> dict[str, Any]:
    """Submit a backtest job and run it synchronously (status transitions to completed/failed)."""
    job = _record_backtest_job(req, status="running")
    try:
        result = _execute_backtest(req)
        job["status"] = "completed"
        job["result"] = result
        job["sharpe"] = result.get("sharpe_ratio")
        job["sortino"] = result.get("sortino_ratio")
        _backtest_store.insert(str(job["id"]), job)
        return job
    except HTTPException as e:
        job["status"] = "failed"
        job["error"] = str(e.detail)
        _backtest_store.insert(str(job["id"]), job)
        raise


@app.get("/api/backtest/parameter-search/jobs")
def list_parameter_search_jobs() -> dict[str, Any]:
    """List parameter-search jobs (newest first)."""
    jobs = [_parameter_search_job_list_item(j) for j in _param_search_store.list_jobs()]
    return {"jobs": jobs}


@app.get("/api/backtest/parameter-search/jobs/{job_id}")
def get_parameter_search_job(job_id: str) -> dict[str, Any]:
    """Get one parameter-search job with request/result/error."""
    job = _param_search_store.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Parameter-search job not found: {job_id}")
    return job


@app.post("/api/backtest/parameter-search/jobs")
def submit_parameter_search_job(req: ParameterSearchRequest) -> dict[str, Any]:
    """Submit a parameter search (grid/random) and run synchronously."""
    job = _record_parameter_search_job(req, status="running")
    try:
        return _run_parameter_search_job(req, job)
    except (HTTPException, ValueError, FileNotFoundError, NotADirectoryError) as e:
        detail = str(e.detail) if isinstance(e, HTTPException) else str(e)
        job["status"] = "failed"
        job["error"] = detail
        _param_search_store.insert(str(job["id"]), job)
        if isinstance(e, HTTPException):
            raise
        raise HTTPException(status_code=400, detail=detail)


@app.post("/api/backtest")
def run_backtest(req: BacktestRequest) -> dict[str, Any]:
    """Run backtest from ONNX + feature config; paths are server-local (relative to cwd or MENTAT_BASE_DIR).

    When run_monte_carlo is True, response includes optional monte_carlo: num_runs,
    pnl_percentiles (p5, p50, p95), sharpe_percentiles, confidence_interval_95 (wire-ready for Crank Control).
    """
    try:
        out = _execute_backtest(req)
    except HTTPException as e:
        _record_backtest_job(req, status="failed", error=str(e.detail))
        raise
    _record_backtest_job(req, status="completed", result=out)
    return out


@app.post("/api/ml/backtest")
def run_ml_backtest(req: BacktestRequest) -> dict[str, Any]:
    """Alias for POST /api/backtest so Backtest Lab can use base path /api/ml."""
    return run_backtest(req)


@app.get("/api/ml/backtest/jobs")
def list_ml_backtest_jobs() -> dict[str, Any]:
    """Alias for GET /api/backtest/jobs so Backtest Lab can use /api/ml base path."""
    return list_backtest_jobs()


@app.get("/api/ml/backtest/jobs/compare")
def compare_ml_backtest_jobs(
    job_ids: str | None = Query(None, description="Comma-separated backtest job ids to compare. Default: newest jobs."),
    limit: int = Query(5, ge=1, le=50, description="Number of recent jobs to compare when job_ids is omitted."),
    include_equity: bool = Query(False, description="Include equity_curve/trade_pnls when present."),
) -> dict[str, Any]:
    """Alias for GET /api/backtest/jobs/compare."""
    return compare_backtest_jobs(job_ids=job_ids, limit=limit, include_equity=include_equity)


@app.get("/api/ml/backtest/jobs/{job_id}")
def get_ml_backtest_job(job_id: str) -> dict[str, Any]:
    """Alias for GET /api/backtest/jobs/{job_id} so Backtest Lab can use /api/ml base path."""
    return get_backtest_job(job_id)


@app.post("/api/ml/backtest/jobs")
def submit_ml_backtest_job(req: BacktestRequest) -> dict[str, Any]:
    """Alias for POST /api/backtest/jobs so Backtest Lab can use /api/ml base path."""
    return submit_backtest_job(req)


@app.get("/api/ml/backtest/parameter-search/jobs")
def list_ml_parameter_search_jobs() -> dict[str, Any]:
    """Alias for GET /api/backtest/parameter-search/jobs."""
    return list_parameter_search_jobs()


@app.get("/api/ml/backtest/parameter-search/jobs/{job_id}")
def get_ml_parameter_search_job(job_id: str) -> dict[str, Any]:
    """Alias for GET /api/backtest/parameter-search/jobs/{job_id}."""
    return get_parameter_search_job(job_id)


@app.post("/api/ml/backtest/parameter-search/jobs")
def submit_ml_parameter_search_job(req: ParameterSearchRequest) -> dict[str, Any]:
    """Alias for POST /api/backtest/parameter-search/jobs."""
    return submit_parameter_search_job(req)


# ---------------------------------------------------------------------------
# Polymarket analysis (copy-trading intelligence for Crank Control)
# ---------------------------------------------------------------------------

# In-memory cache for polymarket analysis results (keyed by leader address).
_POLYMARKET_CACHE: dict[str, dict[str, Any]] = {}


class PolymarketAnalyzeRequest(BaseModel):
    """Request to run full Polymarket edge analysis on leader trade data."""

    trade_data_path: str = Field(..., description="Path to leader trades CSV (timestamp, slug, avg_price, total_bought, realized_pnl, side)")
    strike: float | None = Field(None, description="Strike price for binary market (e.g. 50000 for BTC above 50k)")
    expiry_ts_ms: int | None = Field(None, description="Expiry timestamp in ms")
    fee_rate: float = Field(0.02, description="Taker fee rate")
    settlement_rule: str = Field("above", description="Settlement rule: 'above' or 'below'")
    spot_prices_path: str | None = Field(None, description="Path to spot price CSV (optional; synthesized from trades if missing)")
    leader_address: str | None = Field(None, description="Leader wallet address for cache key")
    starting_equity: float = Field(100_000, description="Starting equity for budget recommendations")


@app.post("/api/polymarket/analyze")
def polymarket_analyze(req: PolymarketAnalyzeRequest) -> dict[str, Any]:
    """Run full Polymarket edge analysis: fair value, edge, leader classification, temporal-arb, config recommendations, quality score.

    Returns all analysis results in a single response. Optionally caches by leader_address for GET endpoints.
    """
    import numpy as np

    from mentat.polymarket.bundle import build_polymarket_bundle

    base = _base_dir()
    trade_path = _resolve_path(req.trade_data_path, base)
    if not trade_path.is_file():
        raise HTTPException(status_code=404, detail=f"Trade data not found: {req.trade_data_path}")

    # Load spot data if provided
    spot_prices = None
    spot_timestamps = None
    if req.spot_prices_path:
        spot_path = _resolve_path(req.spot_prices_path, base)
        if spot_path.is_file():
            import pandas as pd
            spot_df = pd.read_csv(spot_path)
            spot_prices = spot_df["price"].values.tolist()
            spot_timestamps = spot_df["timestamp"].values.tolist()

    # Run analysis into a temp bundle directory, then read results
    with tempfile.TemporaryDirectory() as tmpdir:
        bundle_dir = Path(tmpdir) / "bundle"
        try:
            build_polymarket_bundle(
                trade_path, bundle_dir,
                strike=req.strike, expiry_ts_ms=req.expiry_ts_ms,
                fee_rate=req.fee_rate, settlement_rule=req.settlement_rule,
                spot_prices=spot_prices, spot_timestamps=spot_timestamps,
            )
        except Exception as e:
            logger.exception("Polymarket analysis failed")
            raise HTTPException(status_code=500, detail=f"Analysis failed: {e}")

        # Read all JSON artifacts from the bundle
        result: dict[str, Any] = {}
        for json_file in bundle_dir.glob("*.json"):
            if json_file.name == "bundle.json":
                continue
            try:
                result[json_file.stem] = json.loads(json_file.read_text())
            except (json.JSONDecodeError, OSError):
                pass

        # Read the report
        report_path = bundle_dir / "report.md"
        if report_path.is_file():
            result["report"] = report_path.read_text()

    # Cache by leader address for GET endpoints
    if req.leader_address:
        result["_leader_address"] = req.leader_address
        result["_analyzed_at"] = datetime.now(timezone.utc).isoformat()
        _POLYMARKET_CACHE[req.leader_address] = result

        # Update reputation as side effect
        try:
            quality = result.get("leader_quality", {})
            quality_score = quality.get("score", 50.0)

            regime = None
            try:
                from mentat.api.dragonfly_subscriber import get_crank_state_cache
                state_cache = get_crank_state_cache()
                if state_cache is not None:
                    regime_data = state_cache.get_regime()
                    if regime_data:
                        regime = regime_data.get("label", regime_data.get("regime"))
            except Exception:
                pass

            # Enrich with attribution data if available
            attribution_alpha = None
            execution_win_rate = None
            try:
                exec_db = _get_execution_db()
                attrs = exec_db.list_attributions(leader_address=req.leader_address, limit=50)
                if attrs:
                    # Normalize mean leader_alpha to 0-100 scale.
                    # leader_alpha is raw PnL-denominated; assume typical range -10 to +10,
                    # map to 0-100 via: 50 + mean_alpha * 5
                    mean_alpha = sum(float(a.get("leader_alpha", 0)) for a in attrs) / len(attrs)
                    attribution_alpha = max(0.0, min(100.0, 50.0 + mean_alpha * 5))
                    # Derive win rate from attribution realized_pnl (positive = win)
                    wins = sum(1 for a in attrs if float(a.get("realized_pnl", 0)) > 0)
                    execution_win_rate = wins / len(attrs)
            except Exception:
                pass

            engine = _get_reputation_engine()
            rep = engine.update(
                req.leader_address, quality_score, regime=regime,
                attribution_alpha=attribution_alpha,
                execution_win_rate=execution_win_rate,
            )

            try:
                rep_db = _get_reputation_db()
                rep_db.save(rep)
            except Exception:
                pass
        except Exception:
            logger.debug("reputation update skipped for %s", req.leader_address)

    return result


@app.get("/api/polymarket/leaders/{address}/diagnostics")
def polymarket_leader_diagnostics(address: str) -> dict[str, Any]:
    """Leader diagnostics for Crank Control copy-trading UI.

    Maps Mentat analysis to the CopyLeaderDiagnostics contract:
    temporalArbLikelihood, edgeSurvivalRate, driftExceedRate, confidence, etc.
    """
    cached = _POLYMARKET_CACHE.get(address)
    if not cached:
        raise HTTPException(status_code=404, detail=f"No analysis cached for leader {address}. Run POST /api/polymarket/analyze first.")

    tarb = cached.get("temporal_arb", {})
    classification = cached.get("leader_classification", {})
    edge = cached.get("edge_summary", {})
    config_rec = cached.get("config_recommendation", {})
    quality = cached.get("leader_quality", {})
    account = cached.get("account_stats", {})

    # Map to CopyLeaderDiagnostics contract
    decay_at_2 = tarb.get("decay_at_2", 0)
    decay_at_5 = tarb.get("decay_at_5", 0)

    return {
        "address": address,
        "temporalArbLikelihood": round(decay_at_2, 4),
        "edgeSurvivalRate": round(1.0 - decay_at_5, 4),
        "driftExceedRate": round(config_rec.get("drift_tier", 0.02), 4),
        "medianDtMs": account.get("median_dt_ms", 0),
        "confidence": round(classification.get("primary_confidence", 0), 4),
        "generatedAt": cached.get("_analyzed_at", ""),
        "sampleSize": edge.get("n_trades", 0),
        "completeness": 1.0 if edge.get("n_trades", 0) >= 50 else round(edge.get("n_trades", 0) / 50, 2),
        "basis": f"polymarket_edge_{tarb.get('classification', 'unknown')}",
        # Extended fields from Mentat analysis
        "primaryFamily": classification.get("primary_family", "unknown"),
        "recommendation": classification.get("recommendation", "uncertain"),
        "leaderGrade": quality.get("grade", "N/A"),
        "leaderScore": quality.get("score", 0),
        "meanEdge": edge.get("mean_edge", 0),
        "favorablePct": edge.get("favorable_pct", 0),
        "winRate": account.get("win_rate", 0),
    }


@app.get("/api/polymarket/leaders/{address}/factors")
def polymarket_leader_factors(address: str) -> list[dict[str, Any]]:
    """Leader factor decomposition for Crank Control copy-trading UI.

    Maps Mentat classification scores to CopyLeaderFactor[] contract.
    """
    cached = _POLYMARKET_CACHE.get(address)
    if not cached:
        raise HTTPException(status_code=404, detail=f"No analysis cached for leader {address}. Run POST /api/polymarket/analyze first.")

    classification = cached.get("leader_classification", {})
    quality = cached.get("leader_quality", {})
    scores = classification.get("scores", {})
    components = quality.get("components", {})

    factors: list[dict[str, Any]] = []

    # Strategy family scores as factors
    family_weights = {"directional": 0.3, "breakout": 0.2, "mean_reversion": 0.25, "barrier_range": 0.25}
    for family, score in scores.items():
        w = family_weights.get(family, 0.2)
        factors.append({
            "factor": family,
            "weight": round(w, 4),
            "contribution": round(score * w, 4),
        })

    # Quality components as factors
    quality_weights = {
        "edge_quality": 0.30,
        "classification_confidence": 0.20,
        "temporal_robustness": 0.20,
        "win_rate_quality": 0.15,
        "risk_profile": 0.15,
    }
    for comp, value in components.items():
        w = quality_weights.get(comp, 0.1)
        factors.append({
            "factor": f"quality_{comp}",
            "weight": round(w, 4),
            "contribution": round((value / 100.0) * w, 4),
        })

    return factors


@app.get("/api/polymarket/leaders/{address}/quality")
def polymarket_leader_quality(address: str) -> dict[str, Any]:
    """Leader quality score detail for Crank Control."""
    cached = _POLYMARKET_CACHE.get(address)
    if not cached:
        raise HTTPException(status_code=404, detail=f"No analysis cached for leader {address}. Run POST /api/polymarket/analyze first.")
    return cached.get("leader_quality", {})


@app.get("/api/polymarket/leaders/{address}/config")
def polymarket_leader_config(address: str) -> dict[str, Any]:
    """Config recommendations for a specific leader."""
    cached = _POLYMARKET_CACHE.get(address)
    if not cached:
        raise HTTPException(status_code=404, detail=f"No analysis cached for leader {address}. Run POST /api/polymarket/analyze first.")
    return cached.get("config_recommendation", {})


@app.get("/api/polymarket/leaders/{address}/report")
def polymarket_leader_report(address: str) -> dict[str, str]:
    """Full markdown report for a leader analysis."""
    cached = _POLYMARKET_CACHE.get(address)
    if not cached:
        raise HTTPException(status_code=404, detail=f"No analysis cached for leader {address}. Run POST /api/polymarket/analyze first.")
    return {"report": cached.get("report", "")}


@app.get("/api/polymarket/leaders")
def polymarket_list_leaders() -> list[dict[str, Any]]:
    """List all analyzed leaders with summary scores."""
    leaders = []
    for addr, data in _POLYMARKET_CACHE.items():
        quality = data.get("leader_quality", {})
        edge = data.get("edge_summary", {})
        classification = data.get("leader_classification", {})
        leaders.append({
            "address": addr,
            "score": quality.get("score", 0),
            "grade": quality.get("grade", "N/A"),
            "recommendation": quality.get("recommendation", "N/A"),
            "primaryFamily": classification.get("primary_family", "unknown"),
            "meanEdge": edge.get("mean_edge", 0),
            "nTrades": edge.get("n_trades", 0),
            "analyzedAt": data.get("_analyzed_at", ""),
        })
    return sorted(leaders, key=lambda x: x.get("score", 0), reverse=True)


# ---------------------------------------------------------------------------
# Polymarket portfolio allocation
# ---------------------------------------------------------------------------

_PORTFOLIO_CURRENT: dict[str, Any] | None = None


class PortfolioOptimizeRequest(BaseModel):
    """Request to optimize a multi-leader portfolio."""

    leader_addresses: list[str] = Field(..., description="Leader addresses to include (must be analyzed)")
    max_correlation: float = Field(0.7, description="Max pairwise correlation")
    min_quality: float = Field(50.0, description="Min quality score to include")
    max_family_pct: float = Field(0.50, description="Max allocation to any one family")
    budget_usd: float = Field(100_000.0, description="Total budget in USD")
    min_leaders: int = Field(5, description="Min leaders for SLSQP; equal-weight below")
    min_trades_per_leader: int = Field(20, description="Min trades to qualify")


@app.post("/api/polymarket/portfolio/optimize")
def polymarket_portfolio_optimize(req: PortfolioOptimizeRequest) -> dict[str, Any]:
    """Optimize a multi-leader portfolio allocation.

    Uses cached analysis data for the specified leaders. Leaders must have been analyzed
    via POST /api/polymarket/analyze first.
    """
    global _PORTFOLIO_CURRENT

    from mentat.polymarket.portfolio import PortfolioConstraints, build_portfolio_bundle

    # Build sub-cache from requested addresses
    sub_cache: dict[str, dict[str, Any]] = {}
    missing = []
    for addr in req.leader_addresses:
        if addr in _POLYMARKET_CACHE:
            sub_cache[addr] = _POLYMARKET_CACHE[addr]
        else:
            missing.append(addr)

    if missing:
        raise HTTPException(
            status_code=404,
            detail=f"No analysis cached for leaders: {', '.join(missing)}. Run POST /api/polymarket/analyze first.",
        )

    constraints = PortfolioConstraints(
        max_correlation=req.max_correlation,
        min_quality=req.min_quality,
        max_family_pct=req.max_family_pct,
        budget_usd=req.budget_usd,
        min_leaders=req.min_leaders,
        min_trades_per_leader=req.min_trades_per_leader,
    )

    import tempfile

    with tempfile.TemporaryDirectory() as tmpdir:
        allocation = build_portfolio_bundle(sub_cache, constraints, Path(tmpdir) / "portfolio")

    result = allocation.to_dict()
    now_iso = datetime.now(timezone.utc).isoformat()
    result["_optimized_at"] = now_iso

    # Build Crank-compatible ``allocations`` array (LeaderAllocationEntry schema)
    weights = result.get("weights", {})
    excluded = result.get("excluded", [])
    allocations = []
    for addr, weight in weights.items():
        allocations.append({
            "address": addr,
            "weight": weight,
            "expected_edge": result.get("expected_edge"),
            "excluded": addr in excluded,
        })
    for addr in excluded:
        if addr not in weights:
            allocations.append({
                "address": addr,
                "weight": 0.0,
                "expected_edge": None,
                "excluded": True,
            })
    result["allocations"] = allocations
    result["total_leaders"] = len(weights)
    result["generated_at"] = now_iso

    _PORTFOLIO_CURRENT = result
    return result


@app.get("/api/polymarket/portfolio/current")
def polymarket_portfolio_current() -> dict[str, Any]:
    """Get the most recently optimized portfolio allocation."""
    if _PORTFOLIO_CURRENT is None:
        raise HTTPException(status_code=404, detail="No portfolio optimized yet. Run POST /api/polymarket/portfolio/optimize first.")
    return _PORTFOLIO_CURRENT


# ---------------------------------------------------------------------------
# Polymarket live drift monitor
# ---------------------------------------------------------------------------

_MONITOR_CONFIGS: dict[str, dict[str, Any]] = {}  # per-leader overrides


def _get_monitor_db() -> Any:
    """Lazy-init monitor DB singleton (backend handles thread safety)."""
    if not hasattr(_get_monitor_db, "_instance"):
        from mentat.polymarket.monitor_db import MonitorDB
        shared = _get_shared_backend()
        _get_monitor_db._instance = MonitorDB(shared)  # type: ignore[attr-defined]
        _ensure_shared_backend_shutdown()
    return _get_monitor_db._instance  # type: ignore[attr-defined]


class MonitorConfigureRequest(BaseModel):
    """Per-leader monitor threshold overrides."""

    edge_decay_threshold: float | None = None
    confidence_drop_threshold: float | None = None
    quality_drop_threshold: float | None = None
    max_inactive_hours: float | None = None
    trigger_mode: str | None = None


@app.get("/api/polymarket/monitors")
def polymarket_list_monitors() -> list[dict[str, Any]]:
    """List all monitored leaders with their status."""
    db = _get_monitor_db()
    monitors = []
    for addr in _POLYMARKET_CACHE:
        meta = db.get_analysis_meta(addr)
        alerts = db.get_alerts(address=addr, limit=5)
        config = _MONITOR_CONFIGS.get(addr, {})
        monitors.append({
            "address": addr,
            "last_analyzed_at": meta.get("last_analyzed_at") if meta else None,
            "primary_family": meta.get("primary_family") if meta else None,
            "recent_alerts": len(alerts),
            "config_overrides": config,
        })
    return monitors


@app.post("/api/polymarket/monitors/{address}/configure")
def polymarket_configure_monitor(address: str, req: MonitorConfigureRequest) -> dict[str, Any]:
    """Set per-leader monitoring thresholds."""
    overrides = {k: v for k, v in req.model_dump().items() if v is not None}
    _MONITOR_CONFIGS[address] = overrides
    return {"address": address, "config": overrides}


@app.get("/api/polymarket/alerts")
def polymarket_list_alerts(
    address: str | None = Query(None),
    since: str | None = Query(None),
    limit: int = Query(100, ge=1, le=1000),
) -> list[dict[str, Any]]:
    """List monitoring alerts, optionally filtered."""
    db = _get_monitor_db()
    return db.get_alerts(address=address, since=since, limit=limit)


# ---------------------------------------------------------------------------
# Polymarket leader reputation
# ---------------------------------------------------------------------------

def _get_reputation_engine() -> Any:
    """Lazy-init reputation engine singleton."""
    if not hasattr(_get_reputation_engine, "_instance"):
        from mentat.polymarket.reputation import ReputationEngine
        _get_reputation_engine._instance = ReputationEngine()
        # Load from DB if available
        try:
            db = _get_reputation_db()
            _get_reputation_engine._instance.load_from_db(db)
        except Exception:
            pass
    return _get_reputation_engine._instance


def _get_reputation_db() -> Any:
    """Lazy-init reputation DB singleton (backend handles thread safety)."""
    if not hasattr(_get_reputation_db, "_instance"):
        from mentat.polymarket.reputation_db import ReputationDB
        shared = _get_shared_backend()
        _get_reputation_db._instance = ReputationDB(shared)  # type: ignore[attr-defined]
        _ensure_shared_backend_shutdown()
    return _get_reputation_db._instance  # type: ignore[attr-defined]


@app.get("/api/polymarket/leaders/{address}/reputation")
def polymarket_leader_reputation(address: str) -> dict[str, Any]:
    """Current reputation score with history for a leader."""
    engine = _get_reputation_engine()
    rep = engine.get(address)
    if rep is None:
        raise HTTPException(
            status_code=404,
            detail=f"No reputation tracked for leader {address}. Run POST /api/polymarket/analyze first.",
        )
    result = rep.to_dict()

    # Staleness warning: flag scores not updated within 48 hours
    try:
        from datetime import datetime, timezone
        last = datetime.fromisoformat(rep.last_updated)
        age_hours = (datetime.now(timezone.utc) - last).total_seconds() / 3600
        if age_hours > 48:
            result["stale"] = True
            result["stale_hours"] = round(age_hours, 1)
    except Exception:
        pass

    return result


@app.get("/api/polymarket/leaders/reputation")
def polymarket_list_reputations(
    sort_by: str = Query("reputation_score", description="Sort field: reputation_score or trend_slope"),
) -> list[dict[str, Any]]:
    """All leaders with reputation scores, sorted by score or trend."""
    engine = _get_reputation_engine()
    all_reps = engine.list_all()

    from datetime import datetime, timezone as _tz
    _now_utc = datetime.now(_tz.utc)

    results = []
    for rep in all_reps:
        d = rep.to_dict()
        # Omit full history in list view for performance
        d.pop("history", None)
        # Staleness warning: flag scores not updated within 48 hours
        try:
            last = datetime.fromisoformat(rep.last_updated)
            age_hours = (_now_utc - last).total_seconds() / 3600
            if age_hours > 48:
                d["stale"] = True
                d["stale_hours"] = round(age_hours, 1)
        except Exception:
            pass
        results.append(d)

    if sort_by == "trend_slope":
        results.sort(key=lambda x: x.get("trend_slope", 0), reverse=True)
    else:
        results.sort(key=lambda x: x.get("reputation_score", 0), reverse=True)

    return results


@app.post("/api/polymarket/leaders/{address}/reputation/update")
def polymarket_update_reputation(address: str) -> dict[str, Any]:
    """Force reputation update from latest cached analysis."""
    cached = _POLYMARKET_CACHE.get(address)
    if not cached:
        raise HTTPException(
            status_code=404,
            detail=f"No analysis cached for leader {address}. Run POST /api/polymarket/analyze first.",
        )

    quality = cached.get("leader_quality", {})
    quality_score = quality.get("score", 50.0)

    # Get regime from Dragonfly if available
    regime = None
    try:
        from mentat.api.dragonfly_subscriber import get_crank_state_cache
        cache = get_crank_state_cache()
        if cache is not None:
            regime_data = cache.get_regime()
            if regime_data:
                regime = regime_data.get("label", regime_data.get("regime"))
    except Exception:
        pass

    # Enrich with attribution data if available
    attribution_alpha = None
    execution_win_rate = None
    try:
        exec_db = _get_execution_db()
        attrs = exec_db.list_attributions(leader_address=address, limit=50)
        if attrs:
            # Normalize mean leader_alpha to 0-100 scale.
            # leader_alpha is raw PnL-denominated; assume typical range -10 to +10,
            # map to 0-100 via: 50 + mean_alpha * 5
            mean_alpha = sum(float(a.get("leader_alpha", 0)) for a in attrs) / len(attrs)
            attribution_alpha = max(0.0, min(100.0, 50.0 + mean_alpha * 5))
            # Derive win rate from attribution realized_pnl (positive = win)
            wins = sum(1 for a in attrs if float(a.get("realized_pnl", 0)) > 0)
            execution_win_rate = wins / len(attrs)
    except Exception:
        pass

    engine = _get_reputation_engine()
    rep = engine.update(
        address, quality_score, regime=regime,
        attribution_alpha=attribution_alpha,
        execution_win_rate=execution_win_rate,
    )

    # Persist
    try:
        db = _get_reputation_db()
        db.save(rep)
    except Exception:
        logger.warning("failed to persist reputation for %s", address)

    return rep.to_dict()


@app.post("/api/polymarket/monitors/{address}/check")
def polymarket_monitor_check(address: str) -> list[dict[str, Any]]:
    """Manually trigger a monitor check for a leader."""
    from mentat.polymarket.monitor import MonitorConfig, run_monitor_check

    db = _get_monitor_db()

    # Build config from defaults + per-leader overrides
    overrides = _MONITOR_CONFIGS.get(address, {})
    config = MonitorConfig(**overrides)

    alerts = run_monitor_check(address, db, _POLYMARKET_CACHE, config)
    return [a.to_dict() for a in alerts]


# ---------------------------------------------------------------------------
# Artifact registry
# ---------------------------------------------------------------------------

def _artifacts_dir() -> Path:
    """Resolve artifacts directory from env or default."""
    raw = os.environ.get("MENTAT_ARTIFACTS_DIR", "artifacts")
    return Path(raw).resolve()


@app.get("/api/artifacts")
def list_artifacts() -> list[dict[str, Any]]:
    """Return the artifact index for Crank Control UI."""
    index_path = _artifacts_dir() / "index.json"
    if not index_path.is_file():
        return []
    try:
        entries = json.loads(index_path.read_text())
        if not isinstance(entries, list):
            return []
        return entries
    except (json.JSONDecodeError, ValueError):
        return []


@app.get("/api/ml/artifacts")
def list_ml_artifacts() -> list[dict[str, Any]]:
    """Alias under /api/ml for Crank Control."""
    return list_artifacts()


# ---------------------------------------------------------------------------
# Strategy registry
# ---------------------------------------------------------------------------

def _get_strategy_registry() -> Any:
    """Get a StrategyRegistry scanning the artifacts directory."""
    from mentat.inference.registry import StrategyRegistry
    reg = StrategyRegistry(_artifacts_dir())
    reg.scan()
    return reg


@app.get("/api/strategies")
def list_strategies(
    status: str | None = Query(None, description="Filter by status: draft, validated, active, retired"),
) -> list[dict[str, Any]]:
    """List strategy artifacts, optionally filtered by status."""
    reg = _get_strategy_registry()
    strategies = reg.list(status=status)
    return [
        {
            "id": s["id"],
            "name": s["name"],
            "version": s["version"],
            "status": s["status"],
            "compatibility_version": s["compatibility_version"],
            "bundle_type": s["bundle_type"],
            "created_at": s["created_at"],
        }
        for s in strategies
    ]


@app.get("/api/strategies/{strategy_id}")
def get_strategy(strategy_id: str) -> dict[str, Any]:
    """Get detailed strategy information."""
    reg = _get_strategy_registry()
    entry = reg.get(strategy_id)
    if entry is None:
        raise HTTPException(status_code=404, detail=f"Strategy not found: {strategy_id}")
    return {
        "id": entry["id"],
        "name": entry["name"],
        "version": entry["version"],
        "status": entry["status"],
        "compatibility_version": entry["compatibility_version"],
        "bundle_type": entry["bundle_type"],
        "created_at": entry["created_at"],
        "path": entry["path"],
        "spec": entry["spec"],
    }


class StrategyStatusUpdate(BaseModel):
    status: str = Field(..., description="Target status: validated, active, retired")


@app.post("/api/strategies/{strategy_id}/activate")
def update_strategy_status(strategy_id: str, body: StrategyStatusUpdate) -> dict[str, Any]:
    """Update strategy status (lifecycle transition)."""
    reg = _get_strategy_registry()
    try:
        entry = reg.update_status(strategy_id, body.status)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"id": entry["id"], "status": entry["status"], "message": f"Status updated to {entry['status']}"}


@app.post("/api/strategies/{strategy_id}/validate")
def validate_strategy_endpoint(strategy_id: str) -> dict[str, Any]:
    """Run dry-run validation on a strategy artifact."""
    reg = _get_strategy_registry()
    entry = reg.get(strategy_id)
    if entry is None:
        raise HTTPException(status_code=404, detail=f"Strategy not found: {strategy_id}")

    from mentat.inference.dry_run import validate_strategy
    result = validate_strategy(Path(entry["path"]))
    return result


# ---------------------------------------------------------------------------
# Venue discovery
# ---------------------------------------------------------------------------

@app.get("/api/venues")
def list_venues_endpoint() -> list[dict[str, Any]]:
    """List all registered venue adapters."""
    from mentat.venues.registry import list_venues as _list_venues
    return _list_venues()


# ---------------------------------------------------------------------------
# Singleton helpers: ExecutionDB, RetrainingQueue, ABTestRegistry
# ---------------------------------------------------------------------------

def _get_execution_db() -> "Any":
    """Lazy-init ExecutionDB singleton (backend handles thread safety)."""
    if not hasattr(_get_execution_db, "_instance"):
        from mentat.execution.db import ExecutionDB
        shared = _get_shared_backend()
        _get_execution_db._instance = ExecutionDB(shared)  # type: ignore[attr-defined]
        _ensure_shared_backend_shutdown()
    return _get_execution_db._instance  # type: ignore[attr-defined]


def _get_retraining_queue() -> "Any":
    """Lazy-init RetrainingQueue singleton."""
    if not hasattr(_get_retraining_queue, "_instance"):
        from mentat.execution.retraining import RetrainingQueue
        shared = _get_shared_backend()
        _get_retraining_queue._instance = RetrainingQueue(shared)  # type: ignore[attr-defined]
        _ensure_shared_backend_shutdown()
    return _get_retraining_queue._instance  # type: ignore[attr-defined]


def _get_ab_registry() -> "Any":
    """Lazy-init ABTestRegistry singleton."""
    if not hasattr(_get_ab_registry, "_instance"):
        base = os.environ.get("MENTAT_AB_TESTS_DIR", "ab_tests")
        from mentat.inference.ab_registry import ABTestRegistry
        _get_ab_registry._instance = ABTestRegistry(Path(base))  # type: ignore[attr-defined]
    return _get_ab_registry._instance  # type: ignore[attr-defined]


# ---------------------------------------------------------------------------
# Model A/B testing
# ---------------------------------------------------------------------------

class ABTestRequest(BaseModel):
    """Request to run an A/B test comparing champion vs challenger model bundles."""

    champion_model_dir: str = Field(..., description="Bundle directory name (under models/) for the champion model")
    challenger_model_dir: str = Field(..., description="Bundle directory name (under models/) for the challenger model")
    data_path: str = Field(..., description="Path to parquet data file for backtesting")
    stat_method: str = Field("paired_ttest", description="Statistical test method: 'paired_ttest' or 'bootstrap_ci'")
    alpha: float = Field(0.05, ge=0.001, le=0.5, description="Significance level")
    promotion_policy: str = Field("all", description="Promotion policy: 'all' or 'any'")
    metrics: list[str] = Field(
        default_factory=lambda: ["net_pnl", "sharpe_ratio", "max_drawdown"],
        description="Metrics to compare",
    )


@app.post("/api/ab-tests")
def run_ab_test_endpoint(req: ABTestRequest) -> dict[str, Any]:
    """Run a model A/B test comparing champion vs challenger on historical data.

    Both models are loaded from their bundle directories under MENTAT_MODELS_DIR.
    Returns statistical comparison results and saves to the AB test registry.
    """
    import pandas as pd
    from mentat.backtest.ab_test import ABTestConfig, run_ab_test
    from mentat.backtest.runner import BacktestConfig

    root = _models_dir()
    base = _base_dir()

    # Resolve model directories
    champ_dir = root / req.champion_model_dir
    chall_dir = root / req.challenger_model_dir
    if not champ_dir.is_dir():
        raise HTTPException(status_code=404, detail=f"Champion model dir not found: {req.champion_model_dir}")
    if not chall_dir.is_dir():
        raise HTTPException(status_code=404, detail=f"Challenger model dir not found: {req.challenger_model_dir}")

    # Resolve ONNX paths in each bundle dir
    champ_onnx_files = list(champ_dir.glob("*.onnx"))
    chall_onnx_files = list(chall_dir.glob("*.onnx"))
    if not champ_onnx_files:
        raise HTTPException(status_code=400, detail=f"No ONNX file in champion dir: {req.champion_model_dir}")
    if not chall_onnx_files:
        raise HTTPException(status_code=400, detail=f"No ONNX file in challenger dir: {req.challenger_model_dir}")

    champ_onnx = champ_onnx_files[0]
    chall_onnx = chall_onnx_files[0]
    champ_fc = champ_dir / f"{champ_onnx.stem}_feature_config.json"
    chall_fc = chall_dir / f"{chall_onnx.stem}_feature_config.json"

    if not champ_fc.is_file():
        raise HTTPException(status_code=400, detail=f"Feature config missing for champion: {champ_onnx.stem}")
    if not chall_fc.is_file():
        raise HTTPException(status_code=400, detail=f"Feature config missing for challenger: {chall_onnx.stem}")

    # Resolve data
    data_path = _resolve_path(req.data_path, base)
    if not data_path.is_file():
        raise HTTPException(status_code=400, detail=f"Data file not found: {req.data_path}")

    try:
        df = pd.read_parquet(data_path)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to read parquet: {e}")

    # Load feature configs and build ONNX predict functions
    try:
        with open(champ_fc) as f:
            champ_fc_data = json.load(f)
        with open(chall_fc) as f:
            chall_fc_data = json.load(f)
    except (json.JSONDecodeError, OSError) as e:
        raise HTTPException(status_code=500, detail=f"Failed to read feature configs: {e}")

    def _make_onnx_predict(onnx_path: Path, fc_data: dict[str, Any]) -> tuple[Any, list[str]]:
        """Return a predict function backed by an ONNX session."""
        try:
            import onnxruntime as rt
            import numpy as np
        except ImportError as e:
            raise HTTPException(status_code=500, detail=f"onnxruntime not available: {e}")
        sess = rt.InferenceSession(str(onnx_path))
        input_name = sess.get_inputs()[0].name
        feature_names: list[str] = fc_data.get("feature_names", [])

        def predict(X: Any) -> Any:
            X_arr = np.array(X, dtype=np.float32)
            out = sess.run(None, {input_name: X_arr})
            # Binary classifier: return probability of class 1
            prob = out[1] if len(out) > 1 else out[0]
            if hasattr(prob, "tolist"):
                prob = prob.tolist()
            if isinstance(prob, list) and len(prob) > 0 and isinstance(prob[0], list):
                return [row[1] for row in prob]
            return prob

        return predict, feature_names

    try:
        champ_predict_fn, champ_features = _make_onnx_predict(champ_onnx, champ_fc_data)
        chall_predict_fn, chall_features = _make_onnx_predict(chall_onnx, chall_fc_data)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to load ONNX models: {e}")

    config = ABTestConfig(
        champion_id=champ_onnx.stem,
        challenger_id=chall_onnx.stem,
        stat_method=req.stat_method,
        alpha=req.alpha,
        promotion_policy=req.promotion_policy,
        metrics=req.metrics,
        backtest_config=BacktestConfig(),
    )

    test_id = str(uuid4())
    try:
        result = run_ab_test(
            df,
            champion_model=None,
            challenger_model=None,
            config=config,
            test_id=test_id,
            champion_predict_fn=champ_predict_fn,
            challenger_predict_fn=chall_predict_fn,
        )
    except Exception as e:
        logger.exception("A/B test failed")
        raise HTTPException(status_code=500, detail=f"A/B test failed: {e}")

    result_dict = result.to_dict()
    result_dict["test_id"] = test_id
    result_dict["created_at"] = _now_iso8601()
    result_dict["champion_model_dir"] = req.champion_model_dir
    result_dict["challenger_model_dir"] = req.challenger_model_dir

    registry = _get_ab_registry()
    registry.scan()
    registry.save(test_id, result_dict)

    return result_dict


@app.get("/api/ab-tests")
def list_ab_tests(
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
) -> list[dict[str, Any]]:
    """List all A/B test results (newest first)."""
    registry = _get_ab_registry()
    registry.scan()
    return registry.list(limit=limit, offset=offset)


@app.get("/api/ab-tests/{test_id}")
def get_ab_test(test_id: str) -> dict[str, Any]:
    """Get a specific A/B test result by ID."""
    registry = _get_ab_registry()
    registry.scan()
    result = registry.get(test_id)
    if result is None:
        raise HTTPException(status_code=404, detail=f"A/B test not found: {test_id}")
    return result


@app.delete("/api/ab-tests/{test_id}")
def delete_ab_test(test_id: str) -> dict[str, Any]:
    """Delete a specific A/B test result."""
    registry = _get_ab_registry()
    registry.scan()
    deleted = registry.delete(test_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"A/B test not found: {test_id}")
    return {"test_id": test_id, "status": "deleted"}


# ---------------------------------------------------------------------------
# Kalshi bundle
# ---------------------------------------------------------------------------

class KalshiBundleRequest(BaseModel):
    """Request to build a Kalshi edge bundle."""

    market_meta: dict[str, Any] = Field(default_factory=dict, description="Kalshi market metadata dict")
    trades_data: list[dict[str, Any]] = Field(..., description="List of trade dicts (ticker, price, size, side, timestamp_ms, etc.)")
    output_dir: str | None = Field(None, description="Output directory for the bundle (optional, uses temp dir if omitted)")


@app.post("/api/kalshi/bundle")
def build_kalshi_bundle_endpoint(req: KalshiBundleRequest) -> dict[str, Any]:
    """Build a Kalshi edge bundle from trade data and market metadata.

    Runs the full Kalshi analysis pipeline: features, fair value, edge, classification.
    Returns bundle artifacts as a result dict.
    """
    from mentat.kalshi.bundle import build_kalshi_bundle

    use_temp = req.output_dir is None
    out_dir: Path
    if use_temp:
        tmp_ctx = tempfile.TemporaryDirectory(prefix="mentat_kalshi_")
        tmp = tmp_ctx.__enter__()
        out_dir = Path(tmp) / "bundle"
    else:
        out_dir = Path(req.output_dir or ".").resolve()

    try:
        build_kalshi_bundle(
            trade_data=req.trades_data,
            output_dir=out_dir,
            market_meta=req.market_meta or None,
        )
        # Read back artifacts
        result: dict[str, Any] = {"output_dir": str(out_dir)}
        for json_file in sorted(out_dir.glob("*.json")):
            try:
                result[json_file.stem] = json.loads(json_file.read_text())
            except (json.JSONDecodeError, OSError):
                pass
        report_path = out_dir / "report.md"
        if report_path.is_file():
            result["report"] = report_path.read_text()
    except Exception as e:
        logger.exception("Kalshi bundle build failed")
        raise HTTPException(status_code=500, detail=f"Bundle build failed: {e}")
    finally:
        if use_temp:
            try:
                tmp_ctx.__exit__(None, None, None)
            except Exception:
                pass

    return result


# ---------------------------------------------------------------------------
# Execution feedback loop
# ---------------------------------------------------------------------------

class ExecutionTradeRequest(BaseModel):
    """Request to ingest a single execution result from Crank.

    Accepts both Mentat-native field names and Crank's naming conventions:
      Crank ``quantity`` → ``size``, Crank ``fill_price`` → used as ``price``
      when ``price`` is 0, Crank ``slippage`` → ``slippage_ticks``,
      Crank ``timestamp`` (ISO string) → parsed to ``timestamp_ms``.
    Extra Crank fields (``leader_address``, ``condition_id``, ``is_shadow``)
    are preserved in ``extra_fields`` for audit but not stored in ExecutionDB.
    """

    model_config = {"extra": "allow"}

    trade_id: str
    strategy_id: str = ""
    model_id: str = ""
    venue: str = ""
    side: str = "buy"
    price: float = 0.0
    size: float = 0.0
    fee: float = 0.0
    timestamp_ms: int = 0
    market_id: str = ""
    slippage_ticks: float = 0.0
    latency_ms: float = 0.0
    settled: bool = False
    settlement_price: float | None = None
    realized_pnl: float | None = None
    model_predicted_score: float | None = None
    signal_ts_ms: int | None = None
    # Crank-native fields (optional)
    quantity: float | None = None
    fill_price: float | None = None
    slippage: float | None = None
    timestamp: str | None = None
    leader_address: str | None = None
    condition_id: str | None = None
    is_shadow: bool | None = None

    def model_post_init(self, __context: Any) -> None:
        """Reconcile Crank field names into Mentat-native fields."""
        from datetime import datetime, timezone

        # quantity → size (if size wasn't explicitly provided)
        if self.size == 0.0 and self.quantity is not None and self.quantity != 0.0:
            self.size = self.quantity
        # fill_price → price (if price wasn't explicitly provided)
        if self.price == 0.0 and self.fill_price is not None and self.fill_price != 0.0:
            self.price = self.fill_price
        # slippage → slippage_ticks
        if self.slippage_ticks == 0.0 and self.slippage is not None and self.slippage != 0.0:
            self.slippage_ticks = self.slippage
        # timestamp (ISO string) → timestamp_ms
        if self.timestamp_ms == 0 and self.timestamp:
            try:
                ts = self.timestamp.rstrip("Z") + "+00:00" if self.timestamp.endswith("Z") else self.timestamp
                dt = datetime.fromisoformat(ts)
                self.timestamp_ms = int(dt.timestamp() * 1000)
            except (ValueError, OSError):
                pass  # leave timestamp_ms as 0 if unparseable


class SettleRequest(BaseModel):
    """Request to settle a trade with final price and PnL."""

    settlement_price: float
    realized_pnl: float


@app.post("/api/execution/trades")
def ingest_execution_trade(req: ExecutionTradeRequest) -> dict[str, Any]:
    """Ingest a trade execution result from Crank.

    Stores in ExecutionDB for live-vs-backtest comparison and drift detection.
    """
    from mentat.execution.schema import ExecutionResult

    db = _get_execution_db()
    result = ExecutionResult(
        trade_id=req.trade_id,
        strategy_id=req.strategy_id,
        model_id=req.model_id,
        venue=req.venue,
        side=req.side,
        price=req.price,
        size=req.size,
        fee=req.fee,
        timestamp_ms=req.timestamp_ms,
        market_id=req.market_id,
        slippage_ticks=req.slippage_ticks,
        latency_ms=req.latency_ms,
        settled=req.settled,
        settlement_price=req.settlement_price,
        realized_pnl=req.realized_pnl,
        model_predicted_score=req.model_predicted_score,
        signal_ts_ms=req.signal_ts_ms,
    )
    try:
        db.insert_execution(result)
    except Exception as e:
        status = _db_error_status(e)
        raise HTTPException(status_code=status, detail=f"Failed to insert execution: {e}")
    return {"trade_id": req.trade_id, "status": "ingested"}


@app.patch("/api/execution/trades/{trade_id}/settle")
def settle_execution_trade(trade_id: str, req: SettleRequest) -> dict[str, Any]:
    """Settle a trade with final settlement price and realized PnL."""
    db = _get_execution_db()
    updated = db.settle_execution(trade_id, req.settlement_price, req.realized_pnl)
    if not updated:
        raise HTTPException(status_code=404, detail=f"Trade not found: {trade_id}")

    # Auto-compute attribution
    try:
        trade = db.get_execution(trade_id)
        if trade is not None:
            regime_at_trade = trade.get("regime_label")
            from mentat.execution.attribution import compute_trade_attribution
            attribution = compute_trade_attribution(
                trade,
                leader_address=trade.get("leader_address", trade.get("strategy_id", "")),
                regime_at_trade=regime_at_trade,
            )
            db.insert_attribution(attribution)
    except Exception:
        logger.warning("auto-attribution failed for trade %s", trade_id)

    return {"trade_id": trade_id, "status": "settled", "realized_pnl": req.realized_pnl}


@app.get("/api/execution/metrics/{model_id}")
def get_execution_metrics(model_id: str) -> dict[str, Any]:
    """Get aggregate live execution metrics for a model (n_trades, win_rate, total_pnl, etc.)."""
    db = _get_execution_db()
    return db.get_execution_metrics(model_id)


@app.get("/api/execution/timeline/{model_id}")
def get_execution_timeline(
    model_id: str,
    limit: int = Query(50, ge=1, le=500),
) -> list[dict[str, Any]]:
    """Get performance timeline (snapshots) for a model."""
    db = _get_execution_db()
    return db.get_timeline(model_id, limit=limit)


@app.get("/api/execution/comparison/{model_id}")
def get_live_vs_backtest(
    model_id: str,
    backtest_net_pnl: float = Query(..., description="Backtest net PnL for comparison"),
    backtest_win_rate: float | None = Query(None, description="Backtest win rate (optional)"),
) -> dict[str, Any]:
    """Compare live execution performance against backtest predictions for a model."""
    from mentat.execution.tracker import compare_live_vs_backtest

    db = _get_execution_db()
    backtest_metrics: dict[str, Any] = {"net_pnl": backtest_net_pnl}
    if backtest_win_rate is not None:
        backtest_metrics["win_rate"] = backtest_win_rate
    comparison = compare_live_vs_backtest(db, model_id, backtest_metrics)
    return comparison.to_dict()


# ---------------------------------------------------------------------------
# Drift check and retraining requests
# ---------------------------------------------------------------------------

class DriftCheckBody(BaseModel):
    """Optional body for drift check (backtest reference metrics)."""

    backtest_net_pnl: float | None = None
    strategy_id: str = ""


@app.post("/api/execution/check-drift/{model_id}")
def check_execution_drift(model_id: str, body: DriftCheckBody | None = None) -> dict[str, Any]:
    """Run live performance and prediction accuracy drift checks for a model.

    Creates a retraining request (pending human approval) if critical drift is detected.
    """
    from mentat.execution.drift_detector import run_execution_monitor_check
    from mentat.execution.retraining import maybe_trigger_retraining
    from mentat.polymarket.monitor import MonitorConfig

    db = _get_execution_db()
    queue = _get_retraining_queue()
    config = MonitorConfig()

    backtest_metrics: dict[str, Any] | None = None
    strategy_id = ""
    if body:
        strategy_id = body.strategy_id or ""
        if body.backtest_net_pnl is not None:
            backtest_metrics = {"net_pnl": body.backtest_net_pnl}

    alerts = run_execution_monitor_check(
        model_id=model_id,
        db=db,
        config=config,
        backtest_metrics=backtest_metrics,
    )

    retraining_request = maybe_trigger_retraining(
        model_id=model_id,
        strategy_id=strategy_id,
        alerts=alerts,
        queue=queue,
    )

    return {
        "model_id": model_id,
        "alerts": [a.to_dict() for a in alerts],
        "n_alerts": len(alerts),
        "retraining_request": retraining_request.to_dict() if retraining_request else None,
    }


# ---------------------------------------------------------------------------
# Execution quality attribution
# ---------------------------------------------------------------------------


@app.get("/api/execution/attribution/portfolio")
def get_portfolio_attribution(
    window_days: int = Query(30, ge=1, le=365),
) -> dict[str, Any]:
    """Portfolio-level PnL attribution across all leaders."""
    from mentat.execution.attribution import (
        TradeAttribution,
        compute_leader_attribution,
        compute_portfolio_attribution,
    )

    db = _get_execution_db()
    all_rows = db.list_attributions(limit=50000)

    if not all_rows:
        return compute_portfolio_attribution([]).to_dict()

    # Group by leader
    by_leader: dict[str, list[TradeAttribution]] = {}
    for r in all_rows:
        attr = TradeAttribution.from_dict(r)
        by_leader.setdefault(attr.leader_address, []).append(attr)

    per_leader = [
        compute_leader_attribution(attrs, addr)
        for addr, attrs in by_leader.items()
    ]

    portfolio = compute_portfolio_attribution(per_leader)
    return portfolio.to_dict()


@app.get("/api/execution/attribution/leader/{address}")
def get_leader_attribution(
    address: str,
    window_days: int = Query(30, ge=1, le=365),
) -> dict[str, Any]:
    """Aggregated PnL attribution for a leader over a time window."""
    from mentat.execution.attribution import (
        TradeAttribution,
        compute_leader_attribution,
    )

    db = _get_execution_db()
    rows = db.list_attributions(leader_address=address, limit=10000)

    if not rows:
        raise HTTPException(
            status_code=404,
            detail=f"No attributions found for leader {address}",
        )

    # Filter by window
    cutoff_iso = datetime.fromtimestamp(
        time.time() - window_days * 86400, tz=timezone.utc
    ).isoformat()
    attributions = [
        TradeAttribution.from_dict(r) for r in rows
        if r.get("attribution_ts", "") >= cutoff_iso
    ]

    if not attributions:
        raise HTTPException(
            status_code=404,
            detail=f"No attributions found for leader {address} in last {window_days} days",
        )

    leader_attr = compute_leader_attribution(attributions, address)
    return leader_attr.to_dict()


@app.get("/api/execution/attribution/{trade_id}")
def get_trade_attribution(trade_id: str) -> dict[str, Any]:
    """Get PnL attribution for a single settled trade."""
    db = _get_execution_db()
    attr = db.get_attribution(trade_id)
    if attr is not None:
        return attr

    # Compute on-demand if trade exists but attribution doesn't
    trade = db.get_execution(trade_id)
    if trade is None:
        raise HTTPException(status_code=404, detail=f"Trade {trade_id} not found")
    if not trade.get("settled"):
        raise HTTPException(status_code=400, detail=f"Trade {trade_id} not yet settled")

    # Enrich with on-chain fee if blockchain data is available
    try:
        from mentat.research.attribution_bridge import enrich_trade_with_onchain_fee
        from mentat.research.adapters.normalize import normalize_blockchain_trades
        from mentat.research.indexers.polymarket.models import BlockchainTrade
        # Look up blockchain trades for this market (best-effort)
        enriched_trade = trade  # fallback: use as-is
    except ImportError:
        enriched_trade = trade

    from mentat.execution.attribution import compute_trade_attribution
    attribution = compute_trade_attribution(
        enriched_trade,
        leader_address=trade.get("leader_address", trade.get("strategy_id", "")),
    )
    db.insert_attribution(attribution)
    return attribution.to_dict()


# ---------------------------------------------------------------------------
# Cross-venue portfolio
# ---------------------------------------------------------------------------


class CrossVenueOptimizeRequest(BaseModel):
    """Request to optimize a cross-venue portfolio."""

    venue_caches: dict[str, list[str]] = Field(
        ...,
        description="Mapping of venue_name → list of leader addresses (must be in cache)",
    )
    max_correlation: float = Field(0.7, description="Max pairwise correlation")
    min_quality: float = Field(50.0, description="Min quality score")
    max_family_pct: float = Field(0.50, description="Max family concentration")
    max_venue_pct: float = Field(0.60, description="Max venue concentration")
    budget_usd: float = Field(100_000.0, description="Total budget in USD")
    min_leaders: int = Field(5, description="Min leaders for SLSQP")
    min_trades_per_leader: int = Field(20, description="Min trades to qualify")


_CROSS_VENUE_PORTFOLIO: dict[str, Any] | None = None


@app.post("/api/portfolio/cross-venue/optimize")
def cross_venue_portfolio_optimize(req: CrossVenueOptimizeRequest) -> dict[str, Any]:
    """Optimize a multi-leader portfolio across venues."""
    global _CROSS_VENUE_PORTFOLIO

    from mentat.polymarket.cross_venue_portfolio import (
        CrossVenueConstraints,
        build_cross_venue_cache,
        filter_cross_venue_leaders,
        optimize_cross_venue_portfolio,
    )

    # Build venue caches from existing polymarket cache
    # For now, all venues use the same _POLYMARKET_CACHE structure
    venue_caches: dict[str, dict[str, dict[str, Any]]] = {}
    missing = []
    for venue, addresses in req.venue_caches.items():
        venue_caches[venue] = {}
        for addr in addresses:
            if addr in _POLYMARKET_CACHE:
                venue_caches[venue][addr] = _POLYMARKET_CACHE[addr]
            else:
                missing.append(f"{venue}:{addr}")

    if missing:
        raise HTTPException(
            status_code=404,
            detail=f"No analysis cached for: {', '.join(missing[:10])}",
        )

    constraints = CrossVenueConstraints(
        max_correlation=req.max_correlation,
        min_quality=req.min_quality,
        max_family_pct=req.max_family_pct,
        max_venue_pct=req.max_venue_pct,
        budget_usd=req.budget_usd,
        min_leaders=req.min_leaders,
        min_trades_per_leader=req.min_trades_per_leader,
    )

    entries = build_cross_venue_cache(venue_caches)
    included, excluded = filter_cross_venue_leaders(entries, constraints)
    allocation = optimize_cross_venue_portfolio(included, constraints)

    result = allocation.to_dict()
    result["_optimized_at"] = datetime.now(timezone.utc).isoformat()
    result["_venues"] = list(req.venue_caches.keys())
    result["excluded"] = [e.to_dict() for e in excluded]
    _CROSS_VENUE_PORTFOLIO = result
    return result


@app.get("/api/portfolio/cross-venue/current")
def cross_venue_portfolio_current() -> dict[str, Any]:
    """Get the most recently optimized cross-venue portfolio."""
    if _CROSS_VENUE_PORTFOLIO is None:
        raise HTTPException(
            status_code=404,
            detail="No cross-venue portfolio optimized yet.",
        )
    return _CROSS_VENUE_PORTFOLIO


# ---------------------------------------------------------------------------
# Leader discovery pipeline
# ---------------------------------------------------------------------------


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
    return _get_discovery_pipeline._instance


@app.post("/api/discovery/scan")
def discovery_scan() -> dict[str, Any]:
    """Trigger a manual leader discovery scan."""
    pipeline = _get_discovery_pipeline()
    status = pipeline.run_scan()
    return status.to_dict()


@app.get("/api/discovery/status")
def discovery_status() -> dict[str, Any]:
    """Get current discovery pipeline status."""
    pipeline = _get_discovery_pipeline()
    return pipeline.status.to_dict()


@app.get("/api/discovery/candidates")
def discovery_candidates(
    min_quality: float = Query(0.0, ge=0.0),
    limit: int = Query(100, ge=1, le=1000),
) -> list[dict[str, Any]]:
    """List discovered leader candidates."""
    pipeline = _get_discovery_pipeline()
    candidates = pipeline.candidates
    if min_quality > 0:
        candidates = [c for c in candidates if c.quality_score >= min_quality]
    return [c.to_dict() for c in candidates[:limit]]


# ---------------------------------------------------------------------------
# Migration tracker
# ---------------------------------------------------------------------------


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
    return _get_migration_tracker._instance


@app.post("/api/migration/scan")
def migration_scan(
    address: str = Query(..., description="Leader wallet address to scan"),
    portfolio_usd: float | None = Query(None, description="Known portfolio value in USD"),
    fleet: bool = Query(False, description="Enable recursive fleet detection"),
) -> dict[str, Any]:
    """Scan a leader wallet for fund migrations and alias detection."""
    tracker = _get_migration_tracker()
    if fleet:
        result = tracker.scan_fleet(address, portfolio_usd=portfolio_usd)
        return result.to_dict()
    result = tracker.scan_leader(address, portfolio_usd=portfolio_usd)
    return result.to_dict()


@app.get("/api/migration/aliases")
def migration_aliases(
    address: str = Query(..., description="Leader address to look up aliases for"),
) -> list[dict[str, Any]]:
    """Get known aliases for a leader address."""
    tracker = _get_migration_tracker()
    if tracker._db is None:
        return []
    aliases = tracker._db.get_aliases(address)
    return [a.to_dict() for a in aliases]


# ---------------------------------------------------------------------------
# Rebalancing reactor
# ---------------------------------------------------------------------------


def _get_rebalancing_reactor() -> Any:
    """Lazy-init rebalancing reactor singleton."""
    if not hasattr(_get_rebalancing_reactor, "_instance"):
        from mentat.polymarket.rebalancing import RebalancingReactor
        shared = _get_shared_backend()
        _get_rebalancing_reactor._instance = RebalancingReactor(  # type: ignore[attr-defined]
            backend=shared,
        )
        _ensure_shared_backend_shutdown()
    return _get_rebalancing_reactor._instance


@app.get("/api/rebalancing/status")
def rebalancing_status() -> dict[str, Any]:
    """Get rebalancing reactor status."""
    reactor = _get_rebalancing_reactor()
    return reactor.get_status()


@app.get("/api/rebalancing/history")
def rebalancing_history(
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    trigger_type: str | None = Query(None),
) -> list[dict[str, Any]]:
    """Get recent rebalance history.

    Supports pagination via ``limit``/``offset`` and optional filtering by
    ``trigger_type`` (e.g. ``regime_change``, ``drift_alert``).
    """
    reactor = _get_rebalancing_reactor()
    return reactor.get_history(limit=limit, offset=offset, trigger_type=trigger_type)


class RebalanceConfigUpdate(BaseModel):
    """Update rebalancing reactor configuration."""
    cooldown_seconds: float | None = None
    enabled: bool | None = None
    auto_execute: bool | None = None
    min_weight_shift: float | None = None


@app.post("/api/rebalancing/configure")
def rebalancing_configure(req: RebalanceConfigUpdate) -> dict[str, Any]:
    """Update rebalancing reactor configuration."""
    reactor = _get_rebalancing_reactor()
    updates = {k: v for k, v in req.model_dump().items() if v is not None}
    return reactor.configure(**updates)


@app.post("/api/rebalancing/start")
def rebalancing_start() -> dict[str, Any]:
    """Start the rebalancing reactor background thread."""
    reactor = _get_rebalancing_reactor()
    reactor.start()
    return reactor.get_status()


@app.post("/api/rebalancing/stop")
def rebalancing_stop() -> dict[str, Any]:
    """Stop the rebalancing reactor background thread."""
    reactor = _get_rebalancing_reactor()
    reactor.stop()
    return reactor.get_status()


# ---------------------------------------------------------------------------
# Portfolio performance tracker
# ---------------------------------------------------------------------------


def _get_portfolio_tracker() -> Any:
    """Lazy-init portfolio tracker singleton."""
    if not hasattr(_get_portfolio_tracker, "_instance"):
        from mentat.polymarket.portfolio_tracker import PortfolioTracker
        shared = _get_shared_backend()
        _get_portfolio_tracker._instance = PortfolioTracker(  # type: ignore[attr-defined]
            backend=shared,
        )
        _ensure_shared_backend_shutdown()
    return _get_portfolio_tracker._instance


@app.get("/api/portfolio/history")
def portfolio_history(
    limit: int = Query(50, ge=1, le=500),
) -> list[dict[str, Any]]:
    """Get historical portfolio snapshots."""
    tracker = _get_portfolio_tracker()
    return tracker.get_history(limit=limit)


@app.get("/api/portfolio/performance")
def portfolio_performance() -> dict[str, Any]:
    """Get aggregated portfolio performance metrics."""
    tracker = _get_portfolio_tracker()
    return tracker.get_performance().to_dict()


# ---------------------------------------------------------------------------
# Copy-trading backtester
# ---------------------------------------------------------------------------


class CopyTradingBacktestRequest(BaseModel):
    """Request body for copy-trading backtest."""
    leader_streams: list[dict[str, Any]]
    starting_equity: float = 100_000.0
    rebalance_every_n_trades: int = 50
    min_quality: float = 40.0
    min_trades_per_leader: int = 10
    max_venue_pct: float = 0.60
    max_weight_per_leader: float = 0.15
    fee_adjusted: bool = True
    include_slippage: bool = True
    allocation_method: str = "edge_weighted"
    # Execution friction modeling
    gate_rejection_rate: float = 0.0
    latency_decay_enabled: bool = False
    regime_sizing_enabled: bool = False
    drawdown_throttle_enabled: bool = False
    drawdown_threshold_pct: float = 0.05
    drawdown_floor_pct: float = 0.10
    drawdown_max_pct: float = 0.30


@app.post("/api/backtest/copy-trading")
def backtest_copy_trading(req: CopyTradingBacktestRequest) -> dict[str, Any]:
    """Run a copy-trading portfolio backtest.

    Replays historical leader trade streams through the discovery →
    portfolio → rebalancing pipeline in simulation.
    """
    from mentat.backtest.copy_trading import (
        CopyTradingBacktestConfig,
        LeaderTradeStream,
        run_copy_trading_backtest,
    )

    streams = []
    for ls_data in req.leader_streams:
        streams.append(LeaderTradeStream(
            address=ls_data.get("address", "unknown"),
            venue=ls_data.get("venue", "polymarket"),
            trades=ls_data.get("trades", []),
            quality_score=ls_data.get("quality_score", 50.0),
            fee_rate=ls_data.get("fee_rate", 0.02),
            temporal_arb_class=ls_data.get("temporal_arb_class", "robust"),
        ))

    config = CopyTradingBacktestConfig(
        starting_equity=req.starting_equity,
        rebalance_every_n_trades=req.rebalance_every_n_trades,
        min_quality=req.min_quality,
        min_trades_per_leader=req.min_trades_per_leader,
        max_venue_pct=req.max_venue_pct,
        max_weight_per_leader=req.max_weight_per_leader,
        fee_adjusted=req.fee_adjusted,
        include_slippage=req.include_slippage,
        allocation_method=req.allocation_method,
        gate_rejection_rate=req.gate_rejection_rate,
        latency_decay_enabled=req.latency_decay_enabled,
        regime_sizing_enabled=req.regime_sizing_enabled,
        drawdown_throttle_enabled=req.drawdown_throttle_enabled,
        drawdown_threshold_pct=req.drawdown_threshold_pct,
        drawdown_floor_pct=req.drawdown_floor_pct,
        drawdown_max_pct=req.drawdown_max_pct,
    )

    result = run_copy_trading_backtest(streams, config)
    return result.to_dict()


# ---------------------------------------------------------------------------
# Retraining
# ---------------------------------------------------------------------------


class CreateRetrainingBody(BaseModel):
    """Body for creating a retraining request manually."""

    model_id: str = Field(..., description="Model ID to retrain")
    strategy_id: str = Field("", description="Associated strategy ID")
    reason: str = Field("manual", description="Reason: performance_degradation, prediction_drift, consecutive_losses, manual")
    priority: str = Field("normal", description="Priority: low, normal, high, critical")
    details: dict[str, Any] = Field(default_factory=dict, description="Additional details/context")


@app.post("/api/retraining/requests")
def create_retraining_request(body: CreateRetrainingBody) -> dict[str, Any]:
    """Create a retraining request (pending human approval).

    This is the standalone create endpoint for external callers (e.g. Crank)
    to request retraining when local drift is detected.
    """
    from mentat.execution.retraining import RetrainingRequest

    queue = _get_retraining_queue()
    request = RetrainingRequest(
        request_id=str(uuid4()),
        model_id=body.model_id,
        strategy_id=body.strategy_id,
        reason=body.reason,
        priority=body.priority,
        details=body.details,
    )
    queue.submit(request)
    return request.to_dict()


@app.get("/api/retraining/requests")
def list_retraining_requests(
    status: str | None = Query(None, description="Filter by status: pending_approval, approved, rejected, completed, failed"),
    model_id: str | None = Query(None, description="Filter by model_id"),
    limit: int = Query(50, ge=1, le=500),
) -> list[dict[str, Any]]:
    """List retraining requests, optionally filtered by status and model_id."""
    queue = _get_retraining_queue()
    return queue.list_requests(status=status, model_id=model_id, limit=limit)


class ApproveRetrainingBody(BaseModel):
    """Optional body for approving a retraining request."""

    approved_by: str = "human"


@app.post("/api/retraining/requests/{request_id}/approve")
def approve_retraining_request(request_id: str, body: ApproveRetrainingBody | None = None) -> dict[str, Any]:
    """Approve a pending retraining request. Only pending_approval requests can be approved."""
    queue = _get_retraining_queue()
    approved_by = (body.approved_by if body else None) or "human"
    approved = queue.approve(request_id, approved_by=approved_by)
    if not approved:
        raise HTTPException(
            status_code=404,
            detail=f"Retraining request not found or not in pending_approval state: {request_id}",
        )
    entry = queue.get(request_id)
    return entry or {"request_id": request_id, "status": "approved"}


@app.post("/api/retraining/requests/{request_id}/reject")
def reject_retraining_request(request_id: str) -> dict[str, Any]:
    """Reject a pending retraining request."""
    queue = _get_retraining_queue()
    rejected = queue.reject(request_id)
    if not rejected:
        raise HTTPException(
            status_code=404,
            detail=f"Retraining request not found or not in pending_approval state: {request_id}",
        )
    entry = queue.get(request_id)
    return entry or {"request_id": request_id, "status": "rejected"}


# ---------------------------------------------------------------------------
# Strategy A/B roles
# ---------------------------------------------------------------------------

class ABRoleRequest(BaseModel):
    """Request to set A/B role on a strategy."""

    role: str = Field(..., description="A/B role: 'champion', 'challenger', or 'none'")


@app.post("/api/strategies/{strategy_id}/ab-role")
def set_strategy_ab_role(strategy_id: str, body: ABRoleRequest) -> dict[str, Any]:
    """Set A/B testing role (champion/challenger/none) for a strategy.

    Persists ab_role to strategy_spec.json on disk.
    """
    reg = _get_strategy_registry()
    try:
        entry = reg.set_ab_role(strategy_id, body.role)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {
        "id": entry["id"],
        "ab_role": entry.get("ab_role"),
        "message": f"ab_role set to {body.role}",
    }


@app.get("/api/strategies/ab-roles")
def list_strategies_by_ab_role(
    role: str | None = Query(None, description="Filter by role: champion or challenger"),
) -> list[dict[str, Any]]:
    """List strategies filtered by A/B role.

    If role is omitted, returns all strategies that have an ab_role set.
    """
    reg = _get_strategy_registry()
    if role:
        entries = reg.list_by_role(role)
    else:
        # Return all that have any ab_role
        all_entries = reg.list()
        entries = [e for e in all_entries if e.get("ab_role")]
    return [
        {
            "id": e["id"],
            "name": e["name"],
            "version": e["version"],
            "status": e["status"],
            "ab_role": e.get("ab_role"),
            "bundle_type": e["bundle_type"],
            "created_at": e["created_at"],
        }
        for e in entries
    ]


# ---------------------------------------------------------------------------
# Volatility regime forecasting (Phase 5c — M10)
# ---------------------------------------------------------------------------

def _get_vol_forecast_service() -> Any:
    """Lazy-init VolTransitionService singleton."""
    if not hasattr(_get_vol_forecast_service, "_instance"):
        from mentat.forecasting.vol_transition_service import VolTransitionService
        ttl = int(os.environ.get("MENTAT_VOL_FORECAST_TTL", "3600"))
        _get_vol_forecast_service._instance = VolTransitionService(  # type: ignore[attr-defined]
            _artifacts_dir(), ttl_seconds=ttl,
        )
    return _get_vol_forecast_service._instance  # type: ignore[attr-defined]


class VolTransitionPredictRequest(BaseModel):
    """Request to predict next regime transition."""

    features: list[float] = Field(..., description="Current feature values")
    feature_names: list[str] | None = Field(None, description="Feature names (for validation)")
    current_regime: int = Field(..., description="Current regime ID")


@app.post("/api/forecasting/vol-transition/predict")
def vol_transition_predict(req: VolTransitionPredictRequest) -> dict[str, Any]:
    """Predict next-regime transition probabilities from current features + regime."""
    svc = _get_vol_forecast_service()
    if not svc.loaded:
        if not svc.load_model():
            raise HTTPException(status_code=503, detail="No vol transition model available. Build a VOL_TRANSITION bundle first.")
    try:
        return svc.predict(req.features, req.current_regime, req.feature_names)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e))


@app.get("/api/forecasting/vol-transition/calibration")
def vol_transition_calibration() -> dict[str, Any]:
    """Return calibration metrics for the loaded vol transition model."""
    svc = _get_vol_forecast_service()
    if not svc.loaded:
        if not svc.load_model():
            raise HTTPException(status_code=503, detail="No vol transition model available.")
    try:
        return svc.calibration()
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e))


@app.get("/api/forecasting/vol-transition/status")
def vol_transition_status() -> dict[str, Any]:
    """Return vol transition model status (loaded, stale, missing)."""
    svc = _get_vol_forecast_service()
    return svc.status()


@app.post("/api/forecasting/vol-transition/reload")
def vol_transition_reload() -> dict[str, Any]:
    """Force reload the vol transition model from the latest bundle."""
    svc = _get_vol_forecast_service()
    success = svc.load_model()
    if not success:
        raise HTTPException(status_code=503, detail="No vol transition model found to reload.")
    return svc.status()


# ---------------------------------------------------------------------------
# Market microstructure analysis (Phase 5c — M12)
# ---------------------------------------------------------------------------

class KyleLambdaRequest(BaseModel):
    """Request to estimate Kyle's lambda from order flow data."""

    prices: list[float] = Field(..., description="Array of mid-prices or trade prices")
    volumes: list[float] = Field(..., description="Array of trade volumes (unsigned)")
    sides: list[float] | None = Field(None, description="Trade signs (+1 buy, -1 sell). Inferred via tick rule if omitted.")
    min_observations: int = Field(30, ge=10, description="Minimum observations for valid estimation")


@app.post("/api/microstructure/kyle-lambda")
def estimate_kyle_lambda_endpoint(req: KyleLambdaRequest) -> dict[str, Any]:
    """Estimate Kyle's lambda (price impact coefficient) from order flow data."""
    import numpy as np
    from mentat.microstructure.kyle_lambda import estimate_kyle_lambda

    try:
        result = estimate_kyle_lambda(
            np.array(req.prices),
            np.array(req.volumes),
            np.array(req.sides) if req.sides else None,
            min_observations=req.min_observations,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    return {
        "lambda_estimate": result.lambda_estimate,
        "r_squared": result.r_squared,
        "t_statistic": result.t_statistic,
        "n_observations": result.n_observations,
        "intercept": result.intercept,
        "std_error": result.std_error,
    }


class LiquidityScoreRequest(BaseModel):
    """Request to compute a composite liquidity score."""

    spread_ticks: float = Field(..., description="Current bid-ask spread in ticks (cents)")
    bid_depth_5: float = Field(..., description="Total bid depth at top 5 levels")
    ask_depth_5: float = Field(..., description="Total ask depth at top 5 levels")
    spread_benchmark_ticks: float = Field(2.0, description="Benchmark spread for scoring in ticks")
    depth_benchmark: float = Field(10000.0, description="Benchmark depth for scoring")


@app.post("/api/microstructure/liquidity-score")
def compute_liquidity_score_endpoint(req: LiquidityScoreRequest) -> dict[str, Any]:
    """Compute a composite liquidity score (0-100) from market conditions."""
    from mentat.microstructure.liquidity import compute_liquidity_score

    result = compute_liquidity_score(
        req.spread_ticks,
        req.bid_depth_5,
        req.ask_depth_5,
        spread_benchmark_ticks=req.spread_benchmark_ticks,
        depth_benchmark=req.depth_benchmark,
    )

    return {
        "score": result.score,
        "grade": result.grade,
        "spread_component": result.spread_component,
        "depth_component": result.depth_component,
        "imbalance_component": result.imbalance_component,
        "resilience_component": result.resilience_component,
    }


class SlippagePredictRequest(BaseModel):
    """Request to predict slippage for a trade."""

    order_size: float = Field(..., description="Size of the order")
    spread_ticks: float = Field(..., description="Current bid-ask spread in ticks (cents)")
    depth: float = Field(..., description="Current market depth")
    volatility: float = Field(..., description="Current realized volatility")
    model_coefficients: dict[str, float] = Field(..., description="Calibrated model coefficients")
    model_mae_ticks: float = Field(0.5, description="Model MAE in ticks (for CI)")


@app.post("/api/microstructure/slippage-predict")
def predict_slippage_endpoint(req: SlippagePredictRequest) -> dict[str, Any]:
    """Predict slippage for a trade using a calibrated model."""
    from mentat.microstructure.slippage import SlippageModelResult, predict_slippage

    model = SlippageModelResult(
        coefficients=req.model_coefficients,
        r_squared=0.0,
        mae_ticks=req.model_mae_ticks,
        n_observations=0,
    )

    result = predict_slippage(
        model,
        req.order_size,
        req.spread_ticks,
        req.depth,
        req.volatility,
    )

    return {
        "predicted_slippage_ticks": result.predicted_slippage_ticks,
        "confidence_interval": list(result.confidence_interval),
        "risk_level": result.risk_level,
    }


# ---------------------------------------------------------------------------
# Microstructure: slippage calibration & rolling Kyle's lambda (M12 completion)
# ---------------------------------------------------------------------------

class SlippageCalibrateRequest(BaseModel):
    """Request to calibrate a slippage model from observed data."""

    order_sizes: list[float] = Field(..., min_length=20, description="Observed order sizes")
    spreads_ticks: list[float] = Field(..., min_length=20, description="Bid-ask spread in ticks (cents)")
    depths: list[float] = Field(..., min_length=20, description="Market depth at time of trade")
    volatilities: list[float] = Field(..., min_length=20, description="Realized volatility")
    actual_slippage_ticks: list[float] = Field(..., min_length=20, description="Observed slippage in ticks (cents)")


@app.post("/api/microstructure/slippage-calibrate")
def slippage_calibrate_endpoint(req: SlippageCalibrateRequest) -> dict[str, Any]:
    """Calibrate a slippage model from observed trade data."""
    import numpy as np

    from mentat.microstructure.slippage import calibrate_slippage_model

    arrays = [req.order_sizes, req.spreads_ticks, req.depths, req.volatilities, req.actual_slippage_ticks]
    lengths = [len(a) for a in arrays]
    if len(set(lengths)) != 1:
        raise HTTPException(status_code=400, detail=f"All arrays must have the same length, got {lengths}")

    try:
        result = calibrate_slippage_model(
            np.array(req.order_sizes),
            np.array(req.spreads_ticks),
            np.array(req.depths),
            np.array(req.volatilities),
            np.array(req.actual_slippage_ticks),
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    return {
        "coefficients": result.coefficients,
        "r_squared": result.r_squared,
        "mae_ticks": result.mae_ticks,
        "n_observations": result.n_observations,
        "feature_names": result.feature_names,
    }


class RollingKyleLambdaRequest(BaseModel):
    """Request to compute rolling Kyle's lambda."""

    prices: list[float] = Field(..., min_length=2, description="Price series")
    volumes: list[float] = Field(..., min_length=2, description="Volume series")
    sides: list[float] | None = Field(None, description="Trade sides (-1/+1); inferred if omitted")
    window: int = Field(100, ge=2, description="Rolling window size")
    min_observations: int = Field(30, ge=2, description="Minimum observations per window")


@app.post("/api/microstructure/rolling-kyle-lambda")
def rolling_kyle_lambda_endpoint(req: RollingKyleLambdaRequest) -> list[dict[str, Any]]:
    """Compute Kyle's lambda over a rolling window."""
    import numpy as np

    from mentat.microstructure.kyle_lambda import rolling_kyle_lambda

    if len(req.prices) != len(req.volumes):
        raise HTTPException(status_code=400, detail="prices and volumes must have the same length")
    if req.sides is not None and len(req.sides) != len(req.prices):
        raise HTTPException(status_code=400, detail="sides must have the same length as prices")
    if len(req.prices) > 10_000:
        raise HTTPException(status_code=400, detail="Input exceeds 10,000 points limit")

    try:
        results = rolling_kyle_lambda(
            np.array(req.prices),
            np.array(req.volumes),
            sides=np.array(req.sides) if req.sides is not None else None,
            window=req.window,
            min_observations=req.min_observations,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

    return results


# ---------------------------------------------------------------------------
# Inference Job API (unblocks M13 — Strategy Inference UI)
# ---------------------------------------------------------------------------

class InferenceJobRequest(BaseModel):
    """Request to submit a strategy inference job."""

    trade_data_path: str = Field(..., description="Path to trade data CSV/JSON/Parquet")
    name: str | None = Field(None, description="Optional job name")
    alpha: float = Field(0.05, gt=0, lt=1, description="Significance level")
    run_rules: bool = Field(True, description="Run rule extraction")
    run_validation: bool = Field(True, description="Run walk-forward validation")
    n_folds: int = Field(5, ge=2, description="Number of CV folds")
    max_depth: int = Field(4, ge=1, description="Max decision tree depth")
    n_placebo_shuffles: int = Field(100, ge=10, description="Number of placebo shuffles")
    max_delay_steps: int = Field(10, ge=1, description="Max delay steps for latency sensitivity")
    random_state: int = Field(42, description="Random seed")
    output_dir: str | None = Field(None, description="Custom output directory")


@app.post("/api/inference/jobs")
def submit_inference_job(req: InferenceJobRequest) -> dict[str, Any]:
    """Submit a strategy inference job: runs build_strategy_inference_bundle synchronously."""
    import time as _time
    from mentat.api.prometheus import INFERENCE_COUNT, TRAINING_DURATION
    from mentat.inference.bundle import build_strategy_inference_bundle

    INFERENCE_COUNT.inc()
    _t0 = _time.monotonic()

    # Validate path exists
    base = _base_dir()
    trade_path = _resolve_path(req.trade_data_path, base)
    if not trade_path.is_file():
        raise HTTPException(status_code=400, detail=f"Trade data file not found: {req.trade_data_path}")

    job_id = uuid4().hex[:12]
    out_dir = Path(req.output_dir) if req.output_dir else (_artifacts_dir() / f"inference_{job_id}")
    out_dir.mkdir(parents=True, exist_ok=True)

    job: dict[str, Any] = {
        "id": job_id,
        "status": "running",
        "name": req.name or f"inference_{job_id}",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "request": req.model_dump(),
    }

    try:
        bundle_path = build_strategy_inference_bundle(
            trade_data_path=trade_path,
            output_dir=out_dir,
            name=req.name,
            alpha=req.alpha,
            run_rules=req.run_rules,
            run_validation=req.run_validation,
            n_folds=req.n_folds,
            max_depth=req.max_depth,
            n_placebo_shuffles=req.n_placebo_shuffles,
            max_delay_steps=req.max_delay_steps,
            random_state=req.random_state,
        )

        # Read summary from bundle artifacts
        account_stats: dict[str, Any] = {}
        hyp_results: dict[str, Any] = {}
        stats_path = bundle_path / "account_stats.json"
        hyp_path = bundle_path / "hypothesis_results.json"
        if stats_path.is_file():
            account_stats = json.loads(stats_path.read_text())
        if hyp_path.is_file():
            hyp_results = json.loads(hyp_path.read_text())

        job["status"] = "completed"
        job["bundle_path"] = str(bundle_path)
        job["n_trades"] = account_stats.get("n_trades")
        job["win_rate"] = account_stats.get("win_rate")
        job["n_significant"] = hyp_results.get("n_significant")
        job["account_stats"] = account_stats
        job["hypothesis_results"] = hyp_results

    except Exception as e:
        job["status"] = "failed"
        job["error"] = str(e)
        logger.exception("Inference job %s failed", job_id)

    TRAINING_DURATION.labels(stage="inference_bundle").observe(_time.monotonic() - _t0)
    _inference_store.insert(job_id, job)
    return job


@app.get("/api/inference/jobs")
def list_inference_jobs() -> list[dict[str, Any]]:
    """List inference jobs (newest first). Returns summary fields."""
    return [
        {
            "id": job["id"],
            "status": job["status"],
            "name": job.get("name"),
            "created_at": job.get("created_at"),
            "n_trades": job.get("n_trades"),
            "win_rate": job.get("win_rate"),
            "n_significant": job.get("n_significant"),
        }
        for job in _inference_store.list_jobs()
    ]


@app.get("/api/inference/jobs/{job_id}")
def get_inference_job(job_id: str) -> dict[str, Any]:
    """Get full detail for an inference job."""
    job = _inference_store.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Inference job not found: {job_id}")
    return job


@app.post("/api/inference/jobs/{job_id}/promote")
def promote_inference_job(job_id: str) -> dict[str, Any]:
    """Promote a completed inference job to a strategy artifact bundle."""
    from mentat.inference.artifact import build_strategy_artifact_bundle

    job = _inference_store.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Inference job not found: {job_id}")
    if job.get("status") != "completed":
        raise HTTPException(status_code=400, detail="Only completed jobs can be promoted")

    req_data = job.get("request", {})
    base = _base_dir()
    trade_path = _resolve_path(req_data["trade_data_path"], base)

    artifact_dir = _artifacts_dir() / f"strategy_artifact_{job_id}"
    artifact_dir.mkdir(parents=True, exist_ok=True)

    try:
        artifact_path = build_strategy_artifact_bundle(
            trade_data_path=trade_path,
            output_dir=artifact_dir,
            name=req_data.get("name"),
            alpha=req_data.get("alpha", 0.05),
            n_folds=req_data.get("n_folds", 5),
            max_depth=req_data.get("max_depth", 4),
            n_placebo_shuffles=req_data.get("n_placebo_shuffles", 100),
            max_delay_steps=req_data.get("max_delay_steps", 10),
            random_state=req_data.get("random_state", 42),
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Promotion failed: {e}")

    job["artifact_path"] = str(artifact_path)
    _inference_store.insert(job_id, job)

    return {"job_id": job_id, "artifact_path": str(artifact_path), "status": "promoted"}


# ---------------------------------------------------------------------------
# Ruin Analysis API (unblocks M15 — Ruin UI)
# ---------------------------------------------------------------------------

class RuinAnalyzeRequest(BaseModel):
    """Request to run a ruin analysis."""

    trade_pnls: list[float] = Field(..., min_length=2, description="List of per-trade PnLs")
    name: str | None = Field(None, description="Optional job name")
    starting_equity: float = Field(100_000.0, gt=0, description="Starting equity")
    n_runs: int = Field(1000, ge=10, description="Number of Monte Carlo runs")
    block_length: int = Field(5, ge=1, description="Block bootstrap length")
    ruin_threshold: float = Field(0.5, gt=0, lt=1, description="Ruin threshold (fraction of equity)")
    fractions: list[float] | None = Field(None, description="Custom position fractions to evaluate")
    scenarios: list[dict[str, Any]] | None = Field(None, description="Stress-test scenarios")
    seed: int = Field(42, description="Random seed")
    output_dir: str | None = Field(None, description="Custom output directory")


@app.post("/api/ruin/analyze")
def submit_ruin_analysis(req: RuinAnalyzeRequest) -> dict[str, Any]:
    """Submit a ruin analysis job: runs build_ruin_bundle synchronously."""
    from mentat.backtest.ruin import build_ruin_bundle

    job_id = uuid4().hex[:12]
    out_dir = Path(req.output_dir) if req.output_dir else (_artifacts_dir() / f"ruin_{job_id}")
    out_dir.mkdir(parents=True, exist_ok=True)

    job: dict[str, Any] = {
        "id": job_id,
        "status": "running",
        "name": req.name or f"ruin_{job_id}",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "request": req.model_dump(),
    }

    try:
        kwargs: dict[str, Any] = {
            "trade_pnls": req.trade_pnls,
            "output_dir": out_dir,
            "starting_equity": req.starting_equity,
            "n_runs": req.n_runs,
            "block_length": req.block_length,
            "ruin_threshold": req.ruin_threshold,
            "seed": req.seed,
        }
        if req.name:
            kwargs["name"] = req.name
        if req.fractions is not None:
            kwargs["fractions"] = req.fractions
        if req.scenarios is not None:
            kwargs["scenarios"] = req.scenarios

        bundle_path = build_ruin_bundle(**kwargs)

        # Read ruin curve summary
        ruin_curve: dict[str, Any] = {}
        curve_path = bundle_path / "ruin_curve.json"
        if curve_path.is_file():
            ruin_curve = json.loads(curve_path.read_text())

        trade_stats = ruin_curve.get("trade_stats", {})
        sizing_bands = ruin_curve.get("sizing_bands", {})

        job["status"] = "completed"
        job["bundle_path"] = str(bundle_path)
        job["n_trades"] = trade_stats.get("n_trades")
        job["moderate_fraction"] = sizing_bands.get("moderate")
        job["ruin_curve"] = ruin_curve

    except Exception as e:
        job["status"] = "failed"
        job["error"] = str(e)
        logger.exception("Ruin analysis job %s failed", job_id)

    _ruin_store.insert(job_id, job)
    return job


@app.get("/api/ruin/jobs")
def list_ruin_jobs() -> list[dict[str, Any]]:
    """List ruin analysis jobs (newest first). Returns summary fields."""
    return [
        {
            "id": job["id"],
            "status": job["status"],
            "name": job.get("name"),
            "created_at": job.get("created_at"),
            "n_trades": job.get("n_trades"),
            "moderate_fraction": job.get("moderate_fraction"),
        }
        for job in _ruin_store.list_jobs()
    ]


@app.get("/api/ruin/jobs/{job_id}")
def get_ruin_job(job_id: str) -> dict[str, Any]:
    """Get full detail for a ruin analysis job."""
    job = _ruin_store.get(job_id)
    if not job:
        raise HTTPException(status_code=404, detail=f"Ruin job not found: {job_id}")
    return job


# ---------------------------------------------------------------------------
# Generic artifact file serving (for Crank Control bundle browsers)
# ---------------------------------------------------------------------------

@app.get("/api/artifacts/{bundle_name}/files/{filename}")
def get_artifact_file(bundle_name: str, filename: str) -> dict[str, Any]:
    """Serve a JSON file from an artifact bundle directory. Only .json files allowed."""
    # Security: reject path traversal
    for part in (bundle_name, filename):
        if ".." in part or "/" in part or "\\" in part:
            raise HTTPException(status_code=400, detail="Invalid path component")
    if not filename.endswith(".json"):
        raise HTTPException(status_code=400, detail="Only .json files can be served")

    file_path = _artifacts_dir() / bundle_name / filename
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail=f"File not found: {bundle_name}/{filename}")

    try:
        return json.loads(file_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as e:
        raise HTTPException(status_code=500, detail=f"Failed to read file: {e}")


# ---------------------------------------------------------------------------
# Data Retention
# ---------------------------------------------------------------------------

def _get_retention_manager() -> "Any":
    """Lazy-init RetentionManager singleton."""
    if not hasattr(_get_retention_manager, "_instance"):
        from mentat.api.retention import RetentionManager
        _get_retention_manager._instance = RetentionManager()  # type: ignore[attr-defined]
    return _get_retention_manager._instance  # type: ignore[attr-defined]


@app.get("/api/retention/policies")
def list_retention_policies() -> dict[str, Any]:
    """List all data retention policies with current TTL and status."""
    mgr = _get_retention_manager()
    return {"policies": mgr.get_policies()}


@app.put("/api/retention/policies/{policy_name}")
def update_retention_policy(
    policy_name: str,
    ttl_days: int | None = Query(None, ge=1, description="New TTL in days"),
    enabled: bool | None = Query(None, description="Enable or disable policy"),
) -> dict[str, Any]:
    """Update a retention policy's TTL or enabled status."""
    mgr = _get_retention_manager()
    result = mgr.update_policy(policy_name, ttl_days=ttl_days, enabled=enabled)
    if result is None:
        raise HTTPException(status_code=404, detail=f"Policy not found: {policy_name}")
    return result


@app.post("/api/retention/purge")
def trigger_retention_purge() -> dict[str, Any]:
    """Manually trigger retention purge across all data stores."""
    mgr = _get_retention_manager()
    # Gather available resources
    job_stores: list[Any] = []
    # We can add job stores here when they're wired

    execution_db = None
    try:
        execution_db = _get_execution_db()
    except Exception:
        pass

    monitor_db = None
    try:
        monitor_db = _get_monitor_db()
    except Exception:
        pass

    retraining_queue = None
    try:
        retraining_queue = _get_retraining_queue()
    except Exception:
        pass

    results = mgr.purge_all(
        job_stores=job_stores,
        execution_db=execution_db,
        monitor_db=monitor_db,
        retraining_queue=retraining_queue,
    )
    return {"results": results, "total_purged": sum(r["records_purged"] for r in results)}


@app.get("/api/retention/history")
def get_retention_history(
    limit: int = Query(50, ge=1, le=500, description="Max results to return"),
) -> dict[str, Any]:
    """Get recent retention purge history."""
    mgr = _get_retention_manager()
    return {"history": mgr.get_history(limit=limit)}


# ---------------------------------------------------------------------------
# Scheduler
# ---------------------------------------------------------------------------

def _get_scheduler() -> "Any":
    """Lazy-init MentatScheduler singleton."""
    if not hasattr(_get_scheduler, "_instance"):
        from mentat.api.scheduler import create_default_scheduler
        sched = create_default_scheduler()
        register_shutdown(sched.stop)
        _get_scheduler._instance = sched  # type: ignore[attr-defined]
    return _get_scheduler._instance  # type: ignore[attr-defined]


@app.get("/api/scheduler/status")
def scheduler_status() -> dict[str, Any]:
    """Get scheduler status and all job statuses."""
    sched = _get_scheduler()
    return sched.get_status()


@app.post("/api/scheduler/start")
def scheduler_start() -> dict[str, Any]:
    """Start the background scheduler."""
    sched = _get_scheduler()
    sched.start()
    return sched.get_status()


@app.post("/api/scheduler/stop")
def scheduler_stop() -> dict[str, Any]:
    """Stop the background scheduler."""
    sched = _get_scheduler()
    sched.stop()
    return sched.get_status()


@app.post("/api/scheduler/jobs/{job_id}/trigger")
def scheduler_trigger_job(job_id: str) -> dict[str, Any]:
    """Manually trigger a scheduled job to run immediately."""
    sched = _get_scheduler()
    result = sched.trigger_job(job_id)
    if result is None:
        raise HTTPException(status_code=404, detail=f"Job not found: {job_id}")
    return result


@app.put("/api/scheduler/jobs/{job_id}")
def scheduler_configure_job(
    job_id: str,
    interval_seconds: int | None = Query(None, ge=10, description="Job interval in seconds"),
    enabled: bool | None = Query(None, description="Enable or disable job"),
) -> dict[str, Any]:
    """Configure a scheduled job's interval or enabled status."""
    sched = _get_scheduler()
    result = sched.configure_job(job_id, interval_seconds=interval_seconds, enabled=enabled)
    if result is None:
        raise HTTPException(status_code=404, detail=f"Job not found: {job_id}")
    return result


# ---------------------------------------------------------------------------
# Snapshot Aggregation
# ---------------------------------------------------------------------------

def _get_snapshot_aggregator() -> "Any":
    """Lazy-init SnapshotAggregator singleton."""
    if not hasattr(_get_snapshot_aggregator, "_instance"):
        from mentat.execution.snapshot_aggregator import SnapshotAggregator
        _get_snapshot_aggregator._instance = SnapshotAggregator()  # type: ignore[attr-defined]
    return _get_snapshot_aggregator._instance  # type: ignore[attr-defined]


@app.post("/api/snapshots/aggregate/{model_id}")
def aggregate_model_snapshot(
    model_id: str,
    strategy_id: str = Query("", description="Strategy ID"),
) -> dict[str, Any]:
    """Aggregate a performance snapshot for a model."""
    aggregator = _get_snapshot_aggregator()
    db = _get_execution_db()
    result = aggregator.aggregate_model(db, model_id, strategy_id)
    return result.to_dict()


@app.get("/api/snapshots/summary/{model_id}")
def get_snapshot_summary(model_id: str) -> dict[str, Any]:
    """Get latest aggregation summary for a model."""
    aggregator = _get_snapshot_aggregator()
    summary = aggregator.get_summary(model_id)
    if summary is None:
        raise HTTPException(status_code=404, detail=f"No snapshots for model: {model_id}")
    return summary


@app.get("/api/snapshots/timeline/{model_id}")
def get_snapshot_timeline(
    model_id: str,
    limit: int = Query(50, ge=1, le=500, description="Max snapshots to return"),
) -> dict[str, Any]:
    """Get performance snapshot timeline for a model."""
    db = _get_execution_db()
    timeline = db.get_timeline(model_id, limit=limit)
    return {"model_id": model_id, "snapshots": timeline, "count": len(timeline)}


@app.get("/api/snapshots/history")
def get_aggregation_history(
    limit: int = Query(50, ge=1, le=500, description="Max results"),
) -> dict[str, Any]:
    """Get recent snapshot aggregation history."""
    aggregator = _get_snapshot_aggregator()
    return {"history": aggregator.get_history(limit=limit)}


# ---------------------------------------------------------------------------
# Model Promotion
# ---------------------------------------------------------------------------

def _get_retrain_executor() -> "Any":
    """Lazy-init RetrainExecutor singleton."""
    if not hasattr(_get_retrain_executor, "_instance"):
        from mentat.execution.retrain_executor import RetrainExecutor
        _get_retrain_executor._instance = RetrainExecutor()  # type: ignore[attr-defined]
    return _get_retrain_executor._instance  # type: ignore[attr-defined]


def _get_model_promoter() -> "Any":
    """Lazy-init ModelPromoter singleton."""
    if not hasattr(_get_model_promoter, "_instance"):
        from mentat.execution.promoter import ModelPromoter
        _get_model_promoter._instance = ModelPromoter()  # type: ignore[attr-defined]
    return _get_model_promoter._instance  # type: ignore[attr-defined]


class PromotionEvaluateRequest(BaseModel):
    champion_id: str = Field(..., description="Champion model/strategy ID")
    challenger_id: str = Field(..., description="Challenger model/strategy ID")
    ab_test_result: dict[str, Any] = Field(..., description="A/B test result dict with 'recommendation' key")


@app.post("/api/promotion/evaluate")
def evaluate_promotion(req: PromotionEvaluateRequest) -> dict[str, Any]:
    """Evaluate whether to promote challenger over champion based on A/B test results."""
    promoter = _get_model_promoter()
    registry = _get_strategy_registry()
    decision = promoter.evaluate(
        champion_id=req.champion_id,
        challenger_id=req.challenger_id,
        ab_test_result=req.ab_test_result,
        registry=registry,
    )
    return decision.to_dict()


@app.post("/api/promotion/rollback/{decision_id}")
def rollback_promotion(decision_id: str) -> dict[str, Any]:
    """Rollback a promotion decision."""
    promoter = _get_model_promoter()
    registry = _get_strategy_registry()
    decision = promoter.rollback(decision_id, registry=registry)
    if decision is None:
        raise HTTPException(status_code=404, detail=f"Decision not found: {decision_id}")
    return decision.to_dict()


@app.get("/api/promotion/history")
def get_promotion_history(
    limit: int = Query(50, ge=1, le=500, description="Max results"),
) -> dict[str, Any]:
    """Get promotion decision history."""
    promoter = _get_model_promoter()
    return {"history": promoter.get_history(limit=limit)}


@app.get("/api/promotion/decisions/{decision_id}")
def get_promotion_decision(decision_id: str) -> dict[str, Any]:
    """Get a specific promotion decision."""
    promoter = _get_model_promoter()
    decision = promoter.get_decision(decision_id)
    if decision is None:
        raise HTTPException(status_code=404, detail=f"Decision not found: {decision_id}")
    return decision


# ---------------------------------------------------------------------------
# Strategy Drift Detection
# ---------------------------------------------------------------------------

class StrategyDriftCheckRequest(BaseModel):
    returns: list[float] = Field(..., description="Strategy return series", min_length=20)
    signals: list[float] | None = Field(None, description="Model signal series")
    forward_returns: list[float] | None = Field(None, description="Actual forward returns")
    training_returns: list[float] | None = Field(None, description="Training period returns")
    window_size: int = Field(30, ge=5, le=200, description="Rolling window size")


@app.post("/api/strategy-drift/check")
def check_strategy_drift(req: StrategyDriftCheckRequest) -> dict[str, Any]:
    """Run strategy drift detection on provided return/signal data."""
    from mentat.analytics.strategy_drift import StrategyDriftDetector
    detector = StrategyDriftDetector(
        returns=req.returns,
        signals=req.signals,
        forward_returns=req.forward_returns,
        training_returns=req.training_returns,
        window_size=req.window_size,
    )
    score = detector.compute_drift_score()
    sharpe = detector.detect_sharpe_decay()
    ic = detector.detect_signal_aging()
    regime = detector.detect_regime_mismatch()
    return {
        "drift_score": score.to_dict(),
        "sharpe_decay": sharpe.to_dict(),
        "signal_aging": ic.to_dict(),
        "regime_mismatch": regime.to_dict(),
    }


# ---------------------------------------------------------------------------
# Kelly Criterion Position Sizing
# ---------------------------------------------------------------------------

class KellySizingRequest(BaseModel):
    """Request for Kelly criterion sizing."""
    win_rate: float | None = Field(None, ge=0.001, le=0.999, description="Win rate (for binary method)")
    payoff_ratio: float | None = Field(None, gt=0, description="Avg win / avg loss (for binary method)")
    trade_pnls: list[float] | None = Field(None, description="Historical trade PnLs (for from-trades method)")
    returns: list[float] | None = Field(None, min_length=2, description="Return series (for general method)")
    starting_equity: float = Field(100_000, gt=0, description="Starting equity for PnL-to-return conversion")
    fraction: float = Field(0.5, gt=0, le=1, description="Fractional Kelly multiplier")
    method: str = Field("auto", description="Method: 'binary', 'general', 'auto'")


@app.post("/api/kelly/sizing")
def kelly_sizing(req: KellySizingRequest) -> dict[str, Any]:
    """Compute Kelly criterion position sizing."""
    from mentat.analytics.kelly import (
        compute_kelly_binary,
        compute_kelly_from_trades,
        compute_kelly_general,
    )
    if req.win_rate is not None and req.payoff_ratio is not None:
        result = compute_kelly_binary(req.win_rate, req.payoff_ratio, fraction=req.fraction)
    elif req.trade_pnls is not None:
        result = compute_kelly_from_trades(
            req.trade_pnls, req.starting_equity, fraction=req.fraction, method=req.method,
        )
    elif req.returns is not None:
        result = compute_kelly_general(req.returns, fraction=req.fraction)
    else:
        raise HTTPException(status_code=400, detail="Provide win_rate+payoff_ratio, trade_pnls, or returns")
    return result.to_dict()


@app.post("/api/kelly/ruin")
def kelly_ruin(req: KellySizingRequest) -> dict[str, Any]:
    """Compute Kelly sizing with ruin probability estimate."""
    from mentat.analytics.kelly import (
        compute_kelly_adjusted_ruin,
        compute_kelly_binary,
        compute_kelly_from_trades,
        compute_kelly_general,
    )
    if req.win_rate is not None and req.payoff_ratio is not None:
        kelly = compute_kelly_binary(req.win_rate, req.payoff_ratio, fraction=req.fraction)
    elif req.trade_pnls is not None:
        kelly = compute_kelly_from_trades(
            req.trade_pnls, req.starting_equity, fraction=req.fraction, method=req.method,
        )
    elif req.returns is not None:
        kelly = compute_kelly_general(req.returns, fraction=req.fraction)
    else:
        raise HTTPException(status_code=400, detail="Provide win_rate+payoff_ratio, trade_pnls, or returns")
    ruin = compute_kelly_adjusted_ruin(kelly, starting_equity=req.starting_equity)
    return {"kelly": kelly.to_dict(), "ruin": ruin}


# ---------------------------------------------------------------------------
# Tail Risk / CVaR Analytics
# ---------------------------------------------------------------------------

class TailRiskRequest(BaseModel):
    """Request for tail risk analysis."""
    returns: list[float] = Field(..., min_length=10, description="Return series")
    confidence: float = Field(0.95, gt=0.5, lt=1.0, description="Confidence level for CVaR")
    component_returns: dict[str, list[float]] | None = Field(None, description="Component returns for ES decomposition")


@app.post("/api/tail-risk/analyze")
def tail_risk_analyze(req: TailRiskRequest) -> dict[str, Any]:
    """Comprehensive tail risk analysis: CVaR, EVT, stress tests."""
    from mentat.analytics.tail_risk import TailRiskAnalyzer
    analyzer = TailRiskAnalyzer(req.returns)
    return analyzer.generate_report(confidence=req.confidence)


@app.post("/api/tail-risk/cvar")
def tail_risk_cvar(req: TailRiskRequest) -> dict[str, Any]:
    """Compute historical and parametric CVaR."""
    from mentat.analytics.tail_risk import TailRiskAnalyzer
    analyzer = TailRiskAnalyzer(req.returns)
    return {
        "historical": analyzer.compute_historical_cvar(req.confidence).to_dict(),
        "parametric": analyzer.compute_parametric_cvar(req.confidence).to_dict(),
    }


@app.post("/api/tail-risk/stress-test")
def tail_risk_stress_test(req: TailRiskRequest) -> dict[str, Any]:
    """Run stress test scenarios on return distribution."""
    from mentat.analytics.tail_risk import TailRiskAnalyzer
    analyzer = TailRiskAnalyzer(req.returns)
    results = analyzer.run_stress_test(confidence=req.confidence)
    return {"scenarios": [r.to_dict() for r in results]}


# ---------------------------------------------------------------------------
# Execution Algorithm Optimization
# ---------------------------------------------------------------------------

class ExecAlgoRequest(BaseModel):
    """Request for execution algorithm simulation."""
    prices: list[float] = Field(..., min_length=2, description="Price series")
    volumes: list[float] = Field(..., min_length=2, description="Volume series")
    total_order_size: float = Field(..., gt=0, description="Total order size")
    reference_price: float | None = Field(None, description="Decision price (default: first price)")
    kyle_lambda: float = Field(0.0001, ge=0, description="Kyle's lambda for optimal split")
    n_slices: int | None = Field(None, ge=1, description="Number of slices")


@app.post("/api/exec-algos/compare")
def exec_algos_compare(req: ExecAlgoRequest) -> dict[str, Any]:
    """Compare TWAP, VWAP, and optimal split algorithms."""
    from mentat.analytics.exec_algos import ExecAlgoSimulator
    sim = ExecAlgoSimulator(req.prices, req.volumes, req.total_order_size, req.reference_price)
    result = sim.compare_algorithms(kyle_lambda=req.kyle_lambda, n_slices=req.n_slices)
    return result.to_dict()


@app.post("/api/exec-algos/simulate")
def exec_algos_simulate(
    req: ExecAlgoRequest,
    algorithm: str = Query("twap", description="Algorithm: twap, vwap, optimal_split"),
) -> dict[str, Any]:
    """Simulate a specific execution algorithm."""
    from mentat.analytics.exec_algos import ExecAlgoSimulator
    sim = ExecAlgoSimulator(req.prices, req.volumes, req.total_order_size, req.reference_price)
    if algorithm == "twap":
        result = sim.simulate_twap(req.n_slices)
    elif algorithm == "vwap":
        result = sim.simulate_vwap(req.n_slices)
    elif algorithm == "optimal_split":
        result = sim.simulate_optimal_split(req.kyle_lambda, req.n_slices)
    else:
        raise HTTPException(status_code=400, detail=f"Unknown algorithm: {algorithm}")
    return result.to_dict()


@app.post("/api/exec-algos/optimal-split")
def exec_algos_optimal_split(
    total_size: float = Query(..., gt=0, description="Total order size"),
    kyle_lambda: float = Query(..., ge=0, description="Kyle's lambda"),
    n_slices: int = Query(10, ge=1, description="Number of slices"),
) -> dict[str, Any]:
    """Compute optimal order splitting using Kyle's lambda."""
    from mentat.analytics.exec_algos import compute_optimal_split
    result = compute_optimal_split(total_size, kyle_lambda, n_slices)
    return result.to_dict()


# ── SSE / Event Streaming (M-PRD-057) ──


@app.get("/api/events/stream")
async def events_stream(
    request: Request,
    types: str | None = Query(None, description="Comma-separated event types to filter"),
    since_id: str | None = Query(None, description="Replay events after this event ID"),
) -> StreamingResponse:
    """SSE stream of real-time events from the event bus."""
    from mentat.api.event_bus import get_event_bus
    if get_event_bus() is None:
        raise HTTPException(status_code=503, detail="Event bus not initialized")
    from mentat.api.sse import create_stream_response
    subscriber_metadata = {
        "client_host": request.client.host if request.client else None,
        "user_agent": request.headers.get("user-agent", ""),
        "types": types,
        "since_id": since_id,
        "path": request.url.path,
    }
    return create_stream_response(
        types=types,
        since_id=since_id,
        subscriber_metadata=subscriber_metadata,
        request=request,
    )


@app.get("/api/events/history")
def events_history(
    types: str | None = Query(None, description="Comma-separated event types to filter"),
    limit: int = Query(50, ge=1, le=1000, description="Max events to return"),
) -> dict[str, Any]:
    """JSON array of recent events from the ring buffer."""
    from mentat.api.event_bus import EventType, get_event_bus
    from mentat.api.sse import _parse_filter_types
    bus = get_event_bus()
    if bus is None:
        raise HTTPException(status_code=503, detail="Event bus not initialized")
    filter_types = _parse_filter_types(types)
    events = bus.get_history(event_types=filter_types, limit=limit)
    return {"events": [e.to_dict() for e in events]}


@app.get("/api/events/subscribers")
def events_subscribers() -> dict[str, Any]:
    """Debug snapshot of current event bus subscribers and queue health."""
    from mentat.api.event_bus import get_event_bus

    bus = get_event_bus()
    if bus is None:
        raise HTTPException(status_code=503, detail="Event bus not initialized")
    subscribers = bus.get_subscriber_stats()
    return {
        "subscriber_count": len(subscribers),
        "subscribers": subscribers,
    }


@app.get("/api/events/types")
def events_types() -> dict[str, Any]:
    """List all available EventType values."""
    from mentat.api.event_bus import EventType
    return {"event_types": [et.value for et in EventType]}


# ── Governance API (M-PRD-061) ──


@app.get("/api/governance/audit-log")
def governance_audit_log(
    entity_id: str | None = Query(None),
    event_type: str | None = Query(None),
    since: str | None = Query(None),
    limit: int = Query(100, ge=1, le=1000),
) -> dict[str, Any]:
    """Query the immutable audit log."""
    from mentat.governance.service import get_governance_service
    svc = get_governance_service()
    if svc is None:
        raise HTTPException(status_code=503, detail="Governance service not initialized")
    entries = svc.query_audit_log(entity_id=entity_id, event_type=event_type, since=since, limit=limit)
    return {"entries": entries, "count": len(entries)}


@app.get("/api/governance/lineage/{model_id}")
def governance_lineage(model_id: str) -> dict[str, Any]:
    """Get the lineage chain for a model."""
    from mentat.governance.service import get_governance_service
    svc = get_governance_service()
    if svc is None:
        raise HTTPException(status_code=503, detail="Governance service not initialized")
    chain = svc.get_lineage_chain(model_id)
    return {"model_id": model_id, "chain": chain, "depth": len(chain)}


@app.get("/api/governance/lineage/{model_id}/graph")
def governance_lineage_graph(model_id: str) -> dict[str, Any]:
    """Get the lineage DAG for a model."""
    from mentat.governance.service import get_governance_service
    svc = get_governance_service()
    if svc is None:
        raise HTTPException(status_code=503, detail="Governance service not initialized")
    return svc.get_lineage_graph(model_id)


@app.get("/api/governance/model-cards")
def governance_model_cards(
    limit: int = Query(100, ge=1, le=1000),
) -> dict[str, Any]:
    """List all model cards."""
    from mentat.governance.service import get_governance_service
    svc = get_governance_service()
    if svc is None:
        raise HTTPException(status_code=503, detail="Governance service not initialized")
    cards = svc.list_model_cards(limit=limit)
    return {"cards": cards, "count": len(cards)}


@app.get("/api/governance/model-cards/{model_id}")
def governance_model_card_get(model_id: str) -> dict[str, Any]:
    """Get a model card by model ID."""
    from mentat.governance.service import get_governance_service
    svc = get_governance_service()
    if svc is None:
        raise HTTPException(status_code=503, detail="Governance service not initialized")
    card = svc.get_model_card(model_id)
    if card is None:
        raise HTTPException(status_code=404, detail=f"No model card for {model_id}")
    return card


@app.post("/api/governance/model-cards/{model_id}")
def governance_model_card_upsert(model_id: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    """Create or update a model card."""
    from mentat.governance.service import get_governance_service
    svc = get_governance_service()
    if svc is None:
        raise HTTPException(status_code=503, detail="Governance service not initialized")
    if body is None:
        body = {}
    card_id = svc.upsert_model_card(
        model_id=model_id,
        model_name=body.get("model_name", ""),
        model_type=body.get("model_type", ""),
        training_data_summary=body.get("training_data_summary"),
        performance_metrics=body.get("performance_metrics"),
        feature_names=body.get("feature_names"),
        hyperparameters=body.get("hyperparameters"),
        lineage_id=body.get("lineage_id", ""),
        notes=body.get("notes", ""),
    )
    return {"card_id": card_id, "model_id": model_id}


@app.get("/api/governance/promotion-decisions")
def governance_promotion_decisions(
    limit: int = Query(100, ge=1, le=1000),
) -> dict[str, Any]:
    """List promotion decisions from governance DB."""
    from mentat.governance.service import get_governance_service
    svc = get_governance_service()
    if svc is None:
        raise HTTPException(status_code=503, detail="Governance service not initialized")
    decisions = svc.list_decisions(limit=limit)
    return {"decisions": decisions, "count": len(decisions)}


@app.get("/api/governance/promotion-decisions/{decision_id}")
def governance_promotion_decision_get(decision_id: str) -> dict[str, Any]:
    """Get a single promotion decision."""
    from mentat.governance.service import get_governance_service
    svc = get_governance_service()
    if svc is None:
        raise HTTPException(status_code=503, detail="Governance service not initialized")
    d = svc.get_decision(decision_id)
    if d is None:
        raise HTTPException(status_code=404, detail=f"Decision {decision_id} not found")
    return d


# ── Database Migrations (M-PRD-111) ──

@app.get("/api/migrations/status")
def migrations_status() -> dict[str, Any]:
    """Get migration status for all databases."""
    from mentat.migrations.runner import get_all_runners

    shared = _get_shared_backend()
    statuses = {}
    runners = get_all_runners()

    for name, runner in runners.items():
        try:
            statuses[name] = runner.get_status(shared)
        except Exception as e:
            statuses[name] = {"error": str(e)}

    return {"databases": statuses}

# ── Alerting Pipeline (M-PRD-108) ──

def _get_alerting_pipeline() -> Any:
    """Lazy-init singleton for alerting pipeline."""
    if not hasattr(_get_alerting_pipeline, "_instance"):
        _get_alerting_pipeline._instance = None  # type: ignore[attr-defined]
    return _get_alerting_pipeline._instance  # type: ignore[attr-defined]

def _init_alerting_pipeline() -> Any:
    """Initialize and start alerting if enabled."""
    import os
    enabled = os.environ.get("MENTAT_ALERTING_ENABLED", "").lower() in ("1", "true", "yes")
    if not enabled:
        return None
    from mentat.alerting.pipeline import AlertingPipeline
    pipeline = AlertingPipeline()
    pipeline.start()
    _get_alerting_pipeline._instance = pipeline  # type: ignore[attr-defined]
    register_shutdown(pipeline.stop)
    return pipeline


@app.get("/api/alerting/rules")
def alerting_list_rules() -> dict[str, Any]:
    """List all alert rules."""
    pipeline = _get_alerting_pipeline()
    if pipeline is None:
        return {"rules": [], "enabled": False}
    return {"rules": pipeline.list_rules(), "enabled": True}


@app.post("/api/alerting/rules")
def alerting_add_rule(body: dict[str, Any]) -> dict[str, Any]:
    """Add or update an alert rule."""
    pipeline = _get_alerting_pipeline()
    if pipeline is None:
        raise HTTPException(status_code=503, detail="Alerting not enabled (set MENTAT_ALERTING_ENABLED=true)")
    from mentat.alerting.rules import AlertRule, AlertDestination
    dests = []
    for d in body.get("destinations", []):
        dests.append(AlertDestination(
            destination_type=d.get("destination_type", "webhook"),
            url=d.get("url", ""),
            headers=d.get("headers", {}),
        ))
    rule = AlertRule(
        rule_id=body.get("rule_id", ""),
        name=body.get("name", ""),
        event_type_pattern=body.get("event_type_pattern", "*"),
        severity_min=body.get("severity_min", "warning"),
        cooldown_seconds=body.get("cooldown_seconds", 300),
        destinations=dests,
        enabled=body.get("enabled", True),
    )
    if not rule.rule_id:
        from uuid import uuid4
        rule.rule_id = str(uuid4())
    pipeline.add_rule(rule)
    return {"rule_id": rule.rule_id, "status": "added"}


@app.delete("/api/alerting/rules/{rule_id}")
def alerting_delete_rule(rule_id: str) -> dict[str, Any]:
    """Delete an alert rule."""
    pipeline = _get_alerting_pipeline()
    if pipeline is None:
        raise HTTPException(status_code=503, detail="Alerting not enabled")
    removed = pipeline.remove_rule(rule_id)
    if not removed:
        raise HTTPException(status_code=404, detail=f"Rule {rule_id} not found")
    return {"rule_id": rule_id, "status": "removed"}


@app.post("/api/alerting/test")
def alerting_test(body: dict[str, Any]) -> dict[str, Any]:
    """Test alert dispatch by publishing a test event."""
    from mentat.api.event_bus import get_event_bus, EventType
    bus = get_event_bus()
    if bus is None:
        raise HTTPException(status_code=503, detail="Event bus not initialized")
    event_type = body.get("event_type", "drift.alert")
    payload = body.get("payload", {"test": True, "severity": "warning"})
    try:
        bus.publish(EventType(event_type), payload)
        return {"status": "published", "event_type": event_type}
    except ValueError:
        return {"status": "published_raw", "event_type": event_type, "note": "Unknown event type; no bus delivery"}


@app.get("/api/alerting/stats")
def alerting_stats() -> dict[str, Any]:
    """Get alerting pipeline statistics."""
    pipeline = _get_alerting_pipeline()
    if pipeline is None:
        return {"enabled": False, "running": False}
    stats = pipeline.get_stats()
    stats["enabled"] = True
    return stats


# ---------------------------------------------------------------------------
# Dragonfly subscriber status (M-PRD-118)
# ---------------------------------------------------------------------------


@app.get("/api/dragonfly/subscriber/status")
def dragonfly_subscriber_status() -> dict[str, Any]:
    """Get Dragonfly subscriber stats, per-channel counts, and running state."""
    try:
        from mentat.api.dragonfly_subscriber import get_dragonfly_subscriber
        subscriber = get_dragonfly_subscriber()
        if subscriber is None:
            return {"enabled": False, "running": False}
        stats = subscriber.get_stats()
        stats["enabled"] = True
        return stats
    except ImportError:
        return {"enabled": False, "running": False, "error": "redis not installed"}


@app.get("/api/dragonfly/state")
def dragonfly_crank_state() -> dict[str, Any]:
    """Get current CrankStateCache snapshot (regime, risk, markets, etc.)."""
    try:
        from mentat.api.dragonfly_subscriber import get_crank_state_cache
        cache = get_crank_state_cache()
        if cache is None:
            return {"available": False}
        result = cache.to_dict()
        result["available"] = True
        return result
    except ImportError:
        return {"available": False, "error": "redis not installed"}


# ── Regime-Aware Position Sizing (M-PRD-116) ──

@app.post("/api/backtest/regime-sizing")
def backtest_regime_sizing(body: dict[str, Any]) -> dict[str, Any]:
    """Analyze regime-aware position sizing for a set of trades."""
    from mentat.backtest.regime_sizing import RegimePositionSizer, RegimeSizingConfig

    config_data = body.get("config", {})
    config = RegimeSizingConfig(
        regime_multipliers=config_data.get("regime_multipliers", RegimeSizingConfig().regime_multipliers),
        drawdown_threshold_pct=config_data.get("drawdown_threshold_pct", 10.0),
        drawdown_max_pct=config_data.get("drawdown_max_pct", 25.0),
        use_per_regime_kelly=config_data.get("use_per_regime_kelly", False),
        kelly_fraction=config_data.get("kelly_fraction", 0.5),
        use_vol_forecast=config_data.get("use_vol_forecast", False),
    )

    sizer = RegimePositionSizer(config)

    # Simulate sizing on provided trades
    trades = body.get("trades", [])
    results = []
    equity = body.get("starting_equity", 100000.0)

    for trade in trades:
        regime = trade.get("regime", "normal")
        base_size = trade.get("base_size", 1.0)
        fill_price = trade.get("fill_price", 1.0)
        pnl = trade.get("pnl", 0.0)

        adjusted_size = sizer.compute_size(base_size, regime, equity, fill_price)
        results.append({
            "regime": regime,
            "base_size": base_size,
            "adjusted_size": round(adjusted_size, 6),
            "equity_before": round(equity, 2),
        })

        sizer.record_trade(regime, pnl)
        equity += pnl

    # Update Kelly
    per_regime_kelly = sizer.update_per_regime_kelly()

    return {
        "results": results,
        "final_equity": round(equity, 2),
        "sizing_summary": sizer.get_sizing_summary(),
        "per_regime_kelly": per_regime_kelly,
    }


# ── Feature Store (M-PRD-118) ──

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


@app.get("/api/features/registry")
def features_registry_list(
    status: str | None = Query(None),
    limit: int = Query(1000, ge=1, le=10000),
) -> dict[str, Any]:
    """List registered features."""
    registry = _get_feature_registry()
    features = registry.list_features(status=status, limit=limit)
    return {"features": features, "count": len(features)}


@app.post("/api/features/registry")
def features_registry_register(body: dict[str, Any]) -> dict[str, Any]:
    """Register a new feature."""
    registry = _get_feature_registry()
    name = body.get("name", "")
    if not name:
        raise HTTPException(status_code=400, detail="name required")
    result = registry.register_feature(
        name=name,
        description=body.get("description", ""),
        data_type=body.get("data_type", "float64"),
        source=body.get("source", ""),
        metadata=body.get("metadata"),
    )
    return result


@app.get("/api/features/registry/{name}")
def features_registry_get(name: str) -> dict[str, Any]:
    """Get a feature definition by name."""
    registry = _get_feature_registry()
    feat = registry.get_feature(name)
    if feat is None:
        raise HTTPException(status_code=404, detail=f"Feature '{name}' not found")
    return feat


@app.post("/api/features/registry/seed")
def features_registry_seed() -> dict[str, Any]:
    """Seed default features from FEATURE_NAMES."""
    registry = _get_feature_registry()
    count = registry.seed_defaults()
    return {"seeded": count}


@app.get("/api/features/sets")
def features_sets_list() -> dict[str, Any]:
    """List feature sets."""
    registry = _get_feature_registry()
    sets = registry.list_feature_sets()
    return {"feature_sets": sets, "count": len(sets)}


@app.post("/api/features/sets")
def features_sets_create(body: dict[str, Any]) -> dict[str, Any]:
    """Create a feature set."""
    registry = _get_feature_registry()
    name = body.get("name", "")
    if not name:
        raise HTTPException(status_code=400, detail="name required")
    result = registry.create_feature_set(
        name=name,
        feature_names=body.get("feature_names", []),
        description=body.get("description", ""),
    )
    return result


@app.post("/api/features/values")
def features_values_store(body: dict[str, Any]) -> dict[str, Any]:
    """Store feature values."""
    db = _get_feature_store_db()
    from mentat.feature_store.retrieval import FeatureRetrieval
    retrieval = FeatureRetrieval(db)

    feature_id = body.get("feature_id", "")
    entity_id = body.get("entity_id", "")
    values = body.get("values", [])  # list of [timestamp_ms, value]

    if not feature_id or not entity_id or not values:
        raise HTTPException(status_code=400, detail="feature_id, entity_id, and values required")

    count = retrieval.store_values(feature_id, entity_id, [(v[0], v[1]) for v in values])
    return {"stored": count}


@app.get("/api/features/values")
def features_values_query(
    entity_id: str = Query(...),
    feature_names: str = Query(""),
    as_of_ms: int | None = Query(None),
    start_ms: int | None = Query(None),
    end_ms: int | None = Query(None),
) -> dict[str, Any]:
    """Query feature values (point-in-time or range)."""
    db = _get_feature_store_db()
    from mentat.feature_store.retrieval import FeatureRetrieval
    retrieval = FeatureRetrieval(db)

    names = [n.strip() for n in feature_names.split(",") if n.strip()]

    if as_of_ms is not None:
        pit_result = retrieval.get_point_in_time(entity_id, names, as_of_ms)
        return {"entity_id": entity_id, "as_of_ms": as_of_ms, "values": pit_result}
    elif start_ms is not None and end_ms is not None:
        range_result = retrieval.get_range(entity_id, names, start_ms, end_ms)
        return {"entity_id": entity_id, "values": range_result}
    else:
        raise HTTPException(status_code=400, detail="Provide as_of_ms or start_ms+end_ms")

# ── Walk-Forward Optimization (M-PRD-115) ──

@app.post("/api/backtest/walk-forward")
def backtest_walk_forward(body: dict[str, Any]) -> dict[str, Any]:
    """Run walk-forward optimization."""
    from mentat.backtest.walk_forward import run_walk_forward, WalkForwardConfig

    data_path = body.get("data_path")
    if not data_path:
        raise HTTPException(status_code=400, detail="data_path required")

    config_data = body.get("config", {})
    feature_names_param = body.get("feature_names")

    config = WalkForwardConfig(
        n_windows=config_data.get("n_windows", 5),
        window_mode=config_data.get("window_mode", "anchored"),
        train_ratio=config_data.get("train_ratio", 0.7),
        param_grid=config_data.get("param_grid", {}),
        scoring_metric=config_data.get("scoring_metric", "sharpe_ratio"),
        estimator=config_data.get("estimator", "logistic"),
    )

    # Load data
    base = _base_dir()
    path = _resolve_path(data_path, base)

    try:
        import pandas as pd
        df = pd.read_parquet(str(path))
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Failed to load data: {e}")

    # Resolve feature names
    if feature_names_param:
        fnames = feature_names_param
    else:
        from mentat.features.pipeline import resolve_feature_names
        fnames = resolve_feature_names(df)

    # Compute features if needed
    missing = [f for f in fnames if f not in df.columns]
    if missing:
        from mentat.features.pipeline import compute_features_batch
        df = compute_features_batch(df)

    # Compute labels if needed
    if "label" not in df.columns:
        from mentat.labeling import compute_forward_returns, label_direction
        df = compute_forward_returns(df)
        df = label_direction(df)

    result = run_walk_forward(df, fnames, config)
    return result


# ── Portfolio-Level Backtesting (M-PRD-117) ──

@app.post("/api/backtest/portfolio")
def backtest_portfolio(body: dict[str, Any]) -> dict[str, Any]:
    """Run portfolio-level backtest across multiple strategies."""
    from mentat.backtest.portfolio import run_portfolio_backtest, PortfolioBacktestConfig

    config_data = body.get("config", {})
    config = PortfolioBacktestConfig(
        allocation_method=config_data.get("allocation_method", "equal_weight"),
        rebalance_frequency=config_data.get("rebalance_frequency", 20),
        starting_equity=config_data.get("starting_equity", 100000.0),
        correlation_lookback=config_data.get("correlation_lookback", 60),
    )

    strategy_results = body.get("strategy_results", [])
    if not strategy_results:
        raise HTTPException(status_code=400, detail="strategy_results required")

    result = run_portfolio_backtest(strategy_results, config)
    return result


# ── Streaming Feature Computation (M-PRD-119) ──

def _get_streaming_engine() -> Any:
    """Lazy-init singleton for streaming feature engine."""
    if not hasattr(_get_streaming_engine, "_instance"):
        from mentat.feature_store.streaming import MultiEntityFeatureEngine
        _get_streaming_engine._instance = MultiEntityFeatureEngine()  # type: ignore[attr-defined]
    return _get_streaming_engine._instance  # type: ignore[attr-defined]


@app.post("/api/features/ingest")
def features_ingest(body: dict[str, Any]) -> dict[str, Any]:
    """Ingest a market snapshot and compute features."""
    engine = _get_streaming_engine()
    entity_id = body.get("entity_id", "")
    snapshot = body.get("snapshot", {})
    if not entity_id:
        raise HTTPException(status_code=400, detail="entity_id required")
    features = engine.ingest(entity_id, snapshot)
    return {
        "entity_id": entity_id,
        "features": features,
        "computed": features is not None,
    }


@app.get("/api/features/engine/status")
def features_engine_status() -> dict[str, Any]:
    """Get streaming feature engine status."""
    engine = _get_streaming_engine()
    return engine.get_status()


# ── Feature Serving API (M-PRD-120) ──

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


@app.get("/api/features/latest/{entity_id}")
def features_latest(
    entity_id: str,
    model_name: str | None = Query(None),
) -> dict[str, Any]:
    """Get latest features for an entity. Cache -> streaming engine -> DB fallback."""
    start = time.monotonic()
    cache = _get_feature_cache()
    metrics = _get_serving_metrics()

    cache_key = f"latest:{entity_id}"
    cached = cache.get(cache_key)
    if cached is not None:
        latency_ms = (time.monotonic() - start) * 1000
        metrics.record_request(latency_ms, cache_hit=True, contract_valid=True)
        return {"entity_id": entity_id, "features": cached, "source": "cache"}

    # Try streaming engine
    features: dict[str, float | None] | None = None
    try:
        engine = _get_streaming_engine()
        eng = engine.get_engine(entity_id)
        if eng.get_buffer_size(entity_id) > 0:
            features = eng._compute_features(entity_id)
    except Exception:
        pass

    source = "streaming" if features else "none"

    # Merge research features from feature store (Phase 18C).
    try:
        from mentat.polymarket.research_context import get_research_context
        research = get_research_context(entity_id)
        if research:
            merged = {f"research.{entity_id}.{k}": v for k, v in research.items()}
            if features is None:
                features = merged
                source = "research"
            else:
                features.update(merged)
                source = f"{source}+research"
    except Exception:
        pass

    if features:
        cache.put(cache_key, features)

    latency_ms = (time.monotonic() - start) * 1000
    metrics.record_request(latency_ms, cache_hit=False, contract_valid=True)

    return {
        "entity_id": entity_id,
        "features": features,
        "source": source,
    }


@app.get("/api/features/historical")
def features_historical(
    entity_id: str = Query(...),
    feature_names: str = Query(""),
    as_of_ms: int | None = Query(None),
    start_ms: int | None = Query(None),
    end_ms: int | None = Query(None),
) -> dict[str, Any]:
    """Get historical features (point-in-time or range)."""
    db = _get_feature_store_db()
    from mentat.feature_store.retrieval import FeatureRetrieval
    retrieval = FeatureRetrieval(db)

    names = [n.strip() for n in feature_names.split(",") if n.strip()]

    if as_of_ms is not None:
        pit_result = retrieval.get_point_in_time(entity_id, names, as_of_ms)
        return {"entity_id": entity_id, "as_of_ms": as_of_ms, "values": pit_result, "mode": "point_in_time"}
    elif start_ms is not None and end_ms is not None:
        range_result = retrieval.get_range(entity_id, names, start_ms, end_ms)
        return {"entity_id": entity_id, "values": range_result, "mode": "range"}
    else:
        raise HTTPException(status_code=400, detail="Provide as_of_ms or start_ms+end_ms")


@app.get("/api/features/serving/metrics")
def features_serving_metrics() -> dict[str, Any]:
    """Get feature serving performance metrics."""
    metrics = _get_serving_metrics()
    cache = _get_feature_cache()
    return {
        "serving": metrics.get_metrics(),
        "cache": cache.stats,
    }


# ---------------------------------------------------------------------------
# Research module endpoints
# ---------------------------------------------------------------------------

_SAFE_RESEARCH_NAME_RE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")


def _validate_research_name(name: str) -> str:
    """Validate research analysis/indexer name."""
    if not _SAFE_RESEARCH_NAME_RE.match(name):
        raise HTTPException(status_code=400, detail=f"Invalid research name: {name!r}")
    return name


_research_registries_initialized = False


def _ensure_research_registries() -> None:
    """Lazy-init research analysis and indexer registries."""
    global _research_registries_initialized
    if _research_registries_initialized:
        return
    try:
        from mentat.research.analysis.registry import discover_and_register
        discover_and_register()
    except ImportError:
        logger.debug("research analysis registry not available (research deps not installed)")
    _research_registries_initialized = True


@app.get("/api/research/analyses")
def research_list_analyses() -> list[dict[str, str]]:
    """List all registered research analyses."""
    _ensure_research_registries()
    from mentat.research.analysis.registry import list_analyses
    return list_analyses()


@app.post("/api/research/analyses/{name}/run")
def research_run_analysis(name: str) -> dict[str, Any]:
    """Run a research analysis by name. Returns metadata and row count."""
    _validate_research_name(name)
    _ensure_research_registries()

    from mentat.research.analysis.registry import get_analysis

    try:
        analysis = get_analysis(name)
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))

    start = time.monotonic()
    try:
        output = analysis.run()
        duration = time.monotonic() - start

        try:
            from mentat.api.prometheus import RESEARCH_ANALYSIS_DURATION, RESEARCH_ANALYSIS_TOTAL
            RESEARCH_ANALYSIS_DURATION.labels(analysis_name=name).observe(duration)
            RESEARCH_ANALYSIS_TOTAL.labels(analysis_name=name, status="ok").inc()
        except Exception:
            pass

        try:
            from mentat.api.event_bus import EventType, get_event_bus
            bus = get_event_bus()
            if bus is not None:
                bus.publish(EventType.RESEARCH_ANALYSIS_COMPLETED, {
                    "analysis_name": name,
                    "duration_seconds": round(duration, 3),
                    "rows": len(output.data) if output.data is not None else 0,
                })
        except Exception:
            pass

        result: dict[str, Any] = {
            "analysis": name,
            "status": "ok",
            "duration_seconds": round(duration, 3),
        }
        if output.metadata is not None:
            result["metadata"] = output.metadata
        if output.data is not None:
            result["rows"] = len(output.data)
            result["columns"] = list(output.data.columns)
        if output.chart is not None:
            result["chart"] = output.chart.to_dict()

        # Publish features to the feature store if available
        try:
            from mentat.research.feature_bridge import publish_analysis_features
            registry = _get_feature_registry()
            from mentat.feature_store.retrieval import FeatureRetrieval
            from mentat.feature_store.lineage import FeatureLineage
            db = _get_feature_store_db()
            retrieval = FeatureRetrieval(db)
            lineage_tracker = FeatureLineage(db)
            feat_result = publish_analysis_features(
                analysis_name=name,
                output=output,
                registry=registry,
                retrieval=retrieval,
                lineage=lineage_tracker,
            )
            if feat_result["published"] > 0:
                result["features_published"] = feat_result["published"]
        except Exception as feat_err:
            logger.debug("feature bridge publish failed for %s: %s", name, feat_err)

        # Update calibration curve cache if applicable
        try:
            from mentat.research.calibration_bridge import CalibrationCurve, set_calibration_curve
            if name == "polymarket_win_rate_by_price":
                curve = CalibrationCurve.from_analysis_output(output, "polymarket")
                if curve is not None:
                    set_calibration_curve("polymarket", curve)
                    result["calibration_updated"] = True
            elif name == "win_rate_by_price":
                curve = CalibrationCurve.from_analysis_output(output, "kalshi")
                if curve is not None:
                    set_calibration_curve("kalshi", curve)
                    result["calibration_updated"] = True
        except Exception as cal_err:
            logger.debug("calibration bridge update failed for %s: %s", name, cal_err)

        return result
    except Exception as e:
        duration = time.monotonic() - start
        try:
            from mentat.api.prometheus import RESEARCH_ANALYSIS_DURATION, RESEARCH_ANALYSIS_TOTAL
            RESEARCH_ANALYSIS_DURATION.labels(analysis_name=name).observe(duration)
            RESEARCH_ANALYSIS_TOTAL.labels(analysis_name=name, status="error").inc()
        except Exception:
            pass
        try:
            from mentat.api.event_bus import EventType, get_event_bus
            bus = get_event_bus()
            if bus is not None:
                bus.publish(EventType.RESEARCH_ANALYSIS_FAILED, {
                    "analysis_name": name,
                    "error": str(e),
                    "duration_seconds": round(duration, 3),
                })
        except Exception:
            pass
        logger.warning("research analysis %s failed: %s", name, e)
        raise HTTPException(status_code=500, detail=f"Analysis failed: {e}")


@app.get("/api/research/indexers")
def research_list_indexers() -> list[dict[str, str]]:
    """List all registered research indexers."""
    _ensure_research_registries()
    try:
        from mentat.research.indexers.registry import list_indexers
        return list_indexers()
    except ImportError:
        return []


@app.post("/api/research/indexers/{name}/run")
def research_run_indexer(name: str) -> dict[str, Any]:
    """Run a research indexer by name."""
    _validate_research_name(name)
    _ensure_research_registries()

    try:
        from mentat.research.indexers.registry import get_indexer
    except ImportError:
        raise HTTPException(status_code=404, detail="Research indexers not available (missing dependencies)")

    try:
        indexer = get_indexer(name)
    except KeyError as e:
        raise HTTPException(status_code=404, detail=str(e))

    start = time.monotonic()
    try:
        indexer.run()
        duration = time.monotonic() - start

        try:
            from mentat.api.prometheus import RESEARCH_INDEXER_DURATION, RESEARCH_INDEXER_TOTAL
            RESEARCH_INDEXER_DURATION.labels(indexer_name=name).observe(duration)
            RESEARCH_INDEXER_TOTAL.labels(indexer_name=name, status="ok").inc()
        except Exception:
            pass

        try:
            from mentat.api.event_bus import EventType, get_event_bus
            bus = get_event_bus()
            if bus is not None:
                bus.publish(EventType.RESEARCH_INDEXER_COMPLETED, {
                    "indexer_name": name,
                    "duration_seconds": round(duration, 3),
                })
        except Exception:
            pass

        return {
            "indexer": name,
            "status": "ok",
            "duration_seconds": round(duration, 3),
        }
    except Exception as e:
        duration = time.monotonic() - start
        try:
            from mentat.api.prometheus import RESEARCH_INDEXER_DURATION, RESEARCH_INDEXER_TOTAL
            RESEARCH_INDEXER_DURATION.labels(indexer_name=name).observe(duration)
            RESEARCH_INDEXER_TOTAL.labels(indexer_name=name, status="error").inc()
        except Exception:
            pass
        try:
            from mentat.api.event_bus import EventType, get_event_bus
            bus = get_event_bus()
            if bus is not None:
                bus.publish(EventType.RESEARCH_INDEXER_FAILED, {
                    "indexer_name": name,
                    "error": str(e),
                    "duration_seconds": round(duration, 3),
                })
        except Exception:
            pass
        logger.warning("research indexer %s failed: %s", name, e)
        raise HTTPException(status_code=500, detail=f"Indexer failed: {e}")


@app.get("/api/research/calibration/{venue}")
def research_calibration(
    venue: str,
    price: float = Query(..., ge=1, le=99, description="Market price in cents"),
    blend_weight: float = Query(0.3, ge=0.0, le=1.0),
) -> dict[str, Any]:
    """Get calibration-adjusted probability for a market price.

    Uses empirical win-rate data from research analyses. Returns the raw
    market probability if no calibration data is available for the venue.
    """
    from mentat.research.calibration_bridge import adjust_fair_probability, get_calibration_curve

    curve = get_calibration_curve(venue)
    if curve is None:
        return {
            "venue": venue,
            "market_price_cents": price,
            "market_probability": price / 100.0,
            "adjusted_probability": None,
            "calibration_available": False,
        }

    adjusted = adjust_fair_probability(venue, price, blend_weight)
    bias = curve.calibration_bias_at(price)

    return {
        "venue": venue,
        "market_price_cents": price,
        "market_probability": price / 100.0,
        "adjusted_probability": round(adjusted, 6) if adjusted is not None else None,
        "calibration_bias_pp": round(bias, 4),
        "blend_weight": blend_weight,
        "calibration_available": True,
        "calibration_stats": curve.to_dict(),
    }


@app.get("/api/research/features")
def research_features_list() -> dict[str, Any]:
    """List all research-derived features and their specs."""
    from mentat.research.feature_bridge import RESEARCH_FEATURE_SPECS

    features = []
    for analysis_name, specs in RESEARCH_FEATURE_SPECS.items():
        for spec in specs:
            features.append({
                "name": spec.name,
                "description": spec.description,
                "analysis": analysis_name,
                "entity_id": spec.entity_id,
                "extractor": spec.extractor,
            })
    return {"features": features, "count": len(features)}


@app.post("/api/research/features/register")
def research_features_register() -> dict[str, Any]:
    """Register all research-derived features in the feature store.

    Idempotent — skips features that already exist.
    """
    from mentat.research.feature_bridge import register_research_features, create_research_feature_set

    registry = _get_feature_registry()
    count = register_research_features(registry)
    feature_set = create_research_feature_set(registry)

    return {
        "registered": count,
        "feature_set": feature_set,
    }


@app.get("/api/research/fee-accuracy")
def research_fee_accuracy(
    leader_address: str | None = Query(None, description="Filter by leader"),
    limit: int = Query(1000, ge=1, le=50000),
) -> dict[str, Any]:
    """Compare estimated fees against on-chain ground truth.

    Requires blockchain trade data from the research indexer. Returns
    accuracy metrics showing how well Crank's fee estimates match
    the actual on-chain fees.
    """
    db = _get_execution_db()
    rows = db.list_attributions(leader_address=leader_address, limit=limit)
    if not rows:
        return {"error": "No attribution data found", "n_matched": 0}

    # Get execution records with fees
    trades = []
    for r in rows:
        tid = r.get("trade_id", "")
        execution = db.get_execution(tid)
        if execution is not None:
            trades.append(execution)

    if not trades:
        return {"error": "No execution records found", "n_matched": 0}

    # Load blockchain trades (best-effort)
    try:
        from mentat.research.attribution_bridge import compute_fee_accuracy

        # Try to load blockchain normalized trades from the research storage
        blockchain_trades: list[Any] = []
        try:
            from mentat.research.common.storage import ParquetStorage
            import os
            data_dir = os.environ.get("MENTAT_RESEARCH_DATA_DIR", "data/research")
            storage = ParquetStorage(data_dir)
            # Read blockchain trades if available
            from mentat.research.adapters.normalize import normalize_blockchain_trades
            from mentat.research.indexers.polymarket.models import BlockchainTrade
            raw_df = storage.read("polymarket/blockchain_trades")
            if raw_df is not None and not raw_df.empty:
                bt_models = [BlockchainTrade(**row) for row in raw_df.to_dict("records")]
                blockchain_trades = normalize_blockchain_trades(bt_models)
        except Exception:
            pass

        metrics = compute_fee_accuracy(trades, blockchain_trades)
        return metrics

    except ImportError:
        return {"error": "Research module not available", "n_matched": 0}
