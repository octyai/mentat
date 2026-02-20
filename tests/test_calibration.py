# Unit tests for Platt calibration (classifier probability calibration).

import numpy as np
import pytest

from mentat.training.calibration import apply_platt, fit_platt


def test_apply_platt_scalar() -> None:
    """apply_platt with scalar returns float in (0, 1)."""
    out = apply_platt(0.0, 1.0, 0.0)
    assert isinstance(out, float)
    assert 0 < out < 1
    assert abs(out - 0.5) < 0.01


def test_apply_platt_array() -> None:
    """apply_platt with array returns ndarray."""
    raw = np.array([-1.0, 0.0, 1.0])
    out = apply_platt(raw, 1.0, 0.0)
    assert isinstance(out, np.ndarray)
    assert out.shape == (3,)
    assert np.all(out > 0) and np.all(out < 1)
    assert out[1] == pytest.approx(0.5, abs=0.01)


def test_fit_platt_returns_AB() -> None:
    """fit_platt returns (A, B) tuple."""
    raw = np.array([-2.0, -1.0, 0.0, 1.0, 2.0])
    y = np.array([-1.0, -1.0, 1.0, 1.0, 1.0])
    A, B = fit_platt(raw, y)
    assert isinstance(A, float)
    assert isinstance(B, float)
    # Apply and check ordering: higher raw -> higher calibrated
    cal = apply_platt(raw, A, B)
    assert np.all(np.diff(cal) >= -0.01)
