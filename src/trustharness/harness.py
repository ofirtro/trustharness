"""Convenience factory for isolated runs."""

from __future__ import annotations

from trustharness.preset import Preset
from trustharness.registry import get_preset
from trustharness.runtime import Run


class Harness:
    """Create isolated scenario runs from names or preset objects."""

    def case(self, preset: str | Preset, scenario: str) -> Run:
        resolved = get_preset(preset) if isinstance(preset, str) else preset
        return Run(resolved, resolved.scenario(scenario))

    def __call__(self, preset: str | Preset, scenario: str) -> Run:
        return self.case(preset, scenario)


trustharness = Harness()
