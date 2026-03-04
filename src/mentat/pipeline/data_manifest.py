# Data manifest: Parquet paths, timestamp range, row count for reproducibility and parity.

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd


def build_data_manifest(
    data_path: str | Path,
    from_directory: bool,
    df: pd.DataFrame,
    *,
    data_paths: list[str] | None = None,
    append_paths: list[str] | None = None,
    include_checksums: bool = False,
) -> dict[str, Any]:
    """Build a manifest dict describing the dataset used for a pipeline run.

    Used for reproducibility and parity: record which Parquet file(s) and
    timestamp range were loaded so Crank or another process can reproduce the run.

    Args:
        data_path: Path to file or directory (as used when not using data_paths).
        from_directory: True if data_path is a directory of Parquet files.
        df: Loaded DataFrame (after time/symbol filters); used for timestamp range and row count.
        data_paths: If set (multi-symbol run), use these paths for manifest instead of data_path.
        append_paths: If set (incremental/append load), list of paths appended to base data.
        include_checksums: If True, add sha256 hex digest per file (slower for large files).

    Returns:
        Dict with keys: data_path or data_paths, timestamp_min, timestamp_max, rows_total;
        optionally checksums per path.
    """
    manifest: dict[str, Any] = {
        "rows_total": int(len(df)),
    }
    if "timestamp" in df.columns and len(df) > 0:
        manifest["timestamp_min"] = int(df["timestamp"].min())
        manifest["timestamp_max"] = int(df["timestamp"].max())
    else:
        manifest["timestamp_min"] = None
        manifest["timestamp_max"] = None

    if data_paths:
        manifest["data_paths"] = list(data_paths)
        if include_checksums:
            _add_checksums(manifest, manifest["data_paths"])
    elif from_directory:
        data_path = Path(data_path)
        if data_path.is_dir():
            paths = sorted(data_path.glob("*.parquet"))
            manifest["data_paths"] = [str(p.resolve()) for p in paths]
            if include_checksums:
                _add_checksums(manifest, manifest["data_paths"])
        else:
            manifest["data_path"] = str(data_path.resolve())
            if include_checksums:
                _add_checksums(manifest, [manifest["data_path"]])
    else:
        manifest["data_path"] = str(Path(data_path).resolve())
        if include_checksums:
            _add_checksums(manifest, [manifest["data_path"]])
    if append_paths:
        manifest["append_paths"] = list(append_paths)
        if include_checksums:
            checks = manifest.get("checksums", {})
            for p in append_paths:
                if p not in checks:
                    import hashlib
                    h = hashlib.sha256()
                    with open(p, "rb") as f:
                        for chunk in iter(lambda: f.read(1 << 20), b""):
                            h.update(chunk)
                    checks[p] = h.hexdigest()
            manifest["checksums"] = checks
    return manifest


def _add_checksums(manifest: dict[str, Any], paths: list[str]) -> None:
    """Add 'checksums' key: path -> sha256 hex. Modifies manifest in place."""
    import hashlib
    checksums: dict[str, str] = {}
    for p in paths:
        h = hashlib.sha256()
        with open(p, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        checksums[p] = h.hexdigest()
    manifest["checksums"] = checksums


def write_data_manifest(path: str | Path, manifest: dict[str, Any]) -> None:
    """Write manifest dict to JSON file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w") as f:
        json.dump(manifest, f, indent=2)
