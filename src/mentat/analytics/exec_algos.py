"""Execution algorithm simulation: TWAP, VWAP, optimal splitting.

Provides simulators for common execution algorithms and a comparison
framework to evaluate slippage, market impact, and timing risk.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)


@dataclass
class ExecutionSlice:
    """One slice of an execution schedule."""
    slice_index: int
    time_fraction: float  # Position in schedule [0, 1]
    size_fraction: float  # Fraction of total order for this slice
    cumulative_fraction: float  # Cumulative fraction executed
    expected_price: float
    expected_slippage_ticks: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "slice_index": self.slice_index,
            "time_fraction": round(self.time_fraction, 6),
            "size_fraction": round(self.size_fraction, 6),
            "cumulative_fraction": round(self.cumulative_fraction, 6),
            "expected_price": round(self.expected_price, 8),
            "expected_slippage_ticks": round(self.expected_slippage_ticks, 4),
        }


@dataclass
class ExecAlgoResult:
    """Result of an execution algorithm simulation."""
    algorithm: str
    total_size: float
    n_slices: int
    avg_price: float
    vwap_price: float  # Market VWAP for comparison
    total_slippage_ticks: float
    market_impact_ticks: float
    timing_risk: float  # Std dev of per-slice execution prices
    implementation_shortfall_ticks: float
    slices: list[ExecutionSlice] = field(default_factory=list)
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "algorithm": self.algorithm,
            "total_size": self.total_size,
            "n_slices": self.n_slices,
            "avg_price": round(self.avg_price, 8),
            "vwap_price": round(self.vwap_price, 8),
            "total_slippage_ticks": round(self.total_slippage_ticks, 4),
            "market_impact_ticks": round(self.market_impact_ticks, 4),
            "timing_risk": round(self.timing_risk, 8),
            "implementation_shortfall_ticks": round(self.implementation_shortfall_ticks, 4),
            "slices": [s.to_dict() for s in self.slices],
            "details": self.details,
        }


@dataclass
class ComparisonResult:
    """Side-by-side comparison of multiple execution algorithms."""
    algorithms: list[ExecAlgoResult]
    best_algorithm: str
    ranking: list[str]  # Ordered by implementation shortfall (best first)

    def to_dict(self) -> dict[str, Any]:
        return {
            "algorithms": [a.to_dict() for a in self.algorithms],
            "best_algorithm": self.best_algorithm,
            "ranking": self.ranking,
        }


@dataclass
class OptimalSplitResult:
    """Result of optimal order splitting via Kyle's lambda."""
    total_size: float
    n_slices: int
    kyle_lambda: float
    optimal_slice_sizes: list[float]
    expected_total_impact_ticks: float
    naive_impact_ticks: float  # Impact if executed all at once
    impact_savings_ticks: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_size": self.total_size,
            "n_slices": self.n_slices,
            "kyle_lambda": round(self.kyle_lambda, 8),
            "optimal_slice_sizes": [round(s, 4) for s in self.optimal_slice_sizes],
            "expected_total_impact_ticks": round(self.expected_total_impact_ticks, 4),
            "naive_impact_ticks": round(self.naive_impact_ticks, 4),
            "impact_savings_ticks": round(self.impact_savings_ticks, 4),
        }


class ExecAlgoSimulator:
    """Simulate execution algorithms on historical market data.

    Args:
        prices: Array of price observations over the execution window.
        volumes: Array of volume observations (same length as prices).
        total_order_size: Total size to execute.
        reference_price: Decision price (price at time of order, for shortfall calc).
    """

    def __init__(
        self,
        prices: list[float],
        volumes: list[float],
        total_order_size: float,
        reference_price: float | None = None,
    ) -> None:
        if len(prices) < 2:
            raise ValueError(f"Need at least 2 price observations, got {len(prices)}")
        if len(prices) != len(volumes):
            raise ValueError(f"prices ({len(prices)}) and volumes ({len(volumes)}) must have same length")
        if total_order_size <= 0:
            raise ValueError(f"total_order_size must be > 0, got {total_order_size}")

        self._prices = np.array(prices, dtype=np.float64)
        self._volumes = np.array(volumes, dtype=np.float64)
        self._total_size = total_order_size
        self._ref_price = reference_price if reference_price is not None else float(self._prices[0])
        self._n = len(prices)

        # Market VWAP
        total_vol = np.sum(self._volumes)
        self._vwap = float(np.sum(self._prices * self._volumes) / total_vol) if total_vol > 0 else float(np.mean(self._prices))

    def simulate_twap(self, n_slices: int | None = None) -> ExecAlgoResult:
        """Time-Weighted Average Price: equal-sized slices at equal intervals.

        Args:
            n_slices: Number of slices (default: len(prices)).
        """
        n_slices = n_slices or self._n
        n_slices = min(n_slices, self._n)

        slice_size = self._total_size / n_slices
        size_fraction = 1.0 / n_slices

        # Map slices to price indices
        indices = np.linspace(0, self._n - 1, n_slices, dtype=int)

        slices: list[ExecutionSlice] = []
        exec_prices: list[float] = []
        cumulative = 0.0

        for i, idx in enumerate(indices):
            price = float(self._prices[idx])
            # Simple linear impact model: impact proportional to slice_size / volume
            vol_at_idx = float(self._volumes[idx]) if self._volumes[idx] > 0 else 1.0
            impact_ticks = (slice_size / vol_at_idx)  # participation rate as ticks
            impact_ticks = min(impact_ticks, 5.0)  # cap at 5 ticks
            exec_price = price + impact_ticks * 0.01  # additive

            cumulative += size_fraction
            slices.append(ExecutionSlice(
                slice_index=i,
                time_fraction=i / max(n_slices - 1, 1),
                size_fraction=size_fraction,
                cumulative_fraction=min(cumulative, 1.0),
                expected_price=exec_price,
                expected_slippage_ticks=impact_ticks,
            ))
            exec_prices.append(exec_price)

        avg_price = float(np.mean(exec_prices))
        timing_risk = float(np.std(exec_prices))
        total_slippage = (avg_price - self._ref_price) * 100  # ticks
        market_impact = float(np.mean([s.expected_slippage_ticks for s in slices]))
        impl_shortfall = (avg_price - self._ref_price) * 100  # ticks

        return ExecAlgoResult(
            algorithm="TWAP",
            total_size=self._total_size,
            n_slices=n_slices,
            avg_price=avg_price,
            vwap_price=self._vwap,
            total_slippage_ticks=total_slippage,
            market_impact_ticks=market_impact,
            timing_risk=timing_risk,
            implementation_shortfall_ticks=impl_shortfall,
            slices=slices,
        )

    def simulate_vwap(self, n_slices: int | None = None) -> ExecAlgoResult:
        """Volume-Weighted Average Price: size slices proportional to expected volume.

        Args:
            n_slices: Number of slices (default: len(prices)).
        """
        n_slices = n_slices or self._n
        n_slices = min(n_slices, self._n)

        # Distribute volume across slices
        indices = np.linspace(0, self._n - 1, n_slices, dtype=int)
        slice_volumes = self._volumes[indices]
        total_slice_vol = np.sum(slice_volumes)

        if total_slice_vol <= 0:
            # Fallback to TWAP if no volume data
            return self.simulate_twap(n_slices)

        # Size each slice proportional to its volume
        volume_fractions = slice_volumes / total_slice_vol

        slices: list[ExecutionSlice] = []
        exec_prices: list[float] = []
        cumulative = 0.0

        for i, idx in enumerate(indices):
            price = float(self._prices[idx])
            size_frac = float(volume_fractions[i])
            slice_size = self._total_size * size_frac

            vol_at_idx = float(self._volumes[idx]) if self._volumes[idx] > 0 else 1.0
            impact_ticks = (slice_size / vol_at_idx)  # participation rate as ticks
            impact_ticks = min(impact_ticks, 5.0)  # cap at 5 ticks
            exec_price = price + impact_ticks * 0.01  # additive

            cumulative += size_frac
            slices.append(ExecutionSlice(
                slice_index=i,
                time_fraction=i / max(n_slices - 1, 1),
                size_fraction=size_frac,
                cumulative_fraction=min(cumulative, 1.0),
                expected_price=exec_price,
                expected_slippage_ticks=impact_ticks,
            ))
            exec_prices.append(exec_price)

        # Volume-weighted average execution price
        weights = np.array([s.size_fraction for s in slices])
        avg_price = float(np.average(exec_prices, weights=weights)) if np.sum(weights) > 0 else float(np.mean(exec_prices))
        timing_risk = float(np.std(exec_prices))
        total_slippage = (avg_price - self._ref_price) * 100  # ticks
        market_impact = float(np.average([s.expected_slippage_ticks for s in slices], weights=weights))
        impl_shortfall = (avg_price - self._ref_price) * 100  # ticks

        return ExecAlgoResult(
            algorithm="VWAP",
            total_size=self._total_size,
            n_slices=n_slices,
            avg_price=avg_price,
            vwap_price=self._vwap,
            total_slippage_ticks=total_slippage,
            market_impact_ticks=market_impact,
            timing_risk=timing_risk,
            implementation_shortfall_ticks=impl_shortfall,
            slices=slices,
        )

    def simulate_optimal_split(
        self,
        kyle_lambda: float,
        n_slices: int | None = None,
    ) -> ExecAlgoResult:
        """Optimal order splitting using Kyle's lambda for impact estimation.

        Uses the Almgren-Chriss framework: minimize E[cost] + lambda * Var[cost].
        With constant lambda, optimal is approximately equal-sized slices
        with slight front-loading for momentum.

        Args:
            kyle_lambda: Kyle's lambda (price impact per unit flow).
            n_slices: Number of slices.
        """
        n_slices = n_slices or min(self._n, 20)
        n_slices = min(n_slices, self._n)

        # Optimal schedule: slightly front-loaded to reduce risk
        # Using exponential decay schedule
        decay = 0.95
        raw_weights = np.array([decay ** i for i in range(n_slices)])
        size_fractions = raw_weights / np.sum(raw_weights)

        indices = np.linspace(0, self._n - 1, n_slices, dtype=int)

        slices: list[ExecutionSlice] = []
        exec_prices: list[float] = []
        cumulative = 0.0
        cumulative_impact = 0.0

        for i, idx in enumerate(indices):
            price = float(self._prices[idx])
            size_frac = float(size_fractions[i])
            slice_size = self._total_size * size_frac

            # Kyle's lambda impact: dP = lambda * order_flow
            impact = kyle_lambda * slice_size
            impact_ticks = impact * 100  # convert to ticks
            cumulative_impact += impact

            exec_price = price + cumulative_impact

            cumulative += size_frac
            slices.append(ExecutionSlice(
                slice_index=i,
                time_fraction=i / max(n_slices - 1, 1),
                size_fraction=size_frac,
                cumulative_fraction=min(cumulative, 1.0),
                expected_price=exec_price,
                expected_slippage_ticks=impact_ticks,
            ))
            exec_prices.append(exec_price)

        weights = np.array([s.size_fraction for s in slices])
        avg_price = float(np.average(exec_prices, weights=weights))
        timing_risk = float(np.std(exec_prices))
        total_slippage = (avg_price - self._ref_price) * 100  # ticks
        market_impact = cumulative_impact * 100  # ticks
        impl_shortfall = (avg_price - self._ref_price) * 100  # ticks

        return ExecAlgoResult(
            algorithm="optimal_split",
            total_size=self._total_size,
            n_slices=n_slices,
            avg_price=avg_price,
            vwap_price=self._vwap,
            total_slippage_ticks=total_slippage,
            market_impact_ticks=market_impact,
            timing_risk=timing_risk,
            implementation_shortfall_ticks=impl_shortfall,
            slices=slices,
            details={"kyle_lambda": kyle_lambda},
        )

    def compare_algorithms(self, kyle_lambda: float = 0.0001, n_slices: int | None = None) -> ComparisonResult:
        """Compare TWAP, VWAP, and optimal split side by side.

        Args:
            kyle_lambda: Kyle's lambda for optimal split algorithm.
            n_slices: Number of slices for all algorithms.
        """
        twap = self.simulate_twap(n_slices)
        vwap = self.simulate_vwap(n_slices)
        optimal = self.simulate_optimal_split(kyle_lambda, n_slices)

        algorithms = [twap, vwap, optimal]

        # Rank by implementation shortfall (lowest is best)
        ranked = sorted(algorithms, key=lambda a: a.implementation_shortfall_ticks)
        ranking = [a.algorithm for a in ranked]

        return ComparisonResult(
            algorithms=algorithms,
            best_algorithm=ranking[0],
            ranking=ranking,
        )


def compute_optimal_split(
    total_size: float,
    kyle_lambda: float,
    n_slices: int = 10,
) -> OptimalSplitResult:
    """Compute optimal order splitting using Kyle's lambda.

    Minimizes total market impact by distributing the order optimally.
    With constant Kyle's lambda, equal-sized slices minimize total impact
    (because impact is linear: total_impact = lambda * sum(sizes) = lambda * total_size).
    However, with temporary impact decay, slight front-loading helps.

    Impact is expressed in ticks (cents, additive).

    Args:
        total_size: Total order size to split.
        kyle_lambda: Kyle's lambda (price impact coefficient).
        n_slices: Number of time slices.
    """
    if total_size <= 0:
        raise ValueError(f"total_size must be > 0, got {total_size}")
    if n_slices < 1:
        raise ValueError(f"n_slices must be >= 1, got {n_slices}")
    if kyle_lambda < 0:
        raise ValueError(f"kyle_lambda must be >= 0, got {kyle_lambda}")

    # Equal-sized slices are optimal for constant permanent impact
    slice_size = total_size / n_slices
    optimal_sizes = [slice_size] * n_slices

    # Total impact with splitting: each slice adds lambda * slice_size to permanent impact
    # Cumulative: slice i sees impact from slices 0..i-1 = lambda * i * slice_size
    # Total cost = sum over i of (lambda * i * slice_size) * slice_size
    #            = lambda * slice_size^2 * n*(n-1)/2
    total_impact = kyle_lambda * slice_size * slice_size * n_slices * (n_slices - 1) / 2
    total_impact_ticks = total_impact * 100  # convert to ticks (cents)

    # Naive (single execution) impact
    naive_impact = kyle_lambda * total_size * total_size / 2
    naive_impact_ticks = naive_impact * 100  # convert to ticks (cents)

    savings = naive_impact_ticks - total_impact_ticks

    return OptimalSplitResult(
        total_size=total_size,
        n_slices=n_slices,
        kyle_lambda=kyle_lambda,
        optimal_slice_sizes=optimal_sizes,
        expected_total_impact_ticks=total_impact_ticks,
        naive_impact_ticks=naive_impact_ticks,
        impact_savings_ticks=max(0, savings),
    )
