"""Background scheduler for periodic drift monitoring and maintenance tasks."""

from __future__ import annotations

import importlib
import logging
import os
import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Callable

logger = logging.getLogger(__name__)


def _try_emit(event_type: str, payload: dict) -> None:
    """Emit an event to the bus if available. Never raises."""
    try:
        from mentat.api.event_bus import EventType, get_event_bus
        bus = get_event_bus()
        if bus is not None:
            bus.publish(EventType(event_type), payload)
    except Exception:
        pass


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass
class ScheduledJob:
    """A registered periodic job."""
    job_id: str
    name: str
    interval_seconds: int
    callback: Callable[[], Any]
    enabled: bool = True
    last_run: str | None = None
    last_status: str | None = None  # "ok" | "error"
    last_error: str | None = None
    last_duration_ms: float | None = None
    run_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "job_id": self.job_id,
            "name": self.name,
            "interval_seconds": self.interval_seconds,
            "enabled": self.enabled,
            "last_run": self.last_run,
            "last_status": self.last_status,
            "last_error": self.last_error,
            "last_duration_ms": self.last_duration_ms,
            "run_count": self.run_count,
        }


class MentatScheduler:
    """Lightweight background scheduler using threading.

    Runs periodic jobs in daemon threads. Each job has its own timer loop.
    Thread-safe: all state is protected by a lock.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._jobs: dict[str, ScheduledJob] = {}
        self._timers: dict[str, threading.Event] = {}  # Stop events per job
        self._threads: dict[str, threading.Thread] = {}
        self._running = False

    def add_job(
        self,
        job_id: str,
        name: str,
        callback: Callable[[], Any],
        interval_seconds: int = 300,
        enabled: bool = True,
    ) -> None:
        """Register a periodic job. Does not start it until scheduler is started."""
        with self._lock:
            self._jobs[job_id] = ScheduledJob(
                job_id=job_id,
                name=name,
                interval_seconds=interval_seconds,
                callback=callback,
                enabled=enabled,
            )
            self._timers[job_id] = threading.Event()

    def start(self) -> None:
        """Start all enabled jobs."""
        with self._lock:
            if self._running:
                return
            self._running = True
            for job_id, job in self._jobs.items():
                if job.enabled:
                    self._start_job_thread(job_id)
            logger.info("scheduler started with %d jobs", len(self._jobs))

    def _start_job_thread(self, job_id: str) -> None:
        """Start the timer thread for a job. Must hold lock."""
        stop_event = self._timers.get(job_id)
        if stop_event is None:
            stop_event = threading.Event()
            self._timers[job_id] = stop_event
        stop_event.clear()

        job = self._jobs[job_id]

        def _run_loop() -> None:
            while not stop_event.is_set():
                # Wait for the interval (or until stopped)
                if stop_event.wait(timeout=job.interval_seconds):
                    break  # Stop event was set
                if not job.enabled:
                    continue
                self._execute_job(job)

        thread = threading.Thread(
            target=_run_loop, name=f"mentat-sched-{job_id}", daemon=True
        )
        self._threads[job_id] = thread
        thread.start()

    def _execute_job(self, job: ScheduledJob) -> None:
        """Execute a single job and record results."""
        start = time.monotonic()
        try:
            job.callback()
            duration = (time.monotonic() - start) * 1000
            with self._lock:
                job.last_run = _now_iso()
                job.last_status = "ok"
                job.last_error = None
                job.last_duration_ms = round(duration, 2)
                job.run_count += 1
            _try_emit("scheduler.job_completed", {"job_id": job.job_id, "duration_ms": round(duration, 2)})
            try:
                from mentat.api.prometheus import SCHEDULER_JOB_DURATION, SCHEDULER_JOB_TOTAL
                SCHEDULER_JOB_DURATION.labels(job_id=job.job_id).observe(duration / 1000.0)
                SCHEDULER_JOB_TOTAL.labels(job_id=job.job_id, status="ok").inc()
            except Exception:
                pass
            logger.debug("scheduler job %s completed in %.1fms", job.job_id, duration)
        except Exception as e:
            duration = (time.monotonic() - start) * 1000
            with self._lock:
                job.last_run = _now_iso()
                job.last_status = "error"
                job.last_error = str(e)
                job.last_duration_ms = round(duration, 2)
                job.run_count += 1
            _try_emit("scheduler.job_failed", {"job_id": job.job_id, "error": str(e), "duration_ms": round(duration, 2)})
            try:
                from mentat.api.prometheus import SCHEDULER_JOB_DURATION, SCHEDULER_JOB_TOTAL
                SCHEDULER_JOB_DURATION.labels(job_id=job.job_id).observe(duration / 1000.0)
                SCHEDULER_JOB_TOTAL.labels(job_id=job.job_id, status="error").inc()
            except Exception:
                pass
            logger.warning("scheduler job %s failed: %s", job.job_id, e)

    def stop(self) -> None:
        """Stop all jobs gracefully."""
        with self._lock:
            self._running = False
            for stop_event in self._timers.values():
                stop_event.set()
        # Wait for threads to finish (with timeout)
        for thread in self._threads.values():
            thread.join(timeout=5.0)
        with self._lock:
            self._threads.clear()
        logger.info("scheduler stopped")

    def trigger_job(self, job_id: str) -> dict[str, Any] | None:
        """Manually trigger a job to run immediately. Returns result dict or None if not found."""
        with self._lock:
            job = self._jobs.get(job_id)
        if job is None:
            return None
        self._execute_job(job)
        return job.to_dict()

    def get_status(self) -> dict[str, Any]:
        """Get scheduler status and all job statuses."""
        with self._lock:
            return {
                "running": self._running,
                "jobs": [j.to_dict() for j in self._jobs.values()],
                "total_jobs": len(self._jobs),
            }

    def configure_job(
        self,
        job_id: str,
        *,
        interval_seconds: int | None = None,
        enabled: bool | None = None,
    ) -> dict[str, Any] | None:
        """Update a job's configuration. Returns updated job dict or None."""
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return None
            if interval_seconds is not None:
                job.interval_seconds = max(10, interval_seconds)
            if enabled is not None:
                was_enabled = job.enabled
                job.enabled = enabled
                # Start/stop thread as needed
                if enabled and not was_enabled and self._running:
                    self._start_job_thread(job_id)
                elif not enabled and was_enabled:
                    stop_event = self._timers.get(job_id)
                    if stop_event:
                        stop_event.set()
            return job.to_dict()

    @property
    def is_running(self) -> bool:
        return self._running


def _is_remote_crank_active() -> bool:
    """Check if a remote crank instance is running (shares the same RPC key).

    Returns False when:
      - FORCE_RPC=1 is set (explicit bypass)
      - CRANK_HEALTH_URL is not configured
      - The health endpoint doesn't respond within 3 seconds
      - We're running on the same host as crank (localhost check succeeds)
    """
    if os.environ.get("FORCE_RPC", "") == "1":
        return False

    url = os.environ.get("CRANK_HEALTH_URL", "").strip()
    if not url:
        return False

    try:
        import urllib.request
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=3) as resp:
            return resp.status == 200
    except Exception:
        return False


def create_default_scheduler() -> MentatScheduler:
    """Create scheduler with default drift monitoring jobs.

    Job intervals are configurable via env vars:
      MENTAT_SCHED_LEADER_CHECK_SECONDS (default: 300 = 5 min)
      MENTAT_SCHED_EXECUTION_CHECK_SECONDS (default: 600 = 10 min)
      MENTAT_SCHED_RETENTION_CHECK_SECONDS (default: 86400 = 24 hrs)
    """
    scheduler = MentatScheduler()

    leader_interval = _env_int("MENTAT_SCHED_LEADER_CHECK_SECONDS", 300)
    execution_interval = _env_int("MENTAT_SCHED_EXECUTION_CHECK_SECONDS", 600)
    retention_interval = _env_int("MENTAT_SCHED_RETENTION_CHECK_SECONDS", 86400)

    def _check_leaders() -> None:
        """Check all monitored leaders for quality drift."""
        try:
            _app = importlib.import_module("mentat.api.singletons")
            from mentat.polymarket.monitor import MonitorConfig, run_monitor_check

            db = _app._get_monitor_db()
            cache = _app._POLYMARKET_CACHE
            configs = _app._MONITOR_CONFIGS
            addresses = list(cache.keys())
            for addr in addresses:
                try:
                    overrides = configs.get(addr, {})
                    config = MonitorConfig(**overrides)
                    run_monitor_check(addr, db, cache, config)
                except Exception as e:
                    logger.debug("leader check %s failed: %s", addr, e)
            if addresses:
                logger.info("leader drift check completed for %d addresses", len(addresses))
        except Exception as e:
            logger.warning("leader drift check failed: %s", e)

    def _check_executions() -> None:
        """Run execution drift detection for all models with recent trades."""
        try:
            _app = importlib.import_module("mentat.api.singletons")
            from mentat.execution.drift_detector import run_execution_monitor_check
            from mentat.execution.retraining import maybe_trigger_retraining
            from mentat.polymarket.monitor import MonitorConfig

            db = _app._get_execution_db()
            queue = _app._get_retraining_queue()
            config = MonitorConfig()
            # Get distinct model_ids from recent executions
            rows = db._backend.fetch_all(
                "SELECT model_id FROM execution_results "
                "GROUP BY model_id "
                "ORDER BY MAX(timestamp_ms) DESC LIMIT 50"
            )
            model_ids = [r["model_id"] for r in rows]
            for mid in model_ids:
                try:
                    alerts = run_execution_monitor_check(model_id=mid, db=db, config=config)
                    if alerts:
                        maybe_trigger_retraining(model_id=mid, strategy_id="", alerts=alerts, queue=queue)
                except Exception as e:
                    logger.debug("execution check %s failed: %s", mid, e)
            if model_ids:
                logger.info("execution drift check completed for %d models", len(model_ids))
        except Exception as e:
            logger.warning("execution drift check failed: %s", e)

    def _run_retention() -> None:
        """Run data retention purge across all stores."""
        try:
            _app = importlib.import_module("mentat.api.singletons")
            mgr = _app._get_retention_manager()
            execution_db = monitor_db = retraining_queue = None
            try:
                execution_db = _app._get_execution_db()
            except Exception:
                pass
            try:
                monitor_db = _app._get_monitor_db()
            except Exception:
                pass
            try:
                retraining_queue = _app._get_retraining_queue()
            except Exception:
                pass
            results = mgr.purge_all(
                job_stores=[_app._backtest_store, _app._param_search_store,
                            _app._inference_store, _app._ruin_store],
                execution_db=execution_db,
                monitor_db=monitor_db,
                retraining_queue=retraining_queue,
            )
            total = sum(r.get("records_purged", 0) for r in results)
            if total > 0:
                logger.info("retention purge completed: %d records purged", total)
        except Exception as e:
            logger.warning("retention purge failed: %s", e)

    def _heartbeat() -> None:
        """Publish a heartbeat event so SSE subscribers know the bus is alive."""
        try:
            from mentat.api.event_bus import EventType, get_event_bus
            bus = get_event_bus()
            if bus is not None:
                bus.publish(EventType.HEARTBEAT, {"source": "scheduler"})
        except Exception:
            pass

    scheduler.add_job(
        "heartbeat", "SSE Heartbeat", _heartbeat, 30, enabled=True
    )

    scheduler.add_job(
        "leader_check", "Leader Drift Check", _check_leaders, leader_interval
    )
    scheduler.add_job(
        "execution_check",
        "Execution Drift Check",
        _check_executions,
        execution_interval,
    )
    scheduler.add_job(
        "retention_purge", "Data Retention Purge", _run_retention, retention_interval
    )

    retrain_interval = _env_int("MENTAT_SCHED_RETRAIN_CHECK_SECONDS", 120)

    def _check_retraining() -> None:
        """Poll approved retraining requests and auto-execute."""
        try:
            from mentat.execution.retrain_executor import poll_and_execute

            # Import app singletons lazily to avoid circular imports
            _app = importlib.import_module("mentat.api.singletons")
            queue = _app._get_retraining_queue()
            executor = _app._get_retrain_executor()
            result = poll_and_execute(queue, executor)
            if result:
                logger.info(
                    "retrain poll executed request=%s stage=%s",
                    result.request_id,
                    result.stage,
                )
        except Exception as e:
            logger.warning("retrain check failed: %s", e)

    scheduler.add_job(
        "retrain_check", "Auto-Execute Approved Retraining", _check_retraining, retrain_interval
    )

    # Discovery scan job
    discovery_interval = _env_int("MENTAT_SCHED_DISCOVERY_SCAN_SECONDS", 3600)

    def _run_discovery_scan() -> None:
        """Run automated leader discovery scan across venues."""
        try:
            _app = importlib.import_module("mentat.api.singletons")
            pipeline = _app._get_discovery_pipeline()
            status = pipeline.run_scan()
            logger.info(
                "discovery scan completed: %d candidates found, %d passing",
                status.candidates_found, status.candidates_passing,
            )
        except Exception as e:
            logger.warning("discovery scan failed: %s", e)

    scheduler.add_job(
        "discovery_scan", "Leader Discovery Scan", _run_discovery_scan, discovery_interval
    )

    # RTDS candidate scorer — batch poll tier B/C candidates from crank discovery
    rtds_scorer_interval = _env_int("MENTAT_SCHED_RTDS_SCORER_SECONDS", 14400)

    def _run_rtds_scorer() -> None:
        """Poll crank:discovery:candidates and score via existing pipeline."""
        try:
            from mentat.polymarket.rtds_candidate_scorer import get_rtds_scorer
            scorer = get_rtds_scorer()
            scorer.run_batch_poll()
        except Exception as e:
            logger.warning("rtds candidate scorer failed: %s", e)

    scheduler.add_job(
        "rtds_candidate_scorer",
        "RTDS Discovery Candidate Scorer",
        _run_rtds_scorer,
        rtds_scorer_interval,
        enabled=os.environ.get("MENTAT_RTDS_SCORER_ENABLED", "1") == "1",
    )

    # Migration scan job — scan active leaders for fund migrations / alias detection
    migration_interval = _env_int("MENTAT_SCHED_MIGRATION_SCAN_SECONDS", 14400)

    def _run_migration_scan() -> None:
        """Scan monitored leaders for wallet migrations and fleet patterns."""
        try:
            if _is_remote_crank_active():
                logger.info(
                    "migration scan skipped: remote crank is active "
                    "(shared RPC key — set FORCE_RPC=1 to override)"
                )
                return

            _app = importlib.import_module("mentat.api.singletons")
            tracker = _app._get_migration_tracker()

            # Gather active leader addresses from the discovery pipeline
            pipeline = _app._get_discovery_pipeline()
            candidates = pipeline.candidates
            if not candidates:
                logger.debug("migration scan: no discovered leaders to scan")
                return

            leaders = [
                {"address": c.address, "portfolio_usd": None}
                for c in candidates
            ]
            results = tracker.scan_all_leaders(leaders, max_workers=2)
            total_aliases = sum(len(r.candidates) for r in results)
            logger.info(
                "migration scan completed: %d leaders scanned, %d aliases found",
                len(results), total_aliases,
            )
        except Exception as e:
            logger.warning("migration scan failed: %s", e)

    scheduler.add_job(
        "migration_scan",
        "Leader Migration Scan",
        _run_migration_scan,
        migration_interval,
        enabled=os.environ.get("MENTAT_MIGRATION_SCAN_ENABLED", "0") == "1",
    )

    # Research data backfill job
    research_backfill_interval = _env_int("MENTAT_SCHED_RESEARCH_BACKFILL_SECONDS", 86400)

    def _run_research_backfill() -> None:
        """Run research data indexers for incremental backfill."""
        try:
            from mentat.research.indexers.registry import INDEXER_REGISTRY
            if not INDEXER_REGISTRY:
                return
            for name, cls in INDEXER_REGISTRY.items():
                try:
                    indexer = cls()
                    indexer.run()
                    logger.debug("research backfill indexer %s completed", name)
                except Exception as e:
                    logger.debug("research backfill indexer %s failed: %s", name, e)
            logger.info("research backfill completed for %d indexers", len(INDEXER_REGISTRY))
        except ImportError:
            pass  # research deps not installed
        except Exception as e:
            logger.warning("research backfill failed: %s", e)

    scheduler.add_job(
        "research_backfill",
        "Research Data Backfill",
        _run_research_backfill,
        research_backfill_interval,
        enabled=os.environ.get("MENTAT_RESEARCH_BACKFILL_ENABLED", "0") == "1",
    )

    return scheduler


def _env_int(key: str, default: int) -> int:
    """Read int from env var with fallback."""
    raw = os.environ.get(key, "").strip()
    if raw:
        try:
            return max(10, int(raw))
        except ValueError:
            pass
    return default
