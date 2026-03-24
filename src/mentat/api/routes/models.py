"""Model registry routes: list, get, upload, delete, contract, drift, compare, and /api/ml/* aliases."""

from __future__ import annotations

import json
import logging
import shutil
import tempfile
import zipfile
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from mentat.api.singletons import (
    _max_upload_bytes,
    _models_dir,
    _validate_model_name,
)
from mentat.export.feature_stats import compare_feature_stats
from mentat.export.validate_export import validate_onnx_feature_config

logger = logging.getLogger(__name__)

router = APIRouter(tags=["models"])


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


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


# ---------------------------------------------------------------------------
# Pydantic models
# ---------------------------------------------------------------------------


class DriftRequest(BaseModel):
    """Current feature stats (mean, std per feature) to compare to stored baseline."""

    feature_stats: dict[str, dict[str, float]]


# ---------------------------------------------------------------------------
# Endpoints — /api/models/*
# ---------------------------------------------------------------------------


@router.get("/api/models")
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


@router.get("/api/models/{model_name}")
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


@router.delete("/api/models/{model_name}")
def delete_model(model_name: str) -> dict[str, Any]:
    """Remove a model and its artifacts from the registry. For Crank Control ML page."""
    return _delete_model_artifacts(model_name)


@router.post("/api/models/upload")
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


@router.get("/api/models/compare")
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


@router.get("/api/models/{model_name}/contract")
def get_model_contract(model_name: str) -> dict[str, Any]:
    """Per-model feature contract (name, type, expected range, normalization). See API_CONTRACT."""
    return _get_model_contract(model_name)


@router.get("/api/models/{model_name}/feature_stats")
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


@router.post("/api/models/{model_name}/drift")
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


# ---------------------------------------------------------------------------
# Endpoints — /api/ml/* aliases
# ---------------------------------------------------------------------------


@router.get("/api/ml/health")
def ml_health() -> dict[str, Any]:
    """Alias for GET /api/health so Crank Control can use base path /api/ml for health check."""
    from mentat.api.app import health
    return health()


@router.get("/api/ml/models")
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


@router.get("/api/ml/models/{model_id}")
def get_ml_model(model_id: str, request: Request) -> dict[str, Any]:
    """Single model metadata; alias for GET /api/models/{name} for Crank Control."""
    if model_id == "compare":
        include_curves = request.query_params.get("include_curves", "").strip().lower() in ("1", "true", "yes", "on")
        return compare_ml_models(model_ids=request.query_params.get("model_ids"), include_curves=include_curves)
    return get_model(model_id, request)


@router.post("/api/ml/models")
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


@router.delete("/api/ml/models/{model_id}")
def delete_ml_model(model_id: str) -> dict[str, Any]:
    """Alias for DELETE /api/models/{name} so Crank Control can use base path /api/ml."""
    return _delete_model_artifacts(model_id)


@router.get("/api/ml/models/{model_id}/contract")
def get_ml_model_contract(model_id: str) -> dict[str, Any]:
    """Alias for GET /api/models/{name}/contract for Crank Control (feature contract table)."""
    return _get_model_contract(model_id)


@router.get("/api/ml/models/{model_id}/feature_stats")
def get_ml_model_feature_stats(model_id: str) -> dict[str, Any]:
    """Alias for GET /api/models/{name}/feature_stats (baseline for drift)."""
    return get_model_feature_stats(model_id)


@router.post("/api/ml/models/{model_id}/drift")
def post_ml_model_drift(model_id: str, req: DriftRequest) -> dict[str, Any]:
    """Alias for POST /api/models/{name}/drift (compare current stats to baseline)."""
    return post_model_drift(model_id, req)


@router.get("/api/ml/models/compare")
def compare_ml_models(
    model_ids: str | None = Query(None, description="Comma-separated model ids. If omitted, compare all models in registry."),
    include_curves: bool = Query(False, description="Include ROC curve arrays when available."),
) -> dict[str, Any]:
    """Alias for GET /api/models/compare for Crank Control ML base path."""
    return compare_models(model_ids=model_ids, include_curves=include_curves)
