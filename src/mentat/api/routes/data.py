"""Data download endpoints."""

from __future__ import annotations

import logging
import subprocess
import sys
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from mentat.api.singletons import _base_dir

logger = logging.getLogger(__name__)

router = APIRouter(tags=["data"])


def _data_scripts_dir() -> Path:
    base = _base_dir() or Path.cwd()
    # Scripts may live at repo root (mentat/scripts/) or next to api (mentat/src/mentat/api/ -> ../../.. = mentat)
    for candidate in [base / "scripts", base, Path(__file__).resolve().parent.parent.parent.parent / "scripts"]:
        if (candidate / "download_binance_historical.py").is_file():
            return candidate
    return base / "scripts"


class DownloadLatestRequest(BaseModel):
    """Optional overrides for download-latest (default: use scripts/binance_download_config.toml)."""
    config_path: str | None = Field(None, description="Relative or absolute path to TOML config (default: binance_download_config.toml under scripts)")
    force: bool = Field(False, description="Re-download existing zips")
    timeout_seconds: int = Field(600, ge=60, le=3600, description="Max time to wait for download (60–3600)")


@router.post("/api/data/download-latest")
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
