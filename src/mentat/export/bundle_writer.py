# BundleWriter: write artifact bundles to a directory and maintain an index.

from __future__ import annotations

import hashlib
import json
import logging
import shutil
import subprocess
from pathlib import Path
from typing import Any

from mentat.export.artifact_schema import ArtifactBundle, BundleType

logger = logging.getLogger(__name__)


def _sha256_file(path: Path) -> str:
    """Compute SHA-256 hex digest of a file."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _git_commit() -> str | None:
    """Return current git commit hash, or None if not in a repo."""
    try:
        result = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        if result.returncode == 0:
            return result.stdout.strip()
    except Exception:
        pass
    return None


class BundleWriter:
    """Write an artifact bundle to a directory.

    Usage::

        writer = BundleWriter(
            output_dir=Path("artifacts/my_regime_run"),
            bundle_type=BundleType.REGIME,
            name="btc_regime_1d_20260302",
        )
        writer.add_file(Path("regime_rules.json"))         # copy into bundle dir
        writer.add_file(Path("regime_labels.parquet"))
        writer.add_file(Path("regime_stats.json"))
        writer.add_file(Path("transition_matrix.json"))
        writer.write_report("# Regime report\\n...")
        writer.finalize(dataset_hash="abc...", hyperparameters={...})

    ``finalize()`` writes ``bundle.json``, computes the metadata hash, and
    appends an entry to the artifacts index.
    """

    def __init__(
        self,
        output_dir: Path,
        bundle_type: BundleType,
        name: str,
        *,
        artifacts_index_path: Path | None = None,
    ) -> None:
        self.output_dir = Path(output_dir)
        self.bundle_type = bundle_type
        self.name = name
        self._artifacts_index_path = artifacts_index_path
        self._files: list[str] = []
        self._report_written = False

    def add_file(self, src: Path, *, dest_name: str | None = None) -> None:
        """Copy *src* into the bundle directory.

        Args:
            src: Source file path.
            dest_name: Override the filename inside the bundle (default: ``src.name``).
        """
        self.output_dir.mkdir(parents=True, exist_ok=True)
        dest_name = dest_name or src.name
        dest = self.output_dir / dest_name
        if dest.resolve() != Path(src).resolve():
            shutil.copy2(src, dest)
        self._files.append(dest_name)

    def add_json(self, name: str, data: Any) -> None:
        """Write a JSON artifact directly into the bundle directory."""
        self.output_dir.mkdir(parents=True, exist_ok=True)
        dest = self.output_dir / name
        dest.write_text(json.dumps(data, indent=2, default=str))
        self._files.append(name)

    def write_report(self, content: str) -> None:
        """Write ``report.md`` into the bundle directory."""
        self.output_dir.mkdir(parents=True, exist_ok=True)
        (self.output_dir / "report.md").write_text(content)
        if "report.md" not in self._files:
            self._files.append("report.md")
        self._report_written = True

    def finalize(self, **metadata_overrides: Any) -> ArtifactBundle:
        """Write ``bundle.json``, compute metadata hash, append to index.

        All keyword arguments are set on the :class:`ArtifactBundle` (e.g.
        ``dataset_hash``, ``hyperparameters``, ``seed``).

        Returns:
            The completed :class:`ArtifactBundle` instance.
        """
        bundle = ArtifactBundle(
            bundle_type=self.bundle_type,
            name=self.name,
            git_commit=_git_commit(),
            files=sorted(set(self._files)),
            **metadata_overrides,
        )

        # Compute model_artifact_hash for any ONNX file in the bundle
        for fname in self._files:
            if fname.endswith(".onnx"):
                onnx_path = self.output_dir / fname
                if onnx_path.is_file():
                    bundle.model_artifact_hash = _sha256_file(onnx_path)
                break

        # Write bundle.json (without metadata_hash first)
        bundle_path = self.output_dir / "bundle.json"
        bundle_data = bundle.to_dict()
        bundle_data.pop("metadata_hash", None)
        raw = json.dumps(bundle_data, indent=2, sort_keys=True, default=str)
        bundle.metadata_hash = _sha256_bytes(raw.encode())
        bundle_data["metadata_hash"] = bundle.metadata_hash

        bundle_path.write_text(json.dumps(bundle_data, indent=2, sort_keys=True, default=str))

        if "bundle.json" not in bundle.files:
            bundle.files.append("bundle.json")
            bundle.files.sort()

        logger.info(
            "bundle written type=%s name=%s path=%s files=%d",
            self.bundle_type.value,
            self.name,
            self.output_dir,
            len(bundle.files),
        )

        # Append to index
        self._append_index(bundle)

        return bundle

    # ------------------------------------------------------------------
    # Index management
    # ------------------------------------------------------------------

    def _index_path(self) -> Path:
        if self._artifacts_index_path is not None:
            return self._artifacts_index_path
        # Default: artifacts/index.json relative to output_dir's parent
        return self.output_dir.parent / "index.json"

    def _append_index(self, bundle: ArtifactBundle) -> None:
        """Append an entry to the artifacts index."""
        index_path = self._index_path()
        entries: list[dict[str, Any]] = []
        if index_path.is_file():
            try:
                entries = json.loads(index_path.read_text())
            except (json.JSONDecodeError, ValueError):
                logger.warning("corrupt index at %s; overwriting", index_path)
                entries = []

        entry = {
            "bundle_type": bundle.bundle_type.value,
            "name": bundle.name,
            "path": str(self.output_dir),
            "created_at": bundle.created_at,
            "metadata_hash": bundle.metadata_hash,
        }

        # Deduplicate by (name, bundle_type) — keep latest
        entries = [
            e for e in entries
            if not (e.get("name") == bundle.name and e.get("bundle_type") == bundle.bundle_type.value)
        ]
        entries.append(entry)

        index_path.parent.mkdir(parents=True, exist_ok=True)
        index_path.write_text(json.dumps(entries, indent=2, default=str))
        logger.info("index updated path=%s entries=%d", index_path, len(entries))
