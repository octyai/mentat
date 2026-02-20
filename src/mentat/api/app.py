# FastAPI app: health, list models, backtest. CORS for Crank Control (browser).

from __future__ import annotations

from mentat.log_config import configure_logging

configure_logging()

import os
from dataclasses import asdict
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from mentat.backtest import run_backtest_onnx

# Version for /api/health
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


def _cors_origins() -> list[str]:
    raw = os.environ.get("MENTAT_CORS_ORIGINS", "http://localhost:3000")
    return [o.strip() for o in raw.split(",") if o.strip()]


app = FastAPI(title="Mentat API", description="Backtest and ML for Crank Control", version=_version())
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins(),
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)


@app.get("/api/health")
def health() -> dict[str, Any]:
    """Health and version for Crank Control connectivity check."""
    return {"status": "ok", "version": _version()}


@app.get("/api/models")
def list_models() -> list[dict[str, Any]]:
    """List exported models (ONNX + feature_config + short_doc) in the models directory (MENTAT_MODELS_DIR or ./models)."""
    import json
    root = _models_dir()
    if not root.is_dir():
        return []
    result: list[dict[str, Any]] = []
    for onnx_path in sorted(root.glob("*.onnx")):
        base = onnx_path.stem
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
        result.append(item)
    return result


class BacktestRequest(BaseModel):
    data_path: str
    onnx_path: str
    feature_config_path: str
    include_equity_curve: bool = False


@app.post("/api/backtest")
def run_backtest(req: BacktestRequest) -> dict[str, Any]:
    """Run backtest from ONNX + feature config; paths are server-local (relative to cwd or MENTAT_BASE_DIR)."""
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

    try:
        result = run_backtest_onnx(
            data_path,
            onnx_path,
            feature_config_path,
            return_equity_curve=req.include_equity_curve,
        )
    except (ValueError, FileNotFoundError, NotADirectoryError) as e:
        raise HTTPException(status_code=400, detail=str(e))

    out = asdict(result)
    if not req.include_equity_curve:
        out.pop("equity_curve", None)
        out.pop("trade_pnls", None)
    return out
