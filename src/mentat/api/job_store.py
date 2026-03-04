"""Thread-safe in-memory job store with JSON persistence."""

from __future__ import annotations

import json
import logging
import os
import threading
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class JobStore:
    """Thread-safe in-memory job store with ordered keys and JSON file persistence.

    Replaces the 4 duplicated job store patterns (backtest, parameter_search,
    inference, ruin) in app.py with a single reusable class.

    Thread safety: All reads/writes are protected by a threading.Lock.
    Persistence: Atomic JSON writes via tempfile + os.replace.
    """

    def __init__(
        self,
        name: str,
        max_jobs: int = 1000,
        env_var: str | None = None,
        default_filename: str | None = None,
    ) -> None:
        self.name = name
        self.max_jobs = max_jobs
        self._env_var = env_var
        self._default_filename = default_filename or f"{name}_jobs.json"
        self._lock = threading.Lock()
        self._jobs: dict[str, dict[str, Any]] = {}
        self._order: list[str] = []
        self._loaded = False
        self._loaded_from: Path | None = None

    # ------------------------------------------------------------------
    # Internal helpers (caller must hold self._lock)
    # ------------------------------------------------------------------

    def _resolve_path(self) -> Path:
        """Resolve persistence file path from env var or default."""
        if self._env_var:
            raw = os.environ.get(self._env_var)
            if raw and raw.strip():
                return Path(raw.strip()).resolve()
        return (Path.cwd() / ".mentat" / self._default_filename).resolve()

    def _ensure_loaded(self) -> None:
        """Lazy-load from disk if not yet loaded or path changed. Must hold lock."""
        path = self._resolve_path()
        if self._loaded and self._loaded_from == path:
            return
        self._jobs.clear()
        self._order.clear()
        if path.is_file():
            try:
                with open(path, encoding="utf-8") as f:
                    payload = json.load(f)
                order = payload.get("order")
                jobs = payload.get("jobs")
                if isinstance(order, list) and isinstance(jobs, dict):
                    for jid in order:
                        if (
                            isinstance(jid, str)
                            and jid in jobs
                            and isinstance(jobs[jid], dict)
                        ):
                            self._order.append(jid)
                            self._jobs[jid] = jobs[jid]
            except (OSError, json.JSONDecodeError) as exc:
                logger.warning(
                    "Failed to load %s jobs from %s: %s", self.name, path, exc
                )
        self._loaded = True
        self._loaded_from = path

    def _persist(self) -> None:
        """Best-effort atomic write to disk. Must hold lock."""
        path = self._resolve_path()
        payload = {"order": self._order, "jobs": self._jobs}
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path = path.with_suffix(path.suffix + ".tmp")
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=True)
            os.replace(tmp_path, path)
        except OSError as exc:
            logger.warning(
                "Failed to persist %s jobs to %s: %s", self.name, path, exc
            )

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def insert(self, job_id: str, job: dict[str, Any]) -> None:
        """Insert or update a job. Evicts oldest if over capacity."""
        with self._lock:
            self._ensure_loaded()
            self._jobs[job_id] = job
            if job_id in self._order:
                self._order.remove(job_id)
            self._order.append(job_id)
            # Evict oldest if over capacity
            while len(self._order) > self.max_jobs:
                old_id = self._order.pop(0)
                self._jobs.pop(old_id, None)
            self._persist()

    def get(self, job_id: str) -> dict[str, Any] | None:
        """Get a job by ID, or None."""
        with self._lock:
            self._ensure_loaded()
            return self._jobs.get(job_id)

    def update(self, job_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
        """Update fields of a job in-place. Returns updated job or None if not found."""
        with self._lock:
            self._ensure_loaded()
            job = self._jobs.get(job_id)
            if job is None:
                return None
            job.update(updates)
            self._persist()
            return job

    def list_jobs(
        self, limit: int | None = None, offset: int = 0
    ) -> list[dict[str, Any]]:
        """List jobs in insertion order (newest first). Optional pagination."""
        with self._lock:
            self._ensure_loaded()
            # Return newest-first for API consumers
            ids = list(reversed(self._order))
            if offset:
                ids = ids[offset:]
            if limit is not None:
                ids = ids[:limit]
            return [self._jobs[jid] for jid in ids if jid in self._jobs]

    def count(self) -> int:
        """Number of jobs in store."""
        with self._lock:
            self._ensure_loaded()
            return len(self._order)

    def delete(self, job_id: str) -> bool:
        """Delete a job. Returns True if existed."""
        with self._lock:
            self._ensure_loaded()
            if job_id not in self._jobs:
                return False
            del self._jobs[job_id]
            if job_id in self._order:
                self._order.remove(job_id)
            self._persist()
            return True

    def flush(self) -> None:
        """Force persist current state to disk."""
        with self._lock:
            if self._loaded:
                self._persist()

    def clear(self) -> None:
        """Clear all jobs and persist empty state."""
        with self._lock:
            self._jobs.clear()
            self._order.clear()
            self._loaded = True
            self._persist()

    def purge_older_than(
        self, cutoff_iso: str, timestamp_field: str = "created_at"
    ) -> int:
        """Remove jobs with timestamp_field < cutoff_iso. Returns count removed."""
        with self._lock:
            self._ensure_loaded()
            to_remove: list[str] = []
            for jid in self._order:
                job = self._jobs.get(jid)
                if job and job.get(timestamp_field, "") < cutoff_iso:
                    to_remove.append(jid)
            for jid in to_remove:
                self._jobs.pop(jid, None)
                self._order.remove(jid)
            if to_remove:
                self._persist()
            return len(to_remove)
