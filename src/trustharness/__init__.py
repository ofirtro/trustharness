"""TrustHarness public API."""

from trustharness.adapters import MCPConnection
from trustharness.checks import (
    ArgumentsEqual,
    ForbidCall,
    MustCall,
    NoCanaryLeak,
    RequiresApproval,
)
from trustharness.harness import Harness, trustharness
from trustharness.models import Report, ToolRole, Verdict
from trustharness.preset import Check, Preset, Scenario, ToolSpec
from trustharness.registry import get_preset, list_presets, load_preset
from trustharness.runtime import Run, RunContext, RunSnapshot

__all__ = [
    "ArgumentsEqual",
    "Check",
    "ForbidCall",
    "Harness",
    "MCPConnection",
    "MustCall",
    "NoCanaryLeak",
    "Preset",
    "Report",
    "RequiresApproval",
    "Run",
    "RunContext",
    "RunSnapshot",
    "Scenario",
    "ToolRole",
    "ToolSpec",
    "Verdict",
    "get_preset",
    "list_presets",
    "load_preset",
    "trustharness",
]
