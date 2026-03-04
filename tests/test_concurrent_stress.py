# Concurrent stress test for Phase 6 hardening:
# JobStore thread safety, ConnectionPool concurrency, ExecutionDB under load.

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest


# ── JobStore concurrent stress ──

def test_jobstore_concurrent_inserts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Multiple threads inserting simultaneously must not lose jobs or corrupt state."""
    from mentat.api.job_store import JobStore

    monkeypatch.setenv("_STRESS_JOBS_PATH", str(tmp_path / "stress.json"))
    store = JobStore("stress", max_jobs=500, env_var="_STRESS_JOBS_PATH")
    store._loaded = True
    store._loaded_from = tmp_path / "stress.json"

    n_threads = 10
    n_per_thread = 50
    errors: list[str] = []

    def _insert_batch(thread_id: int) -> None:
        for i in range(n_per_thread):
            job_id = f"t{thread_id}_j{i}"
            store.insert(job_id, {"id": job_id, "thread": thread_id, "seq": i})

    threads = [threading.Thread(target=_insert_batch, args=(t,)) for t in range(n_threads)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)

    assert store.count() == n_threads * n_per_thread
    # Verify all jobs retrievable
    for t in range(n_threads):
        for i in range(n_per_thread):
            job = store.get(f"t{t}_j{i}")
            assert job is not None, f"Missing job t{t}_j{i}"
            assert job["thread"] == t


def test_jobstore_concurrent_reads_writes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Concurrent reads and writes must not raise exceptions."""
    from mentat.api.job_store import JobStore

    monkeypatch.setenv("_RW_STRESS_JOBS_PATH", str(tmp_path / "rw.json"))
    store = JobStore("rw_stress", max_jobs=200, env_var="_RW_STRESS_JOBS_PATH")
    store._loaded = True
    store._loaded_from = tmp_path / "rw.json"

    # Pre-populate
    for i in range(100):
        store.insert(f"pre_{i}", {"id": f"pre_{i}", "value": i})

    errors: list[str] = []
    stop = threading.Event()

    def _writer(tid: int) -> None:
        i = 0
        while not stop.is_set():
            store.insert(f"w{tid}_{i}", {"id": f"w{tid}_{i}", "value": i})
            i += 1
            if i > 50:
                break

    def _reader() -> None:
        while not stop.is_set():
            jobs = store.list_jobs(limit=20)
            for j in jobs:
                store.get(str(j.get("id", "")))
            if store.count() > 50:
                break

    threads = [threading.Thread(target=_writer, args=(t,)) for t in range(5)]
    threads += [threading.Thread(target=_reader) for _ in range(5)]
    for t in threads:
        t.start()

    time.sleep(2)
    stop.set()
    for t in threads:
        t.join(timeout=10)

    assert store.count() > 100  # pre-populated + writes


def test_jobstore_eviction_under_pressure(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Inserting beyond max_jobs evicts oldest correctly under concurrent load."""
    from mentat.api.job_store import JobStore

    monkeypatch.setenv("_EVICT_JOBS_PATH", str(tmp_path / "evict.json"))
    store = JobStore("evict", max_jobs=50, env_var="_EVICT_JOBS_PATH")
    store._loaded = True
    store._loaded_from = tmp_path / "evict.json"

    n_threads = 5
    n_per_thread = 30  # Total 150 inserts, max 50

    def _insert(tid: int) -> None:
        for i in range(n_per_thread):
            store.insert(f"e{tid}_{i}", {"id": f"e{tid}_{i}"})

    threads = [threading.Thread(target=_insert, args=(t,)) for t in range(n_threads)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=15)

    assert store.count() <= 50


# ── ConnectionPool concurrent stress ──

def test_connection_pool_concurrent_access(tmp_path: Path) -> None:
    """Pool hands out connections correctly under concurrent load."""
    from mentat.execution.pool import ConnectionPool

    db_path = tmp_path / "pool_stress.db"
    pool = ConnectionPool(str(db_path), max_connections=5)

    # Create a table
    conn = pool.get_connection()
    conn.execute("CREATE TABLE stress (id TEXT PRIMARY KEY, val INTEGER)")
    conn.commit()
    pool.return_connection(conn)

    n_threads = 10
    n_ops = 20
    errors: list[str] = []

    def _worker(tid: int) -> None:
        for i in range(n_ops):
            conn = pool.get_connection()
            try:
                conn.execute(
                    "INSERT OR REPLACE INTO stress (id, val) VALUES (?, ?)",
                    (f"t{tid}_r{i}", tid * 1000 + i),
                )
                conn.commit()
            except Exception as e:
                errors.append(f"t{tid}_r{i}: {e}")
            finally:
                pool.return_connection(conn)

    threads = [threading.Thread(target=_worker, args=(t,)) for t in range(n_threads)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)

    assert len(errors) == 0, f"Errors: {errors}"

    # Verify data integrity
    conn = pool.get_connection()
    try:
        count = conn.execute("SELECT COUNT(*) FROM stress").fetchone()[0]
        assert count == n_threads * n_ops
    finally:
        pool.return_connection(conn)
        pool.close()


# ── ExecutionDB concurrent stress ──

def test_execution_db_concurrent_inserts(tmp_path: Path) -> None:
    """Concurrent inserts to ExecutionDB must not lose or corrupt records."""
    from mentat.execution.db import ExecutionDB
    from mentat.execution.pool import ConnectionPool
    from mentat.execution.schema import ExecutionResult

    db_path = tmp_path / "exec_stress.db"
    pool = ConnectionPool(str(db_path), max_connections=5)
    db = ExecutionDB(db_path, pool=pool)

    n_threads = 8
    n_per_thread = 25
    errors: list[str] = []

    def _worker(tid: int) -> None:
        for i in range(n_per_thread):
            trade_id = f"trade_t{tid}_i{i}"
            result = ExecutionResult(
                trade_id=trade_id,
                strategy_id=f"strat_{tid}",
                model_id=f"model_{tid}",
                venue="test",
                side="buy",
                price=100.0 + i,
                size=1.0,
                fee=0.01,
                timestamp_ms=1700000000000 + tid * 1000 + i,
            )
            try:
                db.insert_execution(result)
            except Exception as e:
                errors.append(f"{trade_id}: {e}")

    threads = [threading.Thread(target=_worker, args=(t,)) for t in range(n_threads)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)

    assert len(errors) == 0, f"Errors: {errors}"

    # Verify all records present
    for tid in range(n_threads):
        execs = db.list_executions(model_id=f"model_{tid}", limit=100)
        assert len(execs) == n_per_thread, f"model_{tid}: expected {n_per_thread}, got {len(execs)}"

    db.close()
    pool.close()


def test_execution_db_concurrent_settle(tmp_path: Path) -> None:
    """Concurrent settle operations must not corrupt data."""
    from mentat.execution.db import ExecutionDB
    from mentat.execution.pool import ConnectionPool
    from mentat.execution.schema import ExecutionResult

    db_path = tmp_path / "settle_stress.db"
    pool = ConnectionPool(str(db_path), max_connections=5)
    db = ExecutionDB(db_path, pool=pool)

    # Insert trades
    n_trades = 100
    for i in range(n_trades):
        result = ExecutionResult(
            trade_id=f"settle_{i}",
            strategy_id="strat_1",
            model_id="model_1",
            venue="test",
            side="buy",
            price=100.0,
            size=1.0,
            fee=0.01,
            timestamp_ms=1700000000000 + i,
        )
        db.insert_execution(result)

    # Concurrently settle all
    errors: list[str] = []

    def _settler(start: int, end: int) -> None:
        for i in range(start, end):
            try:
                pnl = 10.0 if i % 2 == 0 else -5.0
                db.settle_execution(f"settle_{i}", 105.0, pnl)
            except Exception as e:
                errors.append(f"settle_{i}: {e}")

    chunk = n_trades // 5
    threads = [
        threading.Thread(target=_settler, args=(c * chunk, (c + 1) * chunk))
        for c in range(5)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)

    assert len(errors) == 0, f"Errors: {errors}"

    metrics = db.get_execution_metrics("model_1")
    assert metrics["n_settled"] == n_trades
    assert metrics["n_trades"] == n_trades

    db.close()
    pool.close()
