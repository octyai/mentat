# Tests for background drift monitor scheduler (M-PRD-048).

from __future__ import annotations

import importlib
import threading
import time
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest


def test_scheduler_add_job():
    """Adding a job makes it appear in status."""
    from mentat.api.scheduler import MentatScheduler

    sched = MentatScheduler()
    sched.add_job("j1", "Job One", lambda: None, interval_seconds=60)

    status = sched.get_status()
    assert status["total_jobs"] == 1
    assert status["jobs"][0]["job_id"] == "j1"
    assert status["jobs"][0]["name"] == "Job One"
    assert status["jobs"][0]["interval_seconds"] == 60
    assert status["jobs"][0]["enabled"] is True
    assert status["jobs"][0]["run_count"] == 0


def test_scheduler_start_stop():
    """Start sets running=True, stop sets running=False."""
    from mentat.api.scheduler import MentatScheduler

    sched = MentatScheduler()
    sched.add_job("j1", "Job One", lambda: None, interval_seconds=3600)

    assert sched.is_running is False
    sched.start()
    assert sched.is_running is True

    status = sched.get_status()
    assert status["running"] is True

    sched.stop()
    assert sched.is_running is False
    status = sched.get_status()
    assert status["running"] is False


def test_scheduler_trigger_job():
    """Manually triggering a job runs the callback and updates status."""
    from mentat.api.scheduler import MentatScheduler

    call_count = {"n": 0}

    def my_callback():
        call_count["n"] += 1

    sched = MentatScheduler()
    sched.add_job("j1", "Job One", my_callback, interval_seconds=3600)

    result = sched.trigger_job("j1")
    assert result is not None
    assert result["job_id"] == "j1"
    assert result["last_status"] == "ok"
    assert result["run_count"] == 1
    assert result["last_run"] is not None
    assert result["last_duration_ms"] is not None
    assert result["last_error"] is None
    assert call_count["n"] == 1


def test_scheduler_trigger_missing():
    """Triggering a non-existent job returns None."""
    from mentat.api.scheduler import MentatScheduler

    sched = MentatScheduler()
    result = sched.trigger_job("nonexistent")
    assert result is None


def test_scheduler_configure_interval():
    """Changing interval is reflected in status."""
    from mentat.api.scheduler import MentatScheduler

    sched = MentatScheduler()
    sched.add_job("j1", "Job One", lambda: None, interval_seconds=60)

    result = sched.configure_job("j1", interval_seconds=120)
    assert result is not None
    assert result["interval_seconds"] == 120

    # Minimum interval is 10
    result = sched.configure_job("j1", interval_seconds=5)
    assert result is not None
    assert result["interval_seconds"] == 10


def test_scheduler_configure_enabled():
    """Disabling a job sets enabled=False."""
    from mentat.api.scheduler import MentatScheduler

    sched = MentatScheduler()
    sched.add_job("j1", "Job One", lambda: None, interval_seconds=60)

    result = sched.configure_job("j1", enabled=False)
    assert result is not None
    assert result["enabled"] is False

    result = sched.configure_job("j1", enabled=True)
    assert result is not None
    assert result["enabled"] is True


def test_scheduler_configure_missing():
    """Configuring a non-existent job returns None."""
    from mentat.api.scheduler import MentatScheduler

    sched = MentatScheduler()
    result = sched.configure_job("nonexistent", interval_seconds=120)
    assert result is None


def test_scheduler_job_execution():
    """Start scheduler with short interval, verify callback runs."""
    from mentat.api.scheduler import MentatScheduler

    ran = threading.Event()

    def my_callback():
        ran.set()

    sched = MentatScheduler()
    sched.add_job("fast", "Fast Job", my_callback, interval_seconds=0.1)
    sched.start()

    try:
        assert ran.wait(timeout=2.0), "Callback did not run within timeout"
        status = sched.get_status()
        fast_job = [j for j in status["jobs"] if j["job_id"] == "fast"][0]
        assert fast_job["run_count"] >= 1
        assert fast_job["last_status"] == "ok"
    finally:
        sched.stop()


def test_scheduler_job_error_handling():
    """A job that raises an exception records error status."""
    from mentat.api.scheduler import MentatScheduler

    def failing_callback():
        raise ValueError("something went wrong")

    sched = MentatScheduler()
    sched.add_job("bad", "Bad Job", failing_callback, interval_seconds=3600)

    result = sched.trigger_job("bad")
    assert result is not None
    assert result["last_status"] == "error"
    assert result["last_error"] == "something went wrong"
    assert result["run_count"] == 1
    assert result["last_duration_ms"] is not None


def test_scheduler_get_status():
    """Full status structure check."""
    from mentat.api.scheduler import MentatScheduler

    sched = MentatScheduler()
    sched.add_job("j1", "Job One", lambda: None, interval_seconds=60)

    status = sched.get_status()
    assert "running" in status
    assert "jobs" in status
    assert "total_jobs" in status
    assert status["running"] is False
    assert status["total_jobs"] == 1

    job = status["jobs"][0]
    expected_keys = {
        "job_id", "name", "interval_seconds", "enabled",
        "last_run", "last_status", "last_error", "last_duration_ms", "run_count",
    }
    assert set(job.keys()) == expected_keys


def test_scheduler_multiple_jobs():
    """Adding multiple jobs, all appear in status."""
    from mentat.api.scheduler import MentatScheduler

    sched = MentatScheduler()
    sched.add_job("j1", "Job One", lambda: None, interval_seconds=60)
    sched.add_job("j2", "Job Two", lambda: None, interval_seconds=120)
    sched.add_job("j3", "Job Three", lambda: None, interval_seconds=180)

    status = sched.get_status()
    assert status["total_jobs"] == 3
    ids = {j["job_id"] for j in status["jobs"]}
    assert ids == {"j1", "j2", "j3"}


def test_scheduler_create_default():
    """create_default_scheduler has expected jobs."""
    from mentat.api.scheduler import create_default_scheduler

    sched = create_default_scheduler()
    status = sched.get_status()
    assert status["total_jobs"] == 8

    ids = {j["job_id"] for j in status["jobs"]}
    assert ids == {"heartbeat", "leader_check", "execution_check", "retention_purge", "retrain_check", "discovery_scan", "migration_scan", "research_backfill"}

    names = {j["name"] for j in status["jobs"]}
    assert "Leader Drift Check" in names
    assert "Execution Drift Check" in names
    assert "Data Retention Purge" in names
    assert "Auto-Execute Approved Retraining" in names
    assert "Leader Discovery Scan" in names


def test_scheduler_env_intervals(monkeypatch):
    """Env vars override default intervals."""
    monkeypatch.setenv("MENTAT_SCHED_LEADER_CHECK_SECONDS", "42")
    monkeypatch.setenv("MENTAT_SCHED_EXECUTION_CHECK_SECONDS", "99")
    monkeypatch.setenv("MENTAT_SCHED_RETENTION_CHECK_SECONDS", "7200")

    from mentat.api.scheduler import create_default_scheduler

    sched = create_default_scheduler()
    status = sched.get_status()

    job_map = {j["job_id"]: j for j in status["jobs"]}
    assert job_map["leader_check"]["interval_seconds"] == 42
    assert job_map["execution_check"]["interval_seconds"] == 99
    assert job_map["retention_purge"]["interval_seconds"] == 7200


def test_execution_check_uses_postgres_safe_recent_model_query(monkeypatch):
    """Execution drift job queries recent distinct models without invalid DISTINCT ordering."""
    from mentat.api import scheduler as scheduler_mod
    from mentat.execution import drift_detector, retraining

    captured: dict[str, str] = {}
    checked_models: list[str] = []

    class FakeBackend:
        def fetch_all(self, query: str):
            captured["query"] = query
            return [{"model_id": "m1"}, {"model_id": "m2"}]

    fake_app = SimpleNamespace(
        _get_execution_db=lambda: SimpleNamespace(_backend=FakeBackend()),
        _get_retraining_queue=lambda: object(),
    )

    real_import_module = importlib.import_module

    def fake_import_module(name: str, package: str | None = None):
        if name == "mentat.api.singletons":
            return fake_app
        return real_import_module(name, package)

    monkeypatch.setattr(scheduler_mod.importlib, "import_module", fake_import_module)
    monkeypatch.setattr(
        drift_detector,
        "run_execution_monitor_check",
        lambda model_id, db, config: checked_models.append(model_id) or [],
    )
    monkeypatch.setattr(retraining, "maybe_trigger_retraining", lambda **kwargs: None)

    sched = scheduler_mod.create_default_scheduler()
    result = sched.trigger_job("execution_check")

    assert result is not None
    assert result["last_status"] == "ok"
    assert checked_models == ["m1", "m2"]
    assert captured["query"] == (
        "SELECT model_id FROM execution_results "
        "GROUP BY model_id "
        "ORDER BY MAX(timestamp_ms) DESC LIMIT 50"
    )


def test_scheduler_thread_safety():
    """Concurrent trigger calls from multiple threads."""
    from mentat.api.scheduler import MentatScheduler

    counter = {"n": 0}
    counter_lock = threading.Lock()

    def counting_callback():
        with counter_lock:
            counter["n"] += 1

    sched = MentatScheduler()
    sched.add_job("safe", "Safe Job", counting_callback, interval_seconds=3600)

    n_threads = 20
    barrier = threading.Barrier(n_threads)
    results = [None] * n_threads

    def trigger_from_thread(idx):
        barrier.wait()  # Synchronize all threads
        results[idx] = sched.trigger_job("safe")

    threads = []
    for i in range(n_threads):
        t = threading.Thread(target=trigger_from_thread, args=(i,))
        threads.append(t)
        t.start()

    for t in threads:
        t.join(timeout=10.0)

    # All triggers should have returned a result
    for r in results:
        assert r is not None
        assert r["job_id"] == "safe"
        assert r["last_status"] == "ok"

    # Counter should equal exactly n_threads
    assert counter["n"] == n_threads

    # Final run_count should be n_threads
    status = sched.get_status()
    job = status["jobs"][0]
    assert job["run_count"] == n_threads


# ---------------------------------------------------------------------------
# _env_int
# ---------------------------------------------------------------------------


def test_env_int_default():
    """_env_int returns default when env var not set."""
    from mentat.api.scheduler import _env_int
    # Use a key unlikely to be set
    assert _env_int("MENTAT_TEST_NONSENSE_KEY_99", 42) == 42


def test_env_int_from_env(monkeypatch):
    """_env_int reads integer from environment."""
    from mentat.api.scheduler import _env_int
    monkeypatch.setenv("MENTAT_TEST_INT_KEY", "100")
    assert _env_int("MENTAT_TEST_INT_KEY", 42) == 100


def test_env_int_enforces_minimum(monkeypatch):
    """_env_int enforces minimum of 10."""
    from mentat.api.scheduler import _env_int
    monkeypatch.setenv("MENTAT_TEST_INT_KEY", "3")
    assert _env_int("MENTAT_TEST_INT_KEY", 42) == 10


def test_env_int_invalid_value(monkeypatch):
    """_env_int returns default for non-integer values."""
    from mentat.api.scheduler import _env_int
    monkeypatch.setenv("MENTAT_TEST_INT_KEY", "not_a_number")
    assert _env_int("MENTAT_TEST_INT_KEY", 42) == 42


def test_env_int_empty_string(monkeypatch):
    """_env_int returns default for empty string."""
    from mentat.api.scheduler import _env_int
    monkeypatch.setenv("MENTAT_TEST_INT_KEY", "  ")
    assert _env_int("MENTAT_TEST_INT_KEY", 42) == 42


# ---------------------------------------------------------------------------
# _execute_job: error path
# ---------------------------------------------------------------------------


def test_execute_job_records_error():
    """_execute_job records error when callback raises."""
    from mentat.api.scheduler import MentatScheduler

    def boom():
        raise RuntimeError("kaboom")

    sched = MentatScheduler()
    sched.add_job("err", "Err Job", boom, interval_seconds=3600)
    sched._execute_job(sched._jobs["err"])

    job = sched._jobs["err"]
    assert job.last_status == "error"
    assert job.last_error == "kaboom"
    assert job.run_count == 1
    assert job.last_duration_ms is not None


def test_execute_job_records_ok():
    """_execute_job records success."""
    from mentat.api.scheduler import MentatScheduler

    sched = MentatScheduler()
    sched.add_job("ok", "OK Job", lambda: None, interval_seconds=3600)
    sched._execute_job(sched._jobs["ok"])

    job = sched._jobs["ok"]
    assert job.last_status == "ok"
    assert job.last_error is None
    assert job.run_count == 1


# ---------------------------------------------------------------------------
# configure_job: dynamic start/stop
# ---------------------------------------------------------------------------


def test_configure_enable_starts_thread():
    """Enabling a job while scheduler is running starts its thread."""
    from mentat.api.scheduler import MentatScheduler

    sched = MentatScheduler()
    sched.add_job("d", "Disabled", lambda: None, interval_seconds=3600, enabled=False)
    sched.start()
    try:
        assert "d" not in sched._threads or not sched._threads.get("d", MagicMock()).is_alive()
        sched.configure_job("d", enabled=True)
        # Thread should now exist
        assert "d" in sched._threads
    finally:
        sched.stop()


def test_configure_disable_stops_thread():
    """Disabling a job while scheduler is running signals its stop event."""
    from mentat.api.scheduler import MentatScheduler

    sched = MentatScheduler()
    sched.add_job("j", "Job", lambda: None, interval_seconds=3600)
    sched.start()
    try:
        sched.configure_job("j", enabled=False)
        # Stop event should be set
        assert sched._timers["j"].is_set()
    finally:
        sched.stop()


# ---------------------------------------------------------------------------
# ScheduledJob.to_dict
# ---------------------------------------------------------------------------


def test_scheduled_job_to_dict():
    """ScheduledJob.to_dict returns all expected fields."""
    from mentat.api.scheduler import ScheduledJob

    job = ScheduledJob(
        job_id="t1", name="Test", interval_seconds=30,
        callback=lambda: None, last_run="2026-01-01", last_status="ok"
    )
    d = job.to_dict()
    assert d["job_id"] == "t1"
    assert d["name"] == "Test"
    assert d["interval_seconds"] == 30
    assert d["enabled"] is True
    assert d["last_run"] == "2026-01-01"
    assert d["last_status"] == "ok"
    assert "callback" not in d  # callback not serialized


# ---------------------------------------------------------------------------
# start idempotent
# ---------------------------------------------------------------------------


def test_scheduler_start_idempotent():
    """Calling start() twice does not duplicate threads."""
    from mentat.api.scheduler import MentatScheduler

    sched = MentatScheduler()
    sched.add_job("j", "Job", lambda: None, interval_seconds=3600)
    sched.start()
    try:
        thread1 = sched._threads.get("j")
        sched.start()  # second call should be no-op
        thread2 = sched._threads.get("j")
        assert thread1 is thread2
    finally:
        sched.stop()


# ---------------------------------------------------------------------------
# disabled job not started
# ---------------------------------------------------------------------------


def test_disabled_job_not_started():
    """Disabled jobs don't get threads on start()."""
    from mentat.api.scheduler import MentatScheduler

    sched = MentatScheduler()
    sched.add_job("dis", "Disabled", lambda: None, interval_seconds=3600, enabled=False)
    sched.start()
    try:
        assert "dis" not in sched._threads
    finally:
        sched.stop()
