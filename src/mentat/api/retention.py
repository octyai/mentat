"""Data retention policies: auto-purge old records by configurable TTL."""

from __future__ import annotations

import logging
import os
import threading
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class RetentionPolicy:
    """Configurable retention policy for a data category.

    Args:
        name: Human-readable policy name.
        ttl_days: Records older than this many days are eligible for purge.
        enabled: Whether this policy is active.
    """
    name: str
    ttl_days: int = 90
    enabled: bool = True

    def cutoff_iso(self) -> str:
        """ISO timestamp for the retention cutoff (now - ttl_days)."""
        cutoff = datetime.now(timezone.utc) - timedelta(days=self.ttl_days)
        return cutoff.isoformat()

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "ttl_days": self.ttl_days,
            "enabled": self.enabled,
            "cutoff": self.cutoff_iso(),
        }


@dataclass
class RetentionResult:
    """Result of a retention purge operation."""
    policy_name: str
    records_purged: int
    cutoff: str
    duration_ms: float
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "policy_name": self.policy_name,
            "records_purged": self.records_purged,
            "cutoff": self.cutoff,
            "duration_ms": round(self.duration_ms, 2),
        }
        if self.error:
            d["error"] = self.error
        return d


class RetentionManager:
    """Manages retention policies and executes purge operations.

    Policies are loaded from environment variables:
      MENTAT_RETENTION_JOBS_TTL_DAYS (default: 90)
      MENTAT_RETENTION_EXECUTIONS_TTL_DAYS (default: 180)
      MENTAT_RETENTION_ALERTS_TTL_DAYS (default: 60)
      MENTAT_RETENTION_SNAPSHOTS_TTL_DAYS (default: 365)
      MENTAT_RETENTION_PREDICTIONS_TTL_DAYS (default: 180)
      MENTAT_RETENTION_RETRAINING_TTL_DAYS (default: 180)
      MENTAT_RETENTION_QUALITY_TTL_DAYS (default: 90)
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._policies: dict[str, RetentionPolicy] = {}
        self._history: list[RetentionResult] = []
        self._load_policies()

    def _env_ttl(self, key: str, default: int) -> int:
        """Read TTL from env var, with fallback."""
        raw = os.environ.get(key, "").strip()
        if raw:
            try:
                return max(1, int(raw))
            except ValueError:
                pass
        return default

    def _load_policies(self) -> None:
        """Load retention policies from env vars."""
        self._policies = {
            "jobs": RetentionPolicy("jobs", self._env_ttl("MENTAT_RETENTION_JOBS_TTL_DAYS", 90)),
            "executions": RetentionPolicy("executions", self._env_ttl("MENTAT_RETENTION_EXECUTIONS_TTL_DAYS", 180)),
            "alerts": RetentionPolicy("alerts", self._env_ttl("MENTAT_RETENTION_ALERTS_TTL_DAYS", 60)),
            "snapshots": RetentionPolicy("snapshots", self._env_ttl("MENTAT_RETENTION_SNAPSHOTS_TTL_DAYS", 365)),
            "predictions": RetentionPolicy("predictions", self._env_ttl("MENTAT_RETENTION_PREDICTIONS_TTL_DAYS", 180)),
            "retraining": RetentionPolicy("retraining", self._env_ttl("MENTAT_RETENTION_RETRAINING_TTL_DAYS", 180)),
            "quality_history": RetentionPolicy("quality_history", self._env_ttl("MENTAT_RETENTION_QUALITY_TTL_DAYS", 90)),
        }

    def get_policies(self) -> list[dict[str, Any]]:
        """Get all policies as dicts."""
        with self._lock:
            return [p.to_dict() for p in self._policies.values()]

    def get_policy(self, name: str) -> RetentionPolicy | None:
        """Get a specific policy by name."""
        with self._lock:
            return self._policies.get(name)

    def update_policy(self, name: str, *, ttl_days: int | None = None, enabled: bool | None = None) -> dict[str, Any] | None:
        """Update a policy. Returns updated policy dict or None if not found."""
        with self._lock:
            policy = self._policies.get(name)
            if policy is None:
                return None
            if ttl_days is not None:
                policy.ttl_days = max(1, ttl_days)
            if enabled is not None:
                policy.enabled = enabled
            return policy.to_dict()

    @staticmethod
    def _get_backend(db: Any) -> Any:
        """Get the DatabaseBackend from a DB module instance.

        Supports both new-style (has _backend) and legacy (has _get_conn/_return_conn).
        """
        return getattr(db, "_backend", None)

    def purge_job_store(self, store: Any) -> RetentionResult:
        """Purge old records from a JobStore instance."""
        import time
        policy = self._policies["jobs"]
        cutoff = policy.cutoff_iso()
        start = time.monotonic()
        try:
            if not policy.enabled:
                return RetentionResult("jobs", 0, cutoff, 0.0)
            count = store.purge_older_than(cutoff, timestamp_field="created_at")
            duration = (time.monotonic() - start) * 1000
            result = RetentionResult("jobs", count, cutoff, duration)
        except Exception as e:
            duration = (time.monotonic() - start) * 1000
            result = RetentionResult("jobs", 0, cutoff, duration, error=str(e))
            logger.warning("retention purge failed for jobs: %s", e)
        with self._lock:
            self._history.append(result)
        return result

    def purge_executions(self, db: Any) -> RetentionResult:
        """Purge old execution_results from ExecutionDB."""
        import time
        policy = self._policies["executions"]
        cutoff = policy.cutoff_iso()
        start = time.monotonic()
        try:
            if not policy.enabled:
                return RetentionResult("executions", 0, cutoff, 0.0)
            backend = self._get_backend(db)
            if backend is not None:
                count = backend.execute(
                    "DELETE FROM execution_results WHERE created_at < %s", (cutoff,)
                )
            else:
                conn = db._get_conn()
                try:
                    cursor = conn.execute(
                        "DELETE FROM execution_results WHERE created_at < ?", (cutoff,)
                    )
                    conn.commit()
                    count = cursor.rowcount
                finally:
                    db._return_conn(conn)
            duration = (time.monotonic() - start) * 1000
            result = RetentionResult("executions", count, cutoff, duration)
        except Exception as e:
            duration = (time.monotonic() - start) * 1000
            result = RetentionResult("executions", 0, cutoff, duration, error=str(e))
            logger.warning("retention purge failed for executions: %s", e)
        with self._lock:
            self._history.append(result)
        return result

    def purge_predictions(self, db: Any) -> RetentionResult:
        """Purge old prediction_records from ExecutionDB."""
        import time
        policy = self._policies["predictions"]
        cutoff = policy.cutoff_iso()
        start = time.monotonic()
        try:
            if not policy.enabled:
                return RetentionResult("predictions", 0, cutoff, 0.0)
            backend = self._get_backend(db)
            if backend is not None:
                count = backend.execute(
                    "DELETE FROM prediction_records WHERE created_at < %s", (cutoff,)
                )
            else:
                conn = db._get_conn()
                try:
                    cursor = conn.execute(
                        "DELETE FROM prediction_records WHERE created_at < ?", (cutoff,)
                    )
                    conn.commit()
                    count = cursor.rowcount
                finally:
                    db._return_conn(conn)
            duration = (time.monotonic() - start) * 1000
            result = RetentionResult("predictions", count, cutoff, duration)
        except Exception as e:
            duration = (time.monotonic() - start) * 1000
            result = RetentionResult("predictions", 0, cutoff, duration, error=str(e))
            logger.warning("retention purge failed for predictions: %s", e)
        with self._lock:
            self._history.append(result)
        return result

    def purge_snapshots(self, db: Any) -> RetentionResult:
        """Purge old model_performance_snapshots from ExecutionDB."""
        import time
        policy = self._policies["snapshots"]
        cutoff = policy.cutoff_iso()
        start = time.monotonic()
        try:
            if not policy.enabled:
                return RetentionResult("snapshots", 0, cutoff, 0.0)
            backend = self._get_backend(db)
            if backend is not None:
                count = backend.execute(
                    "DELETE FROM model_performance_snapshots WHERE snapshot_at < %s", (cutoff,)
                )
            else:
                conn = db._get_conn()
                try:
                    cursor = conn.execute(
                        "DELETE FROM model_performance_snapshots WHERE snapshot_at < ?", (cutoff,)
                    )
                    conn.commit()
                    count = cursor.rowcount
                finally:
                    db._return_conn(conn)
            duration = (time.monotonic() - start) * 1000
            result = RetentionResult("snapshots", count, cutoff, duration)
        except Exception as e:
            duration = (time.monotonic() - start) * 1000
            result = RetentionResult("snapshots", 0, cutoff, duration, error=str(e))
            logger.warning("retention purge failed for snapshots: %s", e)
        with self._lock:
            self._history.append(result)
        return result

    def purge_alerts(self, db: Any) -> RetentionResult:
        """Purge old acknowledged alerts from MonitorDB."""
        import time
        policy = self._policies["alerts"]
        cutoff = policy.cutoff_iso()
        start = time.monotonic()
        try:
            if not policy.enabled:
                return RetentionResult("alerts", 0, cutoff, 0.0)
            backend = self._get_backend(db)
            if backend is not None:
                count = backend.execute(
                    "DELETE FROM alerts WHERE timestamp < %s AND acknowledged = 1", (cutoff,)
                )
            else:
                conn = db._get_conn()
                try:
                    cursor = conn.execute(
                        "DELETE FROM alerts WHERE timestamp < ? AND acknowledged = 1", (cutoff,)
                    )
                    conn.commit()
                    count = cursor.rowcount
                finally:
                    db._return_conn(conn)
            duration = (time.monotonic() - start) * 1000
            result = RetentionResult("alerts", count, cutoff, duration)
        except Exception as e:
            duration = (time.monotonic() - start) * 1000
            result = RetentionResult("alerts", 0, cutoff, duration, error=str(e))
            logger.warning("retention purge failed for alerts: %s", e)
        with self._lock:
            self._history.append(result)
        return result

    def purge_quality_history(self, db: Any) -> RetentionResult:
        """Purge old quality_history from MonitorDB."""
        import time
        policy = self._policies["quality_history"]
        cutoff = policy.cutoff_iso()
        start = time.monotonic()
        try:
            if not policy.enabled:
                return RetentionResult("quality_history", 0, cutoff, 0.0)
            backend = self._get_backend(db)
            if backend is not None:
                count = backend.execute(
                    "DELETE FROM quality_history WHERE timestamp < %s", (cutoff,)
                )
            else:
                conn = db._get_conn()
                try:
                    cursor = conn.execute(
                        "DELETE FROM quality_history WHERE timestamp < ?", (cutoff,)
                    )
                    conn.commit()
                    count = cursor.rowcount
                finally:
                    db._return_conn(conn)
            duration = (time.monotonic() - start) * 1000
            result = RetentionResult("quality_history", count, cutoff, duration)
        except Exception as e:
            duration = (time.monotonic() - start) * 1000
            result = RetentionResult("quality_history", 0, cutoff, duration, error=str(e))
            logger.warning("retention purge failed for quality_history: %s", e)
        with self._lock:
            self._history.append(result)
        return result

    def purge_retraining(self, queue: Any) -> RetentionResult:
        """Purge old completed/failed/rejected retraining requests."""
        import time
        policy = self._policies["retraining"]
        cutoff = policy.cutoff_iso()
        start = time.monotonic()
        try:
            if not policy.enabled:
                return RetentionResult("retraining", 0, cutoff, 0.0)
            backend = self._get_backend(queue)
            if backend is not None:
                count = backend.execute(
                    "DELETE FROM retraining_requests WHERE created_at < %s AND status IN ('completed', 'failed', 'rejected')",
                    (cutoff,),
                )
            else:
                conn = queue._get_conn()
                try:
                    cursor = conn.execute(
                        "DELETE FROM retraining_requests WHERE created_at < ? AND status IN ('completed', 'failed', 'rejected')",
                        (cutoff,),
                    )
                    conn.commit()
                    count = cursor.rowcount
                finally:
                    queue._return_conn(conn)
            duration = (time.monotonic() - start) * 1000
            result = RetentionResult("retraining", count, cutoff, duration)
        except Exception as e:
            duration = (time.monotonic() - start) * 1000
            result = RetentionResult("retraining", 0, cutoff, duration, error=str(e))
            logger.warning("retention purge failed for retraining: %s", e)
        with self._lock:
            self._history.append(result)
        return result

    def purge_all(
        self,
        *,
        job_stores: list[Any] | None = None,
        execution_db: Any | None = None,
        monitor_db: Any | None = None,
        retraining_queue: Any | None = None,
    ) -> list[dict[str, Any]]:
        """Run all enabled retention policies. Returns list of results."""
        results: list[RetentionResult] = []
        if job_stores:
            for store in job_stores:
                results.append(self.purge_job_store(store))
        if execution_db:
            results.append(self.purge_executions(execution_db))
            results.append(self.purge_predictions(execution_db))
            results.append(self.purge_snapshots(execution_db))
        if monitor_db:
            results.append(self.purge_alerts(monitor_db))
            results.append(self.purge_quality_history(monitor_db))
        if retraining_queue:
            results.append(self.purge_retraining(retraining_queue))

        total = sum(r.records_purged for r in results)
        logger.info("retention purge complete: %d total records purged across %d policies", total, len(results))
        return [r.to_dict() for r in results]

    def get_history(self, limit: int = 50) -> list[dict[str, Any]]:
        """Get recent purge history."""
        with self._lock:
            return [r.to_dict() for r in self._history[-limit:]]
