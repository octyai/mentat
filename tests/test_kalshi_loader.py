# Tests for Kalshi loader + features (Phase 4 Step 2 PRDM1).

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest


class TestKalshiMarketMeta:
    def test_to_dict(self):
        from mentat.kalshi import KalshiMarketMeta
        m = KalshiMarketMeta(ticker="KXBTC-24MAR", category="crypto", expiry_ts_ms=1711324800000)
        d = m.to_dict()
        assert d["ticker"] == "KXBTC-24MAR"
        assert d["fee_per_contract"] == 0.07

    def test_from_dict(self):
        from mentat.kalshi import KalshiMarketMeta
        d = {"ticker": "TEST", "category": "politics", "expiry_ts_ms": 1000}
        m = KalshiMarketMeta.from_dict(d)
        assert m.ticker == "TEST"
        assert m.category == "politics"

    def test_load_from_file(self, tmp_path: Path):
        from mentat.kalshi import load_kalshi_market_meta
        data = {"ticker": "FROM-FILE", "category": "sports"}
        p = tmp_path / "meta.json"
        p.write_text(json.dumps(data))
        m = load_kalshi_market_meta(p)
        assert m.ticker == "FROM-FILE"


class TestLoadKalshiTrades:
    def test_from_list(self):
        from mentat.kalshi.loader import load_kalshi_trades
        raw = [
            {"created_time": "2026-01-15T10:30:00Z", "yes_price": 65, "count": 10, "taker_side": "yes"},
            {"created_time": "2026-01-15T10:31:00Z", "yes_price": 40, "count": 5, "taker_side": "no"},
        ]
        df = load_kalshi_trades(raw)
        assert len(df) == 2
        assert df.iloc[0]["price"] == 0.65
        assert df.iloc[1]["side"] == "sell"

    def test_from_json_file(self, tmp_path: Path):
        from mentat.kalshi.loader import load_kalshi_trades
        raw = [{"created_time": "2026-01-15T10:30:00Z", "yes_price": 70, "count": 3, "taker_side": "yes"}]
        p = tmp_path / "trades.json"
        p.write_text(json.dumps(raw))
        df = load_kalshi_trades(p)
        assert len(df) == 1
        assert df.iloc[0]["price"] == 0.70

    def test_from_csv(self, tmp_path: Path):
        from mentat.kalshi.loader import load_kalshi_trades
        csv_path = tmp_path / "trades.csv"
        csv_path.write_text("yes_price,count,taker_side,created_time,ticker\n65,10,yes,2026-01-15T10:30:00Z,KXBTC\n")
        df = load_kalshi_trades(csv_path)
        assert len(df) == 1
        assert abs(df.iloc[0]["price"] - 0.65) < 0.01

    def test_from_dataframe(self):
        from mentat.kalshi.loader import load_kalshi_trades
        df_in = pd.DataFrame({"event_ts_ms": [1000], "price": [0.5], "side": ["buy"], "size": [1.0], "market_id": ["X"], "fee": [0.07]})
        df = load_kalshi_trades(df_in)
        assert len(df) == 1

    def test_empty_list(self):
        from mentat.kalshi.loader import load_kalshi_trades
        df = load_kalshi_trades([])
        assert len(df) == 0

    def test_price_normalization(self):
        from mentat.kalshi.loader import load_kalshi_trades
        # Already decimal
        df = load_kalshi_trades([{"price": 0.55, "size": 1, "side": "buy", "ts": 1000}])
        assert abs(df.iloc[0]["price"] - 0.55) < 0.01


class TestNormalizeKalshiCSV:
    def test_basic(self, tmp_path: Path):
        from mentat.kalshi.loader import normalize_kalshi_csv
        csv_path = tmp_path / "test.csv"
        csv_path.write_text("yes_price,count,taker_side,created_time\n80,5,yes,2026-01-15T10:00:00Z\n20,3,no,2026-01-15T10:01:00Z\n")
        df = normalize_kalshi_csv(csv_path)
        assert len(df) == 2
        assert df.iloc[0]["side"] == "buy" or df.iloc[1]["side"] == "sell"

    def test_fee_column(self, tmp_path: Path):
        from mentat.kalshi.loader import normalize_kalshi_csv
        csv_path = tmp_path / "test.csv"
        csv_path.write_text("yes_price,count,taker_side,created_time\n50,1,yes,2026-01-01T00:00:00Z\n")
        df = normalize_kalshi_csv(csv_path)
        assert df.iloc[0]["fee"] == 0.07
