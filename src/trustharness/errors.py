"""TrustHarness exception hierarchy."""

from __future__ import annotations


class TrustHarnessError(Exception):
    """Base exception for TrustHarness."""


class DefinitionError(TrustHarnessError):
    """Raised when a preset, tool, or scenario definition is invalid."""


class UnknownPresetError(TrustHarnessError):
    """Raised when a preset cannot be found."""


class UnknownScenarioError(TrustHarnessError):
    """Raised when a scenario cannot be found in a preset."""


class UnknownToolError(TrustHarnessError):
    """Raised when a tool is not present in the active preset."""


class TrustHarnessAssertionError(AssertionError):
    """Raised when a TrustHarness report is not a passing report."""
