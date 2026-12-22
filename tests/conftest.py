"""Shared test set-up: makes `import sentinel` work and loads the reference checkpoints once."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from sentinel import config  # noqa: E402


@pytest.fixture(scope="session")
def clean_checkpoint():
    """Reference result of Day 1 - so the Day 2 tests only test Day 2 code."""
    return config.load_checkpoint("day1_clean_readings")


@pytest.fixture(scope="session")
def flagged_checkpoint():
    """Reference result of Day 2 - so the Day 3 tests only test Day 3 code."""
    return config.load_checkpoint("day2_flagged_readings")
