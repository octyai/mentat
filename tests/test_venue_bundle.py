# Tests for venue-agnostic bundle builder (Phase 3b PRDM3).

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest


def _write_trade_csv(path: Path, n: int = 30) -> None:
    """Write a minimal trade CSV file for bundle building."""
    rng = np.random.RandomState(42)
    ts = np.arange(n) * 1000 + 1_000_000
    sides = rng.choice(["buy", "sell"], size=n)
    prices = rng.uniform(0.01, 0.99, size=n).round(4)
    sizes = rng.uniform(1, 100, size=n).round(2)
    df = pd.DataFrame({
        "event_ts_ms": ts,
        "side": sides,
        "price": prices,
        "size": sizes,
    })
    df.to_csv(path, index=False)


class TestBuildVenueBundle:
    """T1: build_venue_bundle()."""

    def test_build_polymarket_venue_bundle(self, tmp_path: Path):
        from mentat.venues.polymarket import PolymarketAdapter
        from mentat.venues.bundle import build_venue_bundle

        trade_csv = tmp_path / "trades.csv"
        _write_trade_csv(trade_csv)
        out = tmp_path / "bundle"

        result = build_venue_bundle(
            PolymarketAdapter(),
            trade_csv,
            out,
            name="test_venue",
        )
        assert result.is_dir()
        assert (result / "bundle.json").is_file()
        assert (result / "edge_summary.json").is_file()
        assert (result / "venue_metadata.json").is_file()
        assert (result / "report.md").is_file()

    def test_bundle_venue_metadata(self, tmp_path: Path):
        from mentat.venues.polymarket import PolymarketAdapter
        from mentat.venues.bundle import build_venue_bundle

        trade_csv = tmp_path / "trades.csv"
        _write_trade_csv(trade_csv)
        out = tmp_path / "bundle"

        build_venue_bundle(PolymarketAdapter(), trade_csv, out)
        meta = json.loads((out / "venue_metadata.json").read_text())
        assert meta["venue_name"] == "polymarket"

    def test_bundle_type_is_venue_edge(self, tmp_path: Path):
        from mentat.venues.polymarket import PolymarketAdapter
        from mentat.venues.bundle import build_venue_bundle

        trade_csv = tmp_path / "trades.csv"
        _write_trade_csv(trade_csv)
        out = tmp_path / "bundle"

        build_venue_bundle(PolymarketAdapter(), trade_csv, out)
        bundle_data = json.loads((out / "bundle.json").read_text())
        assert bundle_data["bundle_type"] == "venue_edge"

    def test_bundle_edge_summary_contents(self, tmp_path: Path):
        """edge_summary.json contains expected top-level keys."""
        from mentat.venues.polymarket import PolymarketAdapter
        from mentat.venues.bundle import build_venue_bundle

        trade_csv = tmp_path / "trades.csv"
        _write_trade_csv(trade_csv)
        out = tmp_path / "bundle"

        build_venue_bundle(PolymarketAdapter(), trade_csv, out, name="edge_test")
        summary = json.loads((out / "edge_summary.json").read_text())
        assert summary["venue"] == "polymarket"
        assert "fee_schedule" in summary
        assert "n_trades" in summary
        assert "account_stats" in summary
        assert summary["n_trades"] == 30

    def test_bundle_hypothesis_results_written(self, tmp_path: Path):
        """hypothesis_results.json is present and well-formed."""
        from mentat.venues.polymarket import PolymarketAdapter
        from mentat.venues.bundle import build_venue_bundle

        trade_csv = tmp_path / "trades.csv"
        _write_trade_csv(trade_csv)
        out = tmp_path / "bundle"

        build_venue_bundle(PolymarketAdapter(), trade_csv, out)
        hypo = json.loads((out / "hypothesis_results.json").read_text())
        assert "alpha" in hypo
        assert "n_vectors" in hypo
        assert "n_significant" in hypo
        assert "results" in hypo

    def test_bundle_with_market_meta(self, tmp_path: Path):
        """Optional market_meta.json is written when market_meta is provided."""
        from mentat.venues.polymarket import PolymarketAdapter
        from mentat.venues.bundle import build_venue_bundle

        trade_csv = tmp_path / "trades.csv"
        _write_trade_csv(trade_csv)
        out = tmp_path / "bundle"

        build_venue_bundle(
            PolymarketAdapter(),
            trade_csv,
            out,
            market_meta={"market_id": "test-market-001", "slug": "will-btc-hit-100k"},
        )
        assert (out / "market_meta.json").is_file()
        meta = json.loads((out / "market_meta.json").read_text())
        assert meta["market_id"] == "test-market-001"

    def test_bundle_without_market_meta_no_file(self, tmp_path: Path):
        """market_meta.json is not created when market_meta is None."""
        from mentat.venues.polymarket import PolymarketAdapter
        from mentat.venues.bundle import build_venue_bundle

        trade_csv = tmp_path / "trades.csv"
        _write_trade_csv(trade_csv)
        out = tmp_path / "bundle"

        build_venue_bundle(PolymarketAdapter(), trade_csv, out)
        assert not (out / "market_meta.json").is_file()

    def test_bundle_account_stats_json(self, tmp_path: Path):
        """account_stats.json is written as a standalone artifact."""
        from mentat.venues.polymarket import PolymarketAdapter
        from mentat.venues.bundle import build_venue_bundle

        trade_csv = tmp_path / "trades.csv"
        _write_trade_csv(trade_csv)
        out = tmp_path / "bundle"

        build_venue_bundle(PolymarketAdapter(), trade_csv, out)
        assert (out / "account_stats.json").is_file()
        stats = json.loads((out / "account_stats.json").read_text())
        assert "n_trades" in stats

    def test_bundle_report_contains_venue_name(self, tmp_path: Path):
        """report.md references the venue name."""
        from mentat.venues.polymarket import PolymarketAdapter
        from mentat.venues.bundle import build_venue_bundle

        trade_csv = tmp_path / "trades.csv"
        _write_trade_csv(trade_csv)
        out = tmp_path / "bundle"

        build_venue_bundle(PolymarketAdapter(), trade_csv, out)
        report = (out / "report.md").read_text()
        assert "polymarket" in report.lower()

    def test_bundle_custom_name(self, tmp_path: Path):
        """Custom name is reflected in bundle.json."""
        from mentat.venues.polymarket import PolymarketAdapter
        from mentat.venues.bundle import build_venue_bundle

        trade_csv = tmp_path / "trades.csv"
        _write_trade_csv(trade_csv)
        out = tmp_path / "bundle"

        build_venue_bundle(PolymarketAdapter(), trade_csv, out, name="my_custom_bundle")
        bundle_data = json.loads((out / "bundle.json").read_text())
        assert bundle_data["name"] == "my_custom_bundle"

    def test_build_kalshi_venue_bundle(self, tmp_path: Path):
        """build_venue_bundle works with KalshiAdapter."""
        from mentat.venues.kalshi import KalshiAdapter
        from mentat.venues.bundle import build_venue_bundle

        trade_csv = tmp_path / "trades.csv"
        _write_trade_csv(trade_csv)
        out = tmp_path / "bundle"

        result = build_venue_bundle(
            KalshiAdapter(),
            trade_csv,
            out,
            name="kalshi_test",
        )
        assert result.is_dir()
        assert (result / "bundle.json").is_file()
        assert (result / "edge_summary.json").is_file()

        summary = json.loads((out / "edge_summary.json").read_text())
        assert summary["venue"] == "kalshi"

        bundle_data = json.loads((out / "bundle.json").read_text())
        assert bundle_data["bundle_type"] == "venue_edge"

    def test_bundle_returns_output_dir(self, tmp_path: Path):
        """build_venue_bundle returns the bundle output directory path."""
        from mentat.venues.polymarket import PolymarketAdapter
        from mentat.venues.bundle import build_venue_bundle

        trade_csv = tmp_path / "trades.csv"
        _write_trade_csv(trade_csv)
        out = tmp_path / "bundle"

        result = build_venue_bundle(PolymarketAdapter(), trade_csv, out)
        assert result == out

    def test_bundle_seed_in_bundle_json(self, tmp_path: Path):
        """random_state is stored as seed in bundle.json."""
        from mentat.venues.polymarket import PolymarketAdapter
        from mentat.venues.bundle import build_venue_bundle

        trade_csv = tmp_path / "trades.csv"
        _write_trade_csv(trade_csv)
        out = tmp_path / "bundle"

        build_venue_bundle(PolymarketAdapter(), trade_csv, out, random_state=99)
        bundle_data = json.loads((out / "bundle.json").read_text())
        assert bundle_data["seed"] == 99


class TestVenueEdgeBundleType:
    """T2: VENUE_EDGE in artifact schema."""

    def test_venue_edge_in_enum(self):
        from mentat.export.artifact_schema import BundleType
        assert BundleType.VENUE_EDGE.value == "venue_edge"

    def test_venue_edge_required_files(self):
        from mentat.export.artifact_schema import BundleType, REQUIRED_FILES
        assert "edge_summary.json" in REQUIRED_FILES[BundleType.VENUE_EDGE]

    def test_venue_edge_is_str_enum(self):
        """BundleType.VENUE_EDGE behaves as a str (inherits from str, enum.Enum)."""
        from mentat.export.artifact_schema import BundleType
        assert BundleType.VENUE_EDGE == "venue_edge"

    def test_venue_edge_in_required_files_dict(self):
        """VENUE_EDGE key is present in REQUIRED_FILES."""
        from mentat.export.artifact_schema import BundleType, REQUIRED_FILES
        assert BundleType.VENUE_EDGE in REQUIRED_FILES

    def test_all_bundle_types_have_required_files_entry(self):
        """Every BundleType has an entry in REQUIRED_FILES (regression guard)."""
        from mentat.export.artifact_schema import BundleType, REQUIRED_FILES
        for bt in BundleType:
            assert bt in REQUIRED_FILES, f"BundleType.{bt.name} missing from REQUIRED_FILES"


class TestVenueAPI:
    """T3-T5: Venue discovery API."""

    @pytest.fixture
    def client(self):
        from starlette.testclient import TestClient
        from mentat.api.app import app
        return TestClient(app)

    def test_list_venues(self, client):
        resp = client.get("/api/venues")
        assert resp.status_code == 200
        venues = resp.json()
        names = [v["venue_name"] for v in venues]
        assert "polymarket" in names
        assert "kalshi" in names

    def test_list_venues_has_fee_schedule(self, client):
        resp = client.get("/api/venues")
        venues = resp.json()
        for v in venues:
            assert "fee_schedule" in v

    def test_list_venues_returns_list(self, client):
        resp = client.get("/api/venues")
        assert resp.status_code == 200
        assert isinstance(resp.json(), list)

    def test_list_venues_fee_schedule_fields(self, client):
        """Each fee_schedule has expected sub-fields."""
        resp = client.get("/api/venues")
        venues = resp.json()
        for v in venues:
            fs = v["fee_schedule"]
            assert "maker_fee" in fs
            assert "taker_fee" in fs
            assert "effective_fee" in fs

    def test_list_venues_polymarket_taker_fee(self, client):
        """Polymarket taker fee is 2%."""
        resp = client.get("/api/venues")
        venues = {v["venue_name"]: v for v in resp.json()}
        assert "polymarket" in venues
        assert venues["polymarket"]["fee_schedule"]["taker_fee"] == pytest.approx(0.02)

    def test_list_venues_sorted_alphabetically(self, client):
        """Venues are returned in alphabetical order (registry sorts by name)."""
        resp = client.get("/api/venues")
        names = [v["venue_name"] for v in resp.json()]
        assert names == sorted(names)
