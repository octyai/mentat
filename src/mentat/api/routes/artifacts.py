from __future__ import annotations

import json
import logging
from typing import Any

from fastapi import APIRouter, HTTPException

from mentat.api.singletons import _artifacts_dir

logger = logging.getLogger(__name__)

router = APIRouter(tags=["artifacts"])


@router.get("/api/artifacts")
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


@router.get("/api/ml/artifacts")
def list_ml_artifacts() -> list[dict[str, Any]]:
    """Alias under /api/ml for Crank Control."""
    return list_artifacts()


@router.get("/api/artifacts/{bundle_name}/files/{filename}")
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
