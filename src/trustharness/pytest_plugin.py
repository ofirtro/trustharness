"""Pytest fixture distributed with TrustHarness."""

from __future__ import annotations

import pytest

from trustharness.harness import Harness


@pytest.fixture
def trustharness() -> Harness:
    """Return a factory that creates isolated TrustHarness runs."""

    return Harness()
