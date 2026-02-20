# Tests for labeling and splits; no look-ahead, deterministic splits.

import numpy as np
import pandas as pd
import pytest

from mentat.labeling import (
    compute_forward_returns,
    label_direction,
    time_split,
    walk_forward_splits,
    TrainValTestSplits,
)
from mentat.labeling.labels import mid_price, minimum_samples_ok


def test_mid_price() -> None:
    row = {
        "bid_prices": [100.0],
        "bid_qtys": [1.0],
        "ask_prices": [102.0],
        "ask_qtys": [1.0],
    }
    assert mid_price(row) == 101.0


def test_forward_returns_no_look_ahead() -> None:
    # 4 rows; n_steps=1 => label at i uses mid[i+1]/mid[i]. Last row has no label.
    df = pd.DataFrame({
        "timestamp": [1000, 2000, 3000, 4000],
        "bid_prices": [[100.0], [101.0], [102.0], [103.0]],
        "bid_qtys": [[1.0], [1.0], [1.0], [1.0]],
        "ask_prices": [[101.0], [102.0], [103.0], [104.0]],
        "ask_qtys": [[1.0], [1.0], [1.0], [1.0]],
    })
    ret = compute_forward_returns(df, n_steps=1)
    # Mid: 100.5, 101.5, 102.5, 103.5. Forward return at 0: 101.5/100.5-1, at 1: 102.5/101.5-1, at 2: 103.5/102.5-1, at 3: nan
    assert ret.iloc[3] is np.nan or pd.isna(ret.iloc[3])
    assert not np.isnan(ret.iloc[0])
    assert not np.isnan(ret.iloc[1])
    assert not np.isnan(ret.iloc[2])


def test_label_direction() -> None:
    s = pd.Series([0.01, -0.02, 0.001, -0.001])
    lab = label_direction(s, threshold=0.005)
    assert lab.iloc[0] == 1.0
    assert lab.iloc[1] == -1.0
    assert np.isnan(lab.iloc[2]) and np.isnan(lab.iloc[3])


def test_time_split_deterministic() -> None:
    n = 300
    df = pd.DataFrame({
        "timestamp": np.arange(n),
        "bid_prices": [[100.0]] * n,
        "bid_qtys": [[1.0]] * n,
        "ask_prices": [[101.0]] * n,
        "ask_qtys": [[1.0]] * n,
    })
    s1 = time_split(df, min_train=50, min_val=10, min_test=10)
    s2 = time_split(df, min_train=50, min_val=10, min_test=10)
    pd.testing.assert_frame_equal(s1.train, s2.train)
    pd.testing.assert_frame_equal(s1.val, s2.val)
    pd.testing.assert_frame_equal(s1.test, s2.test)


def test_time_split_ratios() -> None:
    df = pd.DataFrame({
        "timestamp": list(range(1000)),
        "bid_prices": [[100.0]] * 1000,
        "bid_qtys": [[1.0]] * 1000,
        "ask_prices": [[101.0]] * 1000,
        "ask_qtys": [[1.0]] * 1000,
    })
    out = time_split(df, train_ratio=0.7, val_ratio=0.15, test_ratio=0.15, min_train=100, min_val=20, min_test=20)
    assert len(out.train) == 700
    assert len(out.val) == 150
    assert len(out.test) == 150
    assert out.train_time_range[0] <= out.train_time_range[1]
    assert out.val_time_range[0] >= out.train_time_range[1]


def test_time_split_raises_if_too_small() -> None:
    df = pd.DataFrame({
        "timestamp": [1, 2, 3],
        "bid_prices": [[100.0], [100.0], [100.0]],
        "bid_qtys": [[1.0], [1.0], [1.0]],
        "ask_prices": [[101.0], [101.0], [101.0]],
        "ask_qtys": [[1.0], [1.0], [1.0]],
    })
    with pytest.raises(ValueError, match="Split too small"):
        time_split(df, min_train=100, min_val=20, min_test=20)


def test_walk_forward_splits() -> None:
    n = 200
    df = pd.DataFrame({
        "timestamp": list(range(1000, 1000 + n)),
        "bid_prices": [[100.0]] * n,
        "bid_qtys": [[1.0]] * n,
        "ask_prices": [[101.0]] * n,
        "ask_qtys": [[1.0]] * n,
    })
    folds = list(walk_forward_splits(df, n_folds=5, min_train=50, min_val=10))
    assert len(folds) == 5
    for train_df, val_df, train_range, val_range in folds:
        assert len(train_df) >= 50
        assert len(val_df) >= 10
        assert val_range[0] >= train_range[1]
        assert train_df["timestamp"].max() < val_df["timestamp"].min()
