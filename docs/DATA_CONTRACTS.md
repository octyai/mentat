# Data Contracts

This document defines the data formats and contracts used by Mentat and shared with Crank. Implement loaders, feature pipelines, and exports to match these so both systems stay compatible.

---

## 1. Snapshot schema (Parquet)

Used for historical order-book snapshots. Same schema as Crank’s `BacktestEngine::load_data` in `src/backtest_engine.rs`.

| Column        | Type          | Description |
|---------------|---------------|-------------|
| `timestamp`   | UInt64        | Unix timestamp. Prefer milliseconds; document if using seconds. |
| `bid_prices`  | List<Float64> | Bid price levels, best bid first (descending). |
| `bid_qtys`    | List<Float64> | Quantities at each bid price; same length and order as `bid_prices`. |
| `ask_prices`  | List<Float64> | Ask price levels, best ask first (ascending). |
| `ask_qtys`    | List<Float64> | Quantities at each ask price; same length and order as `ask_prices`. |

- **Timestamp unit:** Use one convention per dataset and document it (e.g. Unix milliseconds or seconds). The loader accepts any UInt64 and does not convert units. For backtest parity, Mentat and Crank must use the same Parquet data with the same interpretation (e.g. both treat values as ms). Prefer milliseconds; state in the short doc or run config if using seconds.
- Rows can be ordered by `timestamp` for time-series processing.
- Number of levels per side can vary (e.g. top 5, 20, or full depth); document the depth used for training and backtest.
- **Optional `symbol` column:** When using multiple Parquet paths in one run (`data_paths`), Mentat adds a `symbol` column from each file’s stem (e.g. `btc.parquet` → `"btc"`). The short doc then includes a “Data symbols” section listing symbols used. Single-file or directory loads do not add this column unless the Parquet already contains it.
- Crank produces or consumes Parquet with this schema for backtesting; Mentat’s loader must read it without changing column names or types.
- **Compression and format:** Column names and types above are the contract. Parquet compression (e.g. Snappy, Zstd) and encoding options are implementation details; if Crank adopts different compression (e.g. Zstd), Mentat can read/write the same schema with that encoding. No change to the logical schema.

---

## 2. Feature vector contract

- **Type:** Ordered list of scalar features; all f64 is recommended for simplicity.
- **Owner:** Mentat defines the list. Crank’s FeaturePipe reproduces the same order and formulas.
- **Schema artifact:** A config file (JSON or TOML) produced by Mentat with:
  - `feature_names`: list of strings (order matters).
  - Optional: `normalization` (e.g. mean/std or min/max per feature).
  - Optional: `window_length` or history length for windowed features.

Example (conceptual):

```json
{
  "feature_names": ["imbalance", "spread_pct", "bid_depth_5", "ask_depth_5"],
  "normalization": { "imbalance": {"mean": 0, "std": 0.5}, "spread_pct": {"mean": 0.0001, "std": 0.0002} }
}
```

Crank will use this to build the FeaturePipe and to validate that inference input shape is `[1, len(feature_names)]`.

**Normalization (when present):** When Mentat trains with `scale=True`, it exports a `normalization` object with one entry per feature name: `{"mean": float, "std": float}`. These are the training set mean and standard deviation (sklearn `StandardScaler`). Crank should apply the same transform before inference: for each feature, `normalized = (x - mean) / std` when `std > 0`, else `(x - mean)` (constant features have `std == 0`).

**Feature formulas (Crank FeaturePipe must match):** Default feature vector is computed in this order. All use the current snapshot only (window_length = 1). Best bid/ask are the first level in each list (best bid first descending, best ask first ascending).

| Feature        | Formula |
|----------------|---------|
| `imbalance`    | At best bid/ask: `(bid_qty - ask_qty) / (bid_qty + ask_qty)`. If sum is 0, yield NaN. Same as Crank `OrderBook::imbalance()`. |
| `spread_pct`   | `(best_ask - best_bid) / mid * 100` where `mid = (best_bid + best_ask) / 2`. If mid is 0, yield NaN. |
| `bid_depth_5`  | Sum of quantities at the best 5 bid levels: `sum(bid_qtys[0:5])`. |
| `ask_depth_5` | Sum of quantities at the best 5 ask levels: `sum(ask_qtys[0:5])`. |

**Windowed features (window_length > 1):** The feature config may set `window_length` to an integer > 1. Mentat then uses a buffer of that many consecutive snapshots per feature vector. When `window_length` > 1, the default feature list adds one more feature: `imbalance_rolling_mean` = mean of `imbalance` over the last `window_length` snapshots. Crank’s FeaturePipe must maintain the same buffer and formula so inference input shape remains `[1, num_features]` (e.g. 5 when window_length > 1).

---

## 3. Model contract (ONNX)

- **Format:** ONNX (e.g. opset 14 or higher for broad compatibility).
- **Input:** One tensor, typically float32, shape `[1, num_features]`. Name and exact shape must be documented (e.g. `float_input`, `[1, 4]`).
- **Output:** Document tensor name and shape, e.g.:
  - **Regressor:** `[1, 1]` — single continuous score (e.g. predicted forward return). Crank uses the same thresholds as Mentat: score > buy_threshold → buy, score < sell_threshold → sell. The short doc includes val_r2/val_mae and states that the output is a continuous score.
  - **Classifier:** `[1, 1]` or `[1, 3]` — class or logits; document threshold (e.g. > 0 → buy, < 0 → sell) or which index maps to sell/hold/buy.

Mentat must document:
- Input name and shape.
- Output name and shape.
- How to map output to a trading signal (e.g. score > 0.5 → buy, < 0.5 → sell; or argmax of 3 classes).
- Any preprocessing (normalization) applied before the model so Crank can apply the same.

---

## 4. Train/val/test and labeling

- **Splits:** Document how you split data (e.g. by time: train 70%, val 15%, test 15%). No look-ahead: labels must use only past or current information.
- **Labeling rule:** Define the target (e.g. forward return over next N snapshots, or binary “price up/down” over N steps). Document N and any minimum sample requirements.
- **Periods:** Document the date/symbol ranges used for train/val/test so runs are reproducible and Crank can compare backtest on the same test set.

These are not “contracts” consumed by Crank directly but are required for reproducibility and for the short doc delivered with the model.

---

## 5. Optional export artifacts

- **feature_importance.json:** When the trained model exposes coefficients (e.g. LogisticRegression, Ridge), Mentat may write `{model_name}_feature_importance.json` with `feature_name -> importance` (non-negative, e.g. absolute coefficient). The short doc can include a "Feature importance" section with the same data. Crank does not require this; it is for research and drift/analysis.
- **feature_stats.json:** Mentat writes `{model_name}_feature_stats.json` with train-set summary stats per feature for drift monitoring: `feature_name -> { "mean", "std", "q25", "q50", "q75" }`. Crank Control or a drift service can compare live feature distributions to these stats.
- **calibration_params.json:** When the classifier is trained with `calibrate=True`, Mentat fits Platt scaling on the validation set and writes `{model_name}_calibration_params.json` with `"A"` and `"B"`. The short doc includes a "Calibration (Platt)" section. Crank should apply after ONNX inference: `calibrated_score = 1 / (1 + exp(-(A*raw + B)))`; buy/sell thresholds in the short doc apply to this calibrated score (P(y=1)).
