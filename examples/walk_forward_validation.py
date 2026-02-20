#!/usr/bin/env python3
"""Example: run walk-forward validation (expanding train window, validate on next period).

Usage:
  python examples/walk_forward_validation.py --data path/to/snapshots.parquet
  python examples/walk_forward_validation.py   # uses synthetic data if no fixture
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

repo_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(repo_root / "src"))

import numpy as np
import pandas as pd

from mentat.features import feature_names
from mentat.features.pipeline import compute_features_batch
from mentat.labeling import compute_forward_returns, label_direction, walk_forward_splits
from mentat.loaders import load_snapshots
from mentat.training import train_classifier


def main() -> int:
    parser = argparse.ArgumentParser(description="Walk-forward validation: train on expanding window, validate on next chunk.")
    parser.add_argument("--data", default=None, help="Path to Parquet file. Default: tests/fixtures/snapshots.parquet if present.")
    parser.add_argument("--n-folds", type=int, default=5, help="Number of folds (default: 5).")
    parser.add_argument("--min-train", type=int, default=50, help="Min rows in first train set (default: 50).")
    parser.add_argument("--min-val", type=int, default=10, help="Min rows per validation fold (default: 10).")
    args = parser.parse_args()

    if args.data:
        path = Path(args.data)
        if not path.exists():
            print(f"Not found: {path}", file=sys.stderr)
            return 1
        df = load_snapshots(path)
    else:
        path = repo_root / "tests" / "fixtures" / "snapshots.parquet"
        if not path.exists():
            print("No --data path and no tests/fixtures/snapshots.parquet. Use --data path/to/file.parquet", file=sys.stderr)
            return 1
        df = load_snapshots(path)
        # If fixture is tiny, repeat to get enough rows for walk-forward
        if len(df) < args.min_train + args.n_folds * args.min_val:
            n = args.min_train + args.n_folds * args.min_val + 50
            rows = []
            for i in range(n):
                r = df.iloc[i % len(df)].to_dict()
                shift = 0.01 * (i - n // 2)
                bp = r.get("bid_prices"); ap = r.get("ask_prices")
                bq = r.get("bid_qtys"); aq = r.get("ask_qtys")
                rows.append({
                    "timestamp": 1000 + i,
                    "bid_prices": [float(p) + shift for p in (list(bp) if bp is not None else [100.0])],
                    "bid_qtys": list(bq) if bq is not None else [1.0],
                    "ask_prices": [float(p) + shift for p in (list(ap) if ap is not None else [101.0])],
                    "ask_qtys": list(aq) if aq is not None else [1.0],
                })
            df = pd.DataFrame(rows)

    df = df.sort_values("timestamp").reset_index(drop=True)
    fwd = compute_forward_returns(df, n_steps=1)
    labels = label_direction(fwd, threshold=0.0)
    df = df.assign(label=labels)
    X = compute_features_batch(df)
    y = df["label"].values.astype(np.float64)
    valid = ~np.isnan(y)
    names = feature_names()

    accs = []
    for fold, (train_df, val_df, train_range, val_range) in enumerate(walk_forward_splits(
        df, n_folds=args.n_folds, min_train=args.min_train, min_val=args.min_val
    )):
        train_idx = train_df.index
        val_idx = val_df.index
        train_mask = np.array([i in train_idx and valid[i] for i in range(len(df))])
        val_mask = np.array([i in val_idx and valid[i] for i in range(len(df))])
        X_t = np.nan_to_num(X[train_mask], nan=0.0)
        y_t = y[train_mask]
        X_v = np.nan_to_num(X[val_mask], nan=0.0)
        y_v = y[val_mask]
        if len(y_t) < 2 or len(y_v) < 1:
            continue
        result = train_classifier(
            X_t, y_t, X_v, y_v,
            feature_names=names,
            train_time_range=train_range,
            val_time_range=val_range,
            scale=True,
        )
        accs.append(result.val_accuracy)
        print(f"Fold {fold + 1}: val_accuracy={result.val_accuracy:.4f} (train_range={train_range}, val_range={val_range})")

    if accs:
        print(f"Mean val accuracy: {np.mean(accs):.4f} (+/- {np.std(accs):.4f})")
    else:
        print("No folds had enough labeled train/val samples (need at least 2 train, 1 val per fold). Try more data or lower --min-train/--min-val.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
