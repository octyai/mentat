# Labeling and train/val/test splits

Documentation for reproducibility and for the short doc delivered with the model. Not a direct contract for Crank; Crank uses the same test-period data for backtest parity.

---

## Labeling rule

- **Definition:** Forward return over the next **N** snapshots. For each snapshot we compute mid = (best_bid + best_ask) / 2; then forward return = (mid at t+N) / (mid at t) - 1.
- **N:** Configurable (default 1). Document N in the short doc for each trained model.
- **Direction label:** Binary/ternary: 1 = up (return > threshold), -1 = down (return < -threshold), else unlabeled. Threshold is configurable (default 0); document in short doc.
- **No look-ahead:** Labels use only future data from the current row; the last N rows have no label.

---

## Train/validation/test split

- **Policy:** Time-based split. Data is ordered by `timestamp`; we assign the first `train_ratio` to train, next `val_ratio` to validation, last `test_ratio` to test. No shuffle; no look-ahead.
- **Default ratios:** 70% train, 15% validation, 15% test.
- **Minimum samples:** Configurable minimum rows per split (defaults: train 100, val 20, test 20). If the dataset is too small, the split fails with a clear error.
- **Periods:** After splitting, we record and document the timestamp ranges (min, max) for train/val/test so runs are reproducible and Crank can compare backtest on the same test set.

---

## Implementation

- Labels: `mentat.labeling.compute_forward_returns`, `mentat.labeling.label_direction`.
- Splits: `mentat.labeling.time_split`; returns `TrainValTestSplits` with DataFrames and time ranges.
- Walk-forward: `mentat.labeling.walk_forward_splits(df, n_folds=5, min_train=..., min_val=...)` yields (train_df, val_df, train_time_range, val_time_range) for each fold (expanding window), to align validation with backtest over time.
- **Minimum samples per class:** `mentat.labeling.minimum_samples_ok(df, label_col="label", min_per_class=10)` returns True if there are at least `min_per_class` samples labeled 1 (up) and -1 (down). Use before training to avoid degenerate classifiers. The pipeline supports `min_samples_per_class` in config (or TOML); when set, it raises before training if the condition is not met.
