# Tests for background drift monitor scheduler (M-PRD-048).

from __future__ import annotations

import threading
import time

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
    assert status["total_jobs"] == 4

    ids = {j["job_id"] for j in status["jobs"]}
    assert ids == {"leader_check", "execution_check", "retention_purge", "retrain_check"}

    names = {j["name"] for j in status["jobs"]}
    assert "Leader Drift Check" in names
    assert "Execution Drift Check" in names
    assert "Data Retention Purge" in names
    assert "Auto-Execute Approved Retraining" in names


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
