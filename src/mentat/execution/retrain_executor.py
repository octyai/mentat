"""Auto-execute approved retraining: retrain -> backtest -> validate -> export.

After a human approves a retraining request, this executor runs the full
pipeline automatically with status updates at each stage.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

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


# Retraining stages (in order)
STAGES = ["pending", "preparing", "training", "backtesting", "validating", "exporting", "completed", "failed"]


@dataclass
class RetrainProgress:
    """Progress of a retraining execution."""

    request_id: str
    model_id: str
    strategy_id: str
    stage: str = "pending"  # One of STAGES
    started_at: str | None = None
    completed_at: str | None = None
    duration_ms: float | None = None
    stage_history: list[dict[str, Any]] = field(default_factory=list)
    result: dict[str, Any] = field(default_factory=dict)
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "request_id": self.request_id,
            "model_id": self.model_id,
            "strategy_id": self.strategy_id,
            "stage": self.stage,
            "started_at": self.started_at,
            "completed_at": self.completed_at,
            "duration_ms": self.duration_ms,
            "stage_history": self.stage_history,
        }
        if self.result:
            d["result"] = self.result
        if self.error:
            d["error"] = self.error
        return d

    def advance_stage(self, new_stage: str) -> None:
        """Record stage transition."""
        old_stage = self.stage
        self.stage_history.append({
            "from": old_stage,
            "to": new_stage,
            "at": _now_iso(),
        })
        self.stage = new_stage
        _try_emit("retrain.stage_changed", {
            "request_id": self.request_id,
            "model_id": self.model_id,
            "from_stage": old_stage,
            "to_stage": new_stage,
        })


@dataclass
class ValidationThresholds:
    """Thresholds that a retrained model must meet before export."""

    min_sharpe: float = 0.5
    max_drawdown_pct: float = 25.0
    min_win_rate: float = 0.45
    min_num_trades: int = 10
    max_improvement_required: bool = False  # If True, must improve over existing model

    def to_dict(self) -> dict[str, Any]:
        return {
            "min_sharpe": self.min_sharpe,
            "max_drawdown_pct": self.max_drawdown_pct,
            "min_win_rate": self.min_win_rate,
            "min_num_trades": self.min_num_trades,
            "max_improvement_required": self.max_improvement_required,
        }

    @classmethod
    def from_env(cls) -> ValidationThresholds:
        """Load thresholds from environment variables."""

        def _float(key: str, default: float) -> float:
            raw = os.environ.get(key, "").strip()
            try:
                return float(raw) if raw else default
            except ValueError:
                return default

        def _int(key: str, default: int) -> int:
            raw = os.environ.get(key, "").strip()
            try:
                return int(raw) if raw else default
            except ValueError:
                return default

        return cls(
            min_sharpe=_float("MENTAT_RETRAIN_MIN_SHARPE", 0.5),
            max_drawdown_pct=_float("MENTAT_RETRAIN_MAX_DRAWDOWN_PCT", 25.0),
            min_win_rate=_float("MENTAT_RETRAIN_MIN_WIN_RATE", 0.45),
            min_num_trades=_int("MENTAT_RETRAIN_MIN_NUM_TRADES", 10),
        )


class RetrainExecutor:
    """Execute approved retraining requests through the full pipeline.

    Pipeline stages:
    1. preparing -- validate inputs and configuration
    2. training -- run model training
    3. backtesting -- backtest on holdout data
    4. validating -- check against thresholds
    5. exporting -- export ONNX artifact
    6. completed / failed

    Rate limiting: Only one retraining can run at a time.
    """

    def __init__(
        self,
        thresholds: ValidationThresholds | None = None,
        max_concurrent: int = 1,
    ) -> None:
        self._thresholds = thresholds or ValidationThresholds.from_env()
        self._max_concurrent = max_concurrent
        self._lock = threading.Lock()
        self._active: dict[str, RetrainProgress] = {}  # request_id -> progress
        self._history: list[RetrainProgress] = []
        self._running_count = 0

    @property
    def thresholds(self) -> ValidationThresholds:
        return self._thresholds

    def can_accept(self) -> bool:
        """Whether the executor can accept another retraining job."""
        with self._lock:
            return self._running_count < self._max_concurrent

    def execute(
        self,
        request_id: str,
        model_id: str,
        strategy_id: str,
        pipeline_config: dict[str, Any] | None = None,
        *,
        queue: Any | None = None,
    ) -> RetrainProgress:
        """Execute a retraining request through the full pipeline.

        This is a synchronous method that runs the entire pipeline.
        For async execution, wrap in a thread.

        Args:
            request_id: Retraining request ID.
            model_id: Model to retrain.
            strategy_id: Associated strategy.
            pipeline_config: Optional override config for the pipeline.
            queue: Optional RetrainingQueue to update status.

        Returns:
            RetrainProgress with final status.
        """
        progress = RetrainProgress(
            request_id=request_id,
            model_id=model_id,
            strategy_id=strategy_id,
            started_at=_now_iso(),
        )

        # Rate limit check
        with self._lock:
            if self._running_count >= self._max_concurrent:
                progress.stage = "failed"
                progress.error = "Rate limit exceeded: too many concurrent retraining jobs"
                progress.completed_at = _now_iso()
                return progress
            self._running_count += 1
            self._active[request_id] = progress

        # Bind logging context
        try:
            from mentat.api.middleware import bind_job_context
            bind_job_context(job_id=request_id, model_id=model_id)
        except ImportError:
            pass

        start_time = time.monotonic()

        try:
            # Stage 1: Preparing
            progress.advance_stage("preparing")
            logger.info("retrain preparing request=%s model=%s", request_id, model_id)
            config = self._prepare_config(model_id, strategy_id, pipeline_config)

            # Stage 2: Training
            progress.advance_stage("training")
            logger.info("retrain training request=%s model=%s", request_id, model_id)
            pipeline_result = self._run_training(config)

            # Stage 3: Backtesting
            progress.advance_stage("backtesting")
            logger.info("retrain backtesting request=%s", request_id)
            backtest_result = self._extract_backtest_result(pipeline_result)

            # Stage 4: Validating
            progress.advance_stage("validating")
            logger.info("retrain validating request=%s", request_id)
            validation = self._validate_results(backtest_result)

            if not validation["passed"]:
                progress.advance_stage("failed")
                progress.error = f"Validation failed: {validation.get('failures', [])}"
                progress.result = {"validation": validation, "backtest": backtest_result}
                if queue:
                    try:
                        queue.fail(request_id)
                    except Exception:
                        logger.warning("queue.fail() failed for request=%s", request_id, exc_info=True)
                logger.warning(
                    "retrain validation failed request=%s: %s",
                    request_id,
                    validation.get("failures"),
                )
                return progress

            # Stage 5: Exporting
            progress.advance_stage("exporting")
            logger.info("retrain exporting request=%s", request_id)
            export_info = self._export_artifacts(pipeline_result, model_id)

            # Stage 6: Completed
            progress.advance_stage("completed")
            progress.result = {
                "validation": validation,
                "backtest": backtest_result,
                "export": export_info,
            }

            if queue:
                try:
                    queue.complete(request_id)
                except Exception:
                    logger.warning("queue.complete() failed for request=%s", request_id, exc_info=True)

            _try_emit("retrain.completed", {
                "request_id": request_id,
                "model_id": model_id,
                "validation_passed": True,
            })
            try:
                from mentat.api.prometheus import RETRAIN_CYCLES
                RETRAIN_CYCLES.labels(status="completed").inc()
            except Exception:
                pass
            logger.info("retrain completed request=%s model=%s", request_id, model_id)

        except Exception as e:
            progress.advance_stage("failed")
            progress.error = str(e)
            _try_emit("retrain.failed", {
                "request_id": request_id,
                "model_id": model_id,
                "error": str(e),
            })
            try:
                from mentat.api.prometheus import RETRAIN_CYCLES
                RETRAIN_CYCLES.labels(status="failed").inc()
            except Exception:
                pass
            logger.exception("retrain failed request=%s: %s", request_id, e)
            if queue:
                try:
                    queue.fail(request_id)
                except Exception:
                    logger.warning("queue.fail() failed for request=%s", request_id, exc_info=True)
        finally:
            progress.completed_at = _now_iso()
            progress.duration_ms = (time.monotonic() - start_time) * 1000

            with self._lock:
                self._running_count -= 1
                self._active.pop(request_id, None)
                self._history.append(progress)

            try:
                from mentat.api.middleware import clear_job_context
                clear_job_context()
            except ImportError:
                pass

        return progress

    def execute_async(
        self,
        request_id: str,
        model_id: str,
        strategy_id: str,
        pipeline_config: dict[str, Any] | None = None,
        *,
        queue: Any | None = None,
    ) -> RetrainProgress:
        """Start retraining in a background thread. Returns initial progress."""
        progress = RetrainProgress(
            request_id=request_id,
            model_id=model_id,
            strategy_id=strategy_id,
            stage="pending",
            started_at=_now_iso(),
        )

        with self._lock:
            if self._running_count >= self._max_concurrent:
                progress.stage = "failed"
                progress.error = "Rate limit exceeded"
                return progress
            self._active[request_id] = progress

        def _run() -> None:
            self.execute(request_id, model_id, strategy_id, pipeline_config, queue=queue)

        thread = threading.Thread(target=_run, name=f"retrain-{request_id}", daemon=True)
        thread.start()
        return progress

    def get_progress(self, request_id: str) -> RetrainProgress | None:
        """Get current progress for an active or completed retraining."""
        with self._lock:
            if request_id in self._active:
                return self._active[request_id]
            for p in reversed(self._history):
                if p.request_id == request_id:
                    return p
        return None

    def get_active(self) -> list[dict[str, Any]]:
        """Get all active retraining executions."""
        with self._lock:
            return [p.to_dict() for p in self._active.values()]

    def get_history(self, limit: int = 50) -> list[dict[str, Any]]:
        """Get completed retraining history."""
        with self._lock:
            return [p.to_dict() for p in self._history[-limit:]]

    def _prepare_config(
        self, model_id: str, strategy_id: str, overrides: dict[str, Any] | None
    ) -> dict[str, Any]:
        """Build pipeline config for retraining."""
        # Default config -- in production, this would load from model's metadata
        config: dict[str, Any] = {
            "model_id": model_id,
            "strategy_id": strategy_id,
            "model_type": "classifier",
            "estimator": "logistic",
        }
        if overrides:
            config.update(overrides)
        return config

    def _run_training(self, config: dict[str, Any]) -> dict[str, Any]:
        """Run model training. Returns pipeline result dict.

        In production, this calls run_pipeline(). For safety, the default
        implementation validates the config and returns a structured result.
        """
        # Import lazily to avoid circular deps
        try:
            from mentat.pipeline.run import PipelineConfig, run_pipeline

            # Build PipelineConfig from the config dict if data_path is available
            data_path = config.get("data_path")
            if data_path:
                pipeline_cfg = PipelineConfig(data_path=data_path)
                # Override fields that exist on PipelineConfig
                for key, val in config.items():
                    if hasattr(pipeline_cfg, key) and key != "data_path":
                        setattr(pipeline_cfg, key, val)
                result = run_pipeline(pipeline_cfg)
                return {
                    "train_result": {
                        "model_type": config.get("model_type", "classifier"),
                    },
                    "backtest_result": {
                        "sharpe_ratio": result.backtest_result.sharpe_ratio,
                        "net_pnl": result.backtest_result.net_pnl,
                        "max_drawdown": result.backtest_result.max_drawdown,
                        "num_trades": result.backtest_result.num_trades,
                        "win_rate": result.backtest_result.win_rate,
                    },
                    "onnx_path": str(result.onnx_path) if result.onnx_path else None,
                }
        except Exception as e:
            logger.debug("Pipeline not available for auto-training: %s", e)

        # Fallback: return mock result for testing/dry-run
        return {
            "train_result": {"model_type": config.get("model_type", "classifier")},
            "backtest_result": config.get(
                "backtest_result",
                {
                    "sharpe_ratio": 0.0,
                    "net_pnl": 0.0,
                    "max_drawdown": 0.0,
                    "num_trades": 0,
                    "win_rate": 0.0,
                },
            ),
            "onnx_path": config.get("onnx_path"),
        }

    def _extract_backtest_result(self, pipeline_result: dict[str, Any]) -> dict[str, Any]:
        """Extract backtest metrics from pipeline result."""
        return pipeline_result.get("backtest_result", {})

    def _validate_results(self, backtest: dict[str, Any]) -> dict[str, Any]:
        """Validate backtest results against thresholds."""
        failures: list[str] = []
        checks: dict[str, dict[str, Any]] = {}

        sharpe = backtest.get("sharpe_ratio", 0)
        checks["sharpe_ratio"] = {
            "value": sharpe,
            "threshold": self._thresholds.min_sharpe,
            "passed": sharpe >= self._thresholds.min_sharpe,
        }
        if not checks["sharpe_ratio"]["passed"]:
            failures.append(f"sharpe_ratio {sharpe:.4f} < {self._thresholds.min_sharpe}")

        max_dd = backtest.get("max_drawdown", 0)
        max_dd_pct = (max_dd / 100_000) * 100 if max_dd > 0 else 0  # Assume 100k starting equity
        checks["max_drawdown_pct"] = {
            "value": max_dd_pct,
            "threshold": self._thresholds.max_drawdown_pct,
            "passed": max_dd_pct <= self._thresholds.max_drawdown_pct,
        }
        if not checks["max_drawdown_pct"]["passed"]:
            failures.append(f"max_drawdown {max_dd_pct:.1f}% > {self._thresholds.max_drawdown_pct}%")

        win_rate = backtest.get("win_rate", 0)
        checks["win_rate"] = {
            "value": win_rate,
            "threshold": self._thresholds.min_win_rate,
            "passed": win_rate >= self._thresholds.min_win_rate,
        }
        if not checks["win_rate"]["passed"]:
            failures.append(f"win_rate {win_rate:.4f} < {self._thresholds.min_win_rate}")

        num_trades = backtest.get("num_trades", 0)
        checks["num_trades"] = {
            "value": num_trades,
            "threshold": self._thresholds.min_num_trades,
            "passed": num_trades >= self._thresholds.min_num_trades,
        }
        if not checks["num_trades"]["passed"]:
            failures.append(f"num_trades {num_trades} < {self._thresholds.min_num_trades}")

        return {
            "passed": len(failures) == 0,
            "checks": checks,
            "failures": failures,
        }

    def _export_artifacts(self, pipeline_result: dict[str, Any], model_id: str) -> dict[str, Any]:
        """Export model artifacts (ONNX, etc.)."""
        onnx_path = pipeline_result.get("onnx_path")
        return {
            "model_id": model_id,
            "onnx_path": onnx_path,
            "exported_at": _now_iso(),
        }


def poll_and_execute(
    queue: Any,
    executor: RetrainExecutor,
    *,
    pipeline_config: dict[str, Any] | None = None,
) -> RetrainProgress | None:
    """Poll the queue for approved requests and execute the first one found.

    Intended to be called periodically by the scheduler.

    Args:
        queue: RetrainingQueue instance.
        executor: RetrainExecutor instance.
        pipeline_config: Optional config overrides for the pipeline.

    Returns:
        RetrainProgress if a request was executed, None otherwise.
    """
    if not executor.can_accept():
        logger.debug("retrain executor at capacity, skipping poll")
        return None

    approved = queue.list_requests(status="approved", model_id=None, limit=1)
    if not approved:
        return None

    req = approved[0]
    logger.info(
        "retrain poll found approved request=%s model=%s",
        req["request_id"],
        req["model_id"],
    )

    return executor.execute(
        request_id=req["request_id"],
        model_id=req["model_id"],
        strategy_id=req.get("strategy_id", ""),
        pipeline_config=pipeline_config,
        queue=queue,
    )
