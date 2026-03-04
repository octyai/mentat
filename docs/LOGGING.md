# Logging and observability

Mentat uses Python's standard `logging` module. When the **API** or **CLI** runs, it calls `mentat.log_config.configure_logging()`, which reads environment variables and configures the `mentat` root logger with stream and optional file handlers.

## Environment variables

| Variable | Default | Description |
|----------|---------|-------------|
| `MENTAT_LOG_FILE` | *(none)* | File path for a `FileHandler`; parent dirs created automatically. |
| `MENTAT_LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, or `WARNING`. |
| `MENTAT_JSON_LOGS` | `0` | `1` / `true` / `yes` for JSON format on all handlers. |

## Human-readable format (default)

When `MENTAT_JSON_LOGS` is not set, log lines use a human-readable format designed for `tail -f`:

```
14:23:01 INFO     mentat.pipeline.run  pipeline start model=model estimator=logistic
14:23:01 INFO     mentat.loaders.parquet_loader  loaded data/btc.parquet rows=50000
14:23:02 INFO     mentat.labeling.labels  label_direction threshold=0.0000 up=24500 down=25300 nan=200
14:23:02 INFO     mentat.labeling.splits  time_split train=35000 val=7500 test=7500
14:23:02 INFO     mentat.training.trainer  train_classifier estimator=logistic n_train=34800 n_val=7400
14:23:03 INFO     mentat.training.trainer  classifier done accuracy=0.5200 f1=0.5100 auc=0.5300
14:23:03 INFO     mentat.backtest.runner  backtest done sharpe=0.4200 net_pnl=1234.56 trades=150 max_dd=5000.00
14:23:03 INFO     mentat.export.onnx_export  onnx export model_type=LogisticRegression n_features=4 path=models/model.onnx
14:23:03 INFO     mentat.pipeline.run  pipeline done onnx=models/model.onnx
```

## Structured (JSON) logging

Set **`MENTAT_JSON_LOGS=1`** to make the `mentat` logger emit one JSON object per line:

```json
{"ts": "2025-02-20T12:00:00.000000+00:00", "level": "INFO", "logger": "mentat.pipeline.run", "message": "pipeline start model=model estimator=logistic"}
```

## File logging for tail -f

Set `MENTAT_LOG_FILE` to write all logs to a file (in addition to stderr). Parent directories are created automatically.

```bash
# Terminal 1 — run the server
MENTAT_LOG_FILE=logs/mentat.log mentat serve

# Terminal 2 — tail logs
tail -f logs/mentat.log

# Tests with file logging
MENTAT_LOG_FILE=logs/mentat-test.log python -m pytest tests/ -v
```

## Domain loggers

Every module uses `logger = logging.getLogger(__name__)`, producing child loggers under `mentat.*`:

| Logger | Key log points |
|--------|---------------|
| `mentat.loaders.parquet_loader` | file path, row count, timestamp range |
| `mentat.labeling.labels` | forward returns stats, label distribution (up/down/nan) |
| `mentat.labeling.splits` | split sizes (train/val/test) |
| `mentat.labeling.regimes` | regime definition count, label distribution |
| `mentat.features.pipeline` | resolved feature names, batch output shape |
| `mentat.features.importance` | importance method, top features |
| `mentat.features.indicators` | indicator pipeline input/output shape |
| `mentat.training.trainer` | estimator type, n_train/n_val, accuracy/F1/AUC or R2/MAE |
| `mentat.training.calibration` | Platt A, B params |
| `mentat.backtest.runner` | config params, result summary (Sharpe/PnL/trades/drawdown) |
| `mentat.backtest.monte_carlo` | num_runs, PnL percentiles (p5/p50/p95) |
| `mentat.export.onnx_export` | model type, n_features, output path |
| `mentat.export.bundle` | bundle path, file count |
| `mentat.export.feature_stats` | drift score, feature count |
| `mentat.export.short_doc` | output path |
| `mentat.tuning.search` | search space, per-trial results, best trial |
| `mentat.evaluation.harness` | start/end, metrics summary |
| `mentat.pipeline.run` | orchestrator: config summary, data stats, backtest result, export paths |
| `mentat.api.app` | job lifecycle (start/complete) for backtest and pipeline jobs |

## Log levels

- **INFO** — key milestones: start/end of stages, result summaries, artifact paths
- **WARNING** — validation gate failures, class imbalance, zero trades, high drift
- **DEBUG** — verbose detail (full feature lists, timestamp ranges, full importance dicts)
