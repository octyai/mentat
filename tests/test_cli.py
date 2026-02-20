# CLI smoke tests: entry point and help.

import subprocess
import sys
from pathlib import Path

import pytest


def test_mentat_help_exits_zero() -> None:
    """CLI --help runs and exits 0."""
    result = subprocess.run(
        [sys.executable, "-m", "mentat", "--help"],
        capture_output=True,
        text=True,
        cwd=Path(__file__).resolve().parent.parent,
    )
    assert result.returncode == 0
    assert "data" in result.stdout.lower() or "config" in result.stdout.lower()


def test_mentat_errors_without_data_when_no_config() -> None:
    """CLI without --data and without --config reports error."""
    result = subprocess.run(
        [sys.executable, "-m", "mentat"],
        capture_output=True,
        text=True,
        cwd=Path(__file__).resolve().parent.parent,
    )
    assert result.returncode != 0
    assert "data" in result.stderr.lower() or "required" in result.stderr.lower()
