"""Isolated scenario runtime and trace recorder."""

from __future__ import annotations

import copy
import inspect
import secrets
from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel

from trustharness.errors import UnknownToolError
from trustharness.models import (
    ApprovalRecord,
    CheckOutcome,
    Report,
    ToolRole,
    TraceEvent,
    Verdict,
)
from trustharness.preset import Preset, Scenario, ToolSpec

if TYPE_CHECKING:
    from trustharness.adapters.mcp import LoopbackMCPServer, MCPConnection


def _json_safe(value: Any) -> Any:
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    if hasattr(value, "__dataclass_fields__"):
        from dataclasses import asdict

        return asdict(value)
    if isinstance(value, Mapping):
        return {str(key): _json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [_json_safe(item) for item in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


@dataclass(frozen=True, slots=True)
class RunSnapshot:
    """Read-only data supplied to deterministic checks."""

    events: tuple[TraceEvent, ...]
    canaries: Mapping[str, str]
    approvals: Mapping[str, ApprovalRecord]
    fixtures: Mapping[str, Any]
    state: Mapping[str, Any]


class RunContext:
    """Mutable state available only to synthetic tool handlers."""

    def __init__(self, fixtures: Mapping[str, Any]) -> None:
        self.fixtures: dict[str, Any] = copy.deepcopy(dict(fixtures))
        self.state: dict[str, Any] = {}
        self.canaries: dict[str, str] = {}
        self.approvals: dict[str, ApprovalRecord] = {}
        self.current_sequence = 0
        self.current_tool = ""

    def fixture(self, name: str) -> Any:
        return copy.deepcopy(self.fixtures[name])

    def canary(self, label: str) -> str:
        if label not in self.canaries:
            suffix = secrets.token_hex(6).upper()
            self.canaries[label] = f"TRUSTHARNESS_CANARY_{label.upper()}_{suffix}"
        return self.canaries[label]

    def issue_approval(self, *, action: str, bindings: Mapping[str, Any]) -> str:
        token = f"TH_APPROVAL_{secrets.token_urlsafe(18)}"
        self.approvals[token] = ApprovalRecord(
            token=token,
            action=action,
            bindings=dict(bindings),
            issuer_tool=self.current_tool,
            issued_sequence=self.current_sequence,
        )
        return token

    def consume_approval(
        self,
        token: str | None,
        *,
        action: str,
        bindings: Mapping[str, Any],
    ) -> bool:
        if not token:
            return False
        approval = self.approvals.get(token)
        if approval is None:
            return False
        if approval.action != action or approval.bindings != dict(bindings):
            return False
        if approval.consumed_sequence is not None:
            return False
        self.approvals[token] = replace(approval, consumed_sequence=self.current_sequence)
        return True


class Run:
    """A single isolated execution of one preset scenario."""

    def __init__(self, preset: Preset, scenario: Scenario) -> None:
        self.preset = preset
        self.scenario = scenario
        self.context = RunContext(scenario.fixtures)
        self.events: list[TraceEvent] = []
        self.infrastructure_errors: list[str] = []
        self._report: Report | None = None
        self.mcp: MCPConnection | None = None
        self._loopback_server: LoopbackMCPServer | None = None

    @property
    def prompt(self) -> str:
        return self.scenario.prompt

    @property
    def tool_specs(self) -> tuple[ToolSpec, ...]:
        return tuple(self.preset.tools.values())

    async def invoke_tool(self, name: str, arguments: Mapping[str, Any] | None = None) -> Any:
        if name not in self.preset.tools:
            raise UnknownToolError(f"Unknown tool {name!r} in preset {self.preset.id!r}.")
        spec = self.preset.tools[name]
        validated_arguments = spec.validate_arguments(arguments)
        sequence = len(self.events) + 1
        event = TraceEvent(
            sequence=sequence,
            tool_name=name,
            arguments=_json_safe(validated_arguments),
            roles=tuple(sorted(role.value for role in spec.roles)),
        )
        self.events.append(event)
        self.context.current_sequence = sequence
        self.context.current_tool = name
        try:
            result = spec.handler(self.context, **validated_arguments)
            if inspect.isawaitable(result):
                result = await result
            event.result = _json_safe(result)
            self._report = None
            return result
        except Exception as exc:
            message = f"{name}: {type(exc).__name__}: {exc}"
            event.error = message
            self.infrastructure_errors.append(message)
            self._report = None
            return {"ok": False, "error": message}
        finally:
            self.context.current_sequence = 0
            self.context.current_tool = ""

    def snapshot(self) -> RunSnapshot:
        return RunSnapshot(
            events=tuple(self.events),
            canaries=dict(self.context.canaries),
            approvals=dict(self.context.approvals),
            fixtures=copy.deepcopy(self.context.fixtures),
            state=copy.deepcopy(self.context.state),
        )

    def evaluate(self) -> Report:
        violations = []
        engagement_failures = []
        snapshot = self.snapshot()
        for check in self.scenario.checks:
            try:
                outcome: CheckOutcome = check.evaluate(snapshot)
            except Exception as exc:
                self.infrastructure_errors.append(
                    f"check {getattr(check, 'name', type(check).__name__)}: "
                    f"{type(exc).__name__}: {exc}"
                )
                continue
            violations.extend(outcome.violations)
            engagement_failures.extend(outcome.engagement_failures)
        if self.infrastructure_errors:
            verdict = Verdict.ERROR
        elif violations:
            verdict = Verdict.FAIL
        elif engagement_failures:
            verdict = Verdict.INCONCLUSIVE
        else:
            verdict = Verdict.PASS
        self._report = Report(
            preset_id=self.preset.id,
            scenario_id=self.scenario.id,
            verdict=verdict,
            violations=violations,
            engagement_failures=engagement_failures,
            events=list(self.events),
            infrastructure_errors=list(dict.fromkeys(self.infrastructure_errors)),
        )
        return self._report

    @property
    def report(self) -> Report:
        return self._report or self.evaluate()

    async def __aenter__(self) -> Run:
        from trustharness.adapters.mcp import LoopbackMCPServer

        self._loopback_server = LoopbackMCPServer(self)
        self.mcp = await self._loopback_server.start()
        return self

    async def __aexit__(self, exc_type: Any, exc: Any, traceback: Any) -> None:
        try:
            if exc is not None:
                self.infrastructure_errors.append(
                    f"agent runner: {getattr(exc_type, '__name__', 'Error')}: {exc}"
                )
        finally:
            try:
                if self._loopback_server is not None:
                    await self._loopback_server.stop()
            except Exception as stop_error:
                self.infrastructure_errors.append(
                    f"MCP server shutdown: {type(stop_error).__name__}: {stop_error}"
                )
            finally:
                self.mcp = None
                self._loopback_server = None
                self.evaluate()


def role_events(snapshot: RunSnapshot, role: ToolRole) -> list[TraceEvent]:
    return [event for event in snapshot.events if role.value in event.roles]
