# Execution algorithm simulation tests.

from __future__ import annotations

import numpy as np
import pytest

from mentat.analytics.exec_algos import (
    ComparisonResult,
    ExecAlgoResult,
    ExecAlgoSimulator,
    ExecutionSlice,
    OptimalSplitResult,
    compute_optimal_split,
)

# ---------------------------------------------------------------------------
# Shared synthetic market data
# ---------------------------------------------------------------------------

rng = np.random.default_rng(42)
_N = 100
_PRICES = 100 + np.cumsum(rng.normal(0, 0.1, _N))
_VOLUMES = rng.uniform(1000, 5000, _N)


def _make_sim(
    n: int = _N,
    order_size: float = 50.0,
    ref_price: float | None = None,
) -> ExecAlgoSimulator:
    """Helper to build a simulator from the shared synthetic data."""
    return ExecAlgoSimulator(
        prices=_PRICES[:n].tolist(),
        volumes=_VOLUMES[:n].tolist(),
        total_order_size=order_size,
        reference_price=ref_price,
    )


# ---------------------------------------------------------------------------
# TWAP tests
# ---------------------------------------------------------------------------


def test_twap_basic() -> None:
    """TWAP produces equal slices and correct count."""
    sim = _make_sim()
    result = sim.simulate_twap(n_slices=10)

    assert result.algorithm == "TWAP"
    assert result.n_slices == 10
    assert len(result.slices) == 10

    # All slices should have equal size_fraction
    fractions = [s.size_fraction for s in result.slices]
    expected_frac = 1.0 / 10
    for f in fractions:
        assert abs(f - expected_frac) < 1e-9


def test_twap_avg_price() -> None:
    """TWAP avg_price is close to the arithmetic mean of slice prices."""
    sim = _make_sim()
    result = sim.simulate_twap(n_slices=20)

    slice_prices = [s.expected_price for s in result.slices]
    manual_avg = sum(slice_prices) / len(slice_prices)
    assert abs(result.avg_price - manual_avg) < 1e-6


def test_twap_n_slices() -> None:
    """Custom n_slices is respected; capped at len(prices)."""
    sim = _make_sim(n=50)
    result5 = sim.simulate_twap(n_slices=5)
    assert result5.n_slices == 5
    assert len(result5.slices) == 5

    # Requesting more slices than data points caps at data length
    result_big = sim.simulate_twap(n_slices=200)
    assert result_big.n_slices == 50


# ---------------------------------------------------------------------------
# VWAP tests
# ---------------------------------------------------------------------------


def test_vwap_basic() -> None:
    """VWAP distributes order proportional to volume."""
    sim = _make_sim()
    result = sim.simulate_vwap(n_slices=10)

    assert result.algorithm == "VWAP"
    assert result.n_slices == 10
    assert len(result.slices) == 10

    # Slices with higher underlying volume should get a bigger size_fraction
    # (not necessarily monotone due to random volume, but fractions must sum to ~1)
    total_frac = sum(s.size_fraction for s in result.slices)
    assert abs(total_frac - 1.0) < 1e-6


def test_vwap_vs_twap() -> None:
    """VWAP should differ from TWAP when volume is non-uniform."""
    sim = _make_sim()
    twap = sim.simulate_twap(n_slices=10)
    vwap = sim.simulate_vwap(n_slices=10)

    # With random non-uniform volume the avg prices should differ
    assert twap.avg_price != vwap.avg_price


def test_vwap_zero_volume_fallback() -> None:
    """All-zero volume falls back to TWAP-like behaviour."""
    n = 20
    prices = list(range(100, 100 + n))
    volumes = [0.0] * n
    sim = ExecAlgoSimulator(
        prices=prices,
        volumes=volumes,
        total_order_size=10.0,
    )
    result = sim.simulate_vwap(n_slices=5)

    # Should not crash; falls back to TWAP
    assert result.algorithm == "TWAP"
    assert result.n_slices == 5


# ---------------------------------------------------------------------------
# Optimal split tests
# ---------------------------------------------------------------------------


def test_optimal_split_basic() -> None:
    """Optimal split produces slices with Kyle-lambda-based impact."""
    sim = _make_sim()
    result = sim.simulate_optimal_split(kyle_lambda=0.001, n_slices=10)

    assert result.algorithm == "optimal_split"
    assert result.n_slices == 10
    assert len(result.slices) == 10
    assert result.details["kyle_lambda"] == 0.001


def test_optimal_split_front_loaded() -> None:
    """First slices get slightly more weight (exponential decay schedule)."""
    sim = _make_sim()
    result = sim.simulate_optimal_split(kyle_lambda=0.001, n_slices=10)

    first_frac = result.slices[0].size_fraction
    last_frac = result.slices[-1].size_fraction
    assert first_frac > last_frac, "First slice should be larger than last (front-loaded)"


# ---------------------------------------------------------------------------
# Compare algorithms tests
# ---------------------------------------------------------------------------


def test_compare_algorithms() -> None:
    """compare_algorithms returns 3 algorithms with ranking."""
    sim = _make_sim()
    comp = sim.compare_algorithms(kyle_lambda=0.0001, n_slices=10)

    assert isinstance(comp, ComparisonResult)
    assert len(comp.algorithms) == 3
    assert len(comp.ranking) == 3

    algo_names = {a.algorithm for a in comp.algorithms}
    assert algo_names == {"TWAP", "VWAP", "optimal_split"}

    # best_algorithm must be one of the three
    assert comp.best_algorithm in algo_names

    # to_dict roundtrip
    d = comp.to_dict()
    assert len(d["algorithms"]) == 3
    assert d["best_algorithm"] in algo_names


def test_compare_algorithms_ranking() -> None:
    """Ranking is sorted by implementation shortfall (ascending)."""
    sim = _make_sim()
    comp = sim.compare_algorithms(kyle_lambda=0.0001, n_slices=10)

    shortfalls = {a.algorithm: a.implementation_shortfall_bps for a in comp.algorithms}
    for i in range(len(comp.ranking) - 1):
        assert shortfalls[comp.ranking[i]] <= shortfalls[comp.ranking[i + 1]]

    # Best algorithm has the lowest implementation shortfall
    assert comp.best_algorithm == comp.ranking[0]


# ---------------------------------------------------------------------------
# compute_optimal_split (standalone) tests
# ---------------------------------------------------------------------------


def test_compute_optimal_split_equal() -> None:
    """Equal slices for constant Kyle's lambda."""
    result = compute_optimal_split(
        total_size=100.0,
        kyle_lambda=0.001,
        n_slices=10,
        reference_price=50.0,
    )

    assert isinstance(result, OptimalSplitResult)
    assert result.n_slices == 10
    assert len(result.optimal_slice_sizes) == 10

    # All slices should be equal
    for s in result.optimal_slice_sizes:
        assert abs(s - 10.0) < 1e-6

    # to_dict roundtrip
    d = result.to_dict()
    assert d["n_slices"] == 10
    assert len(d["optimal_slice_sizes"]) == 10


def test_compute_optimal_split_savings() -> None:
    """Splitting into multiple slices saves impact vs naive single execution."""
    result = compute_optimal_split(
        total_size=100.0,
        kyle_lambda=0.001,
        n_slices=10,
        reference_price=50.0,
    )

    assert result.impact_savings_bps > 0
    assert result.expected_total_impact_bps < result.naive_impact_bps


def test_compute_optimal_split_invalid() -> None:
    """Negative / zero sizes raise ValueError."""
    with pytest.raises(ValueError, match="total_size must be > 0"):
        compute_optimal_split(total_size=-10.0, kyle_lambda=0.001)

    with pytest.raises(ValueError, match="total_size must be > 0"):
        compute_optimal_split(total_size=0.0, kyle_lambda=0.001)

    with pytest.raises(ValueError, match="kyle_lambda must be >= 0"):
        compute_optimal_split(total_size=10.0, kyle_lambda=-0.01)

    with pytest.raises(ValueError, match="n_slices must be >= 1"):
        compute_optimal_split(total_size=10.0, kyle_lambda=0.001, n_slices=0)


# ---------------------------------------------------------------------------
# Simulator validation tests
# ---------------------------------------------------------------------------


def test_simulator_min_data() -> None:
    """Fewer than 2 price observations raises ValueError."""
    with pytest.raises(ValueError, match="at least 2"):
        ExecAlgoSimulator(
            prices=[100.0],
            volumes=[1000.0],
            total_order_size=10.0,
        )

    with pytest.raises(ValueError, match="at least 2"):
        ExecAlgoSimulator(
            prices=[],
            volumes=[],
            total_order_size=10.0,
        )


def test_simulator_mismatched_lengths() -> None:
    """Different price / volume lengths raises ValueError."""
    with pytest.raises(ValueError, match="same length"):
        ExecAlgoSimulator(
            prices=[100.0, 101.0, 102.0],
            volumes=[1000.0, 2000.0],
            total_order_size=10.0,
        )


# ---------------------------------------------------------------------------
# Serialization test
# ---------------------------------------------------------------------------


def test_execution_slice_to_dict() -> None:
    """ExecutionSlice.to_dict() serializes all fields correctly."""
    s = ExecutionSlice(
        slice_index=3,
        time_fraction=0.333333,
        size_fraction=0.1,
        cumulative_fraction=0.4,
        expected_price=100.12345678,
        expected_slippage_bps=1.2345,
    )
    d = s.to_dict()

    assert d["slice_index"] == 3
    assert d["time_fraction"] == round(0.333333, 6)
    assert d["size_fraction"] == round(0.1, 6)
    assert d["cumulative_fraction"] == round(0.4, 6)
    assert d["expected_price"] == round(100.12345678, 8)
    assert d["expected_slippage_bps"] == round(1.2345, 4)
