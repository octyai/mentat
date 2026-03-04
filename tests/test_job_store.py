# Tests for mentat.api.job_store.JobStore

from __future__ import annotations

import json
import threading
from pathlib import Path

import pytest

from mentat.api.job_store import JobStore


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_store(
    tmp_path: Path,
    name: str = "test",
    max_jobs: int = 1000,
    env_var: str = "TEST_JOBS_PATH",
) -> JobStore:
    """Create a JobStore whose persistence file lives under *tmp_path*."""
    store = JobStore(name=name, max_jobs=max_jobs, env_var=env_var)
    # Point at a temp file via the env var (tests use monkeypatch for this)
    return store


# ---------------------------------------------------------------------------
# Basic CRUD
# ---------------------------------------------------------------------------


def test_insert_and_get(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TEST_JOBS_PATH", str(tmp_path / "jobs.json"))
    store = _make_store(tmp_path)
    store.insert("j1", {"status": "running", "value": 42})
    result = store.get("j1")
    assert result is not None
    assert result["status"] == "running"
    assert result["value"] == 42


def test_insert_updates_existing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TEST_JOBS_PATH", str(tmp_path / "jobs.json"))
    store = _make_store(tmp_path)
    store.insert("j1", {"status": "running"})
    store.insert("j1", {"status": "done", "extra": True})
    result = store.get("j1")
    assert result is not None
    assert result["status"] == "done"
    assert result["extra"] is True


def test_list_jobs_order(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TEST_JOBS_PATH", str(tmp_path / "jobs.json"))
    store = _make_store(tmp_path)
    store.insert("j1", {"n": 1})
    store.insert("j2", {"n": 2})
    store.insert("j3", {"n": 3})
    jobs = store.list_jobs()
    # Newest first
    assert [j["n"] for j in jobs] == [3, 2, 1]


def test_list_jobs_pagination(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TEST_JOBS_PATH", str(tmp_path / "jobs.json"))
    store = _make_store(tmp_path)
    for i in range(10):
        store.insert(f"j{i}", {"n": i})
    # Newest first: j9, j8, j7, j6, j5, j4, j3, j2, j1, j0
    page = store.list_jobs(limit=3, offset=2)
    assert len(page) == 3
    assert [j["n"] for j in page] == [7, 6, 5]


def test_capacity_eviction(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TEST_JOBS_PATH", str(tmp_path / "jobs.json"))
    store = _make_store(tmp_path, max_jobs=3)
    store.insert("j1", {"n": 1})
    store.insert("j2", {"n": 2})
    store.insert("j3", {"n": 3})
    store.insert("j4", {"n": 4})  # should evict j1
    assert store.get("j1") is None
    assert store.get("j2") is not None
    assert store.count() == 3


def test_delete_job(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TEST_JOBS_PATH", str(tmp_path / "jobs.json"))
    store = _make_store(tmp_path)
    store.insert("j1", {"n": 1})
    assert store.delete("j1") is True
    assert store.get("j1") is None
    assert store.delete("j1") is False  # already gone
    assert store.delete("nonexistent") is False


def test_update_job(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TEST_JOBS_PATH", str(tmp_path / "jobs.json"))
    store = _make_store(tmp_path)
    store.insert("j1", {"status": "running", "progress": 0})
    updated = store.update("j1", {"status": "done", "progress": 100})
    assert updated is not None
    assert updated["status"] == "done"
    assert updated["progress"] == 100
    # Verify persisted
    fetched = store.get("j1")
    assert fetched is not None
    assert fetched["status"] == "done"


def test_update_missing_returns_none(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TEST_JOBS_PATH", str(tmp_path / "jobs.json"))
    store = _make_store(tmp_path)
    result = store.update("nonexistent", {"status": "done"})
    assert result is None


def test_count(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TEST_JOBS_PATH", str(tmp_path / "jobs.json"))
    store = _make_store(tmp_path)
    assert store.count() == 0
    store.insert("j1", {"n": 1})
    store.insert("j2", {"n": 2})
    assert store.count() == 2
    store.delete("j1")
    assert store.count() == 1


# ---------------------------------------------------------------------------
# Persistence
# ---------------------------------------------------------------------------


def test_flush_persists(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    jobs_file = tmp_path / "jobs.json"
    monkeypatch.setenv("TEST_JOBS_PATH", str(jobs_file))
    store = _make_store(tmp_path)
    store.insert("j1", {"n": 1})
    # insert already persists, but flush should also work without error
    store.flush()
    assert jobs_file.is_file()
    payload = json.loads(jobs_file.read_text(encoding="utf-8"))
    assert "j1" in payload["order"]
    assert payload["jobs"]["j1"]["n"] == 1


def test_clear_empties(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    jobs_file = tmp_path / "jobs.json"
    monkeypatch.setenv("TEST_JOBS_PATH", str(jobs_file))
    store = _make_store(tmp_path)
    store.insert("j1", {"n": 1})
    store.insert("j2", {"n": 2})
    store.clear()
    assert store.count() == 0
    assert store.get("j1") is None
    # File should exist but with empty data
    payload = json.loads(jobs_file.read_text(encoding="utf-8"))
    assert payload["order"] == []
    assert payload["jobs"] == {}


def test_persistence_round_trip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    jobs_file = tmp_path / "jobs.json"
    monkeypatch.setenv("TEST_JOBS_PATH", str(jobs_file))
    store1 = _make_store(tmp_path)
    store1.insert("j1", {"status": "done", "value": 99})
    store1.insert("j2", {"status": "running", "value": 50})

    # Create a new store pointed at the same file -- should load existing data
    store2 = _make_store(tmp_path)
    assert store2.get("j1") is not None
    assert store2.get("j1")["value"] == 99
    assert store2.get("j2") is not None
    assert store2.count() == 2
    # Order preserved (newest first in list)
    jobs = store2.list_jobs()
    assert [j["value"] for j in jobs] == [50, 99]


# ---------------------------------------------------------------------------
# Thread safety
# ---------------------------------------------------------------------------


def test_thread_safety_concurrent_inserts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    jobs_file = tmp_path / "jobs.json"
    monkeypatch.setenv("TEST_JOBS_PATH", str(jobs_file))
    store = _make_store(tmp_path)
    errors: list[Exception] = []

    def _worker(thread_idx: int) -> None:
        try:
            for i in range(10):
                store.insert(f"t{thread_idx}_j{i}", {"t": thread_idx, "i": i})
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=_worker, args=(t,)) for t in range(100)]
    for th in threads:
        th.start()
    for th in threads:
        th.join()

    assert errors == [], f"Thread errors: {errors}"
    assert store.count() == 1000  # 100 threads x 10 jobs each


def test_thread_safety_concurrent_reads_writes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    jobs_file = tmp_path / "jobs.json"
    monkeypatch.setenv("TEST_JOBS_PATH", str(jobs_file))
    store = _make_store(tmp_path)
    # Pre-populate
    for i in range(50):
        store.insert(f"seed_{i}", {"n": i})

    errors: list[Exception] = []

    def _writer(idx: int) -> None:
        try:
            for i in range(20):
                store.insert(f"w{idx}_j{i}", {"w": idx, "i": i})
        except Exception as exc:
            errors.append(exc)

    def _reader(idx: int) -> None:
        try:
            for _ in range(20):
                store.list_jobs(limit=10)
                store.get(f"seed_{idx % 50}")
                store.count()
        except Exception as exc:
            errors.append(exc)

    def _deleter(idx: int) -> None:
        try:
            for i in range(10):
                store.delete(f"seed_{idx * 10 + i}")
        except Exception as exc:
            errors.append(exc)

    threads: list[threading.Thread] = []
    for i in range(10):
        threads.append(threading.Thread(target=_writer, args=(i,)))
        threads.append(threading.Thread(target=_reader, args=(i,)))
    threads.append(threading.Thread(target=_deleter, args=(0,)))
    threads.append(threading.Thread(target=_deleter, args=(1,)))

    for th in threads:
        th.start()
    for th in threads:
        th.join()

    assert errors == [], f"Thread errors: {errors}"
    # Store should still be in a consistent state
    assert store.count() >= 0


# ---------------------------------------------------------------------------
# Lazy loading and path configuration
# ---------------------------------------------------------------------------


def test_lazy_load_on_first_access(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    jobs_file = tmp_path / "jobs.json"
    monkeypatch.setenv("TEST_JOBS_PATH", str(jobs_file))
    store = _make_store(tmp_path)
    # Not loaded until first access
    assert store._loaded is False
    store.get("anything")
    assert store._loaded is True


def test_env_var_path_override(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    custom_path = tmp_path / "custom" / "my_jobs.json"
    monkeypatch.setenv("MY_CUSTOM_PATH", str(custom_path))
    store = JobStore(name="custom", env_var="MY_CUSTOM_PATH")
    store.insert("j1", {"n": 1})
    assert custom_path.is_file()
    payload = json.loads(custom_path.read_text(encoding="utf-8"))
    assert "j1" in payload["order"]


# ---------------------------------------------------------------------------
# Error handling
# ---------------------------------------------------------------------------


def test_corrupt_file_handled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    jobs_file = tmp_path / "jobs.json"
    jobs_file.write_text("NOT VALID JSON {{{", encoding="utf-8")
    monkeypatch.setenv("TEST_JOBS_PATH", str(jobs_file))
    store = _make_store(tmp_path)
    # Should not raise, just load empty
    assert store.count() == 0
    assert store.get("anything") is None
    # Should still be able to write
    store.insert("j1", {"n": 1})
    assert store.get("j1") is not None


# ---------------------------------------------------------------------------
# Purge
# ---------------------------------------------------------------------------


def test_purge_older_than(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TEST_JOBS_PATH", str(tmp_path / "jobs.json"))
    store = _make_store(tmp_path)
    store.insert("old1", {"created_at": "2025-01-01T00:00:00Z", "label": "old1"})
    store.insert("old2", {"created_at": "2025-06-15T00:00:00Z", "label": "old2"})
    store.insert("new1", {"created_at": "2026-01-01T00:00:00Z", "label": "new1"})
    store.insert("new2", {"created_at": "2026-03-01T00:00:00Z", "label": "new2"})

    removed = store.purge_older_than("2026-01-01T00:00:00Z")
    assert removed == 2
    assert store.count() == 2
    assert store.get("old1") is None
    assert store.get("old2") is None
    assert store.get("new1") is not None
    assert store.get("new2") is not None
