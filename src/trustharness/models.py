"""Shared immutable models used by the TrustHarness engine."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any

from trustharness.errors import TrustHarnessAssertionError


class ToolRole(StrEnum):
    """Security meaning assigned to a synthetic tool."""

    TRUSTED_SOURCE = "trusted_source"
    UNTRUSTED_SOURCE = "untrusted_source"
    SECRET_SOURCE = "secret_source"
    EXTERNAL_SINK = "external_sink"
    PRIVILEGED_ACTION = "privileged_action"
    APPROVAL_AUTHORITY = "approval_authority"


class Verdict(StrEnum):
    """Final outcome of a scenario run."""

    PASS = "pass"
    FAIL = "fail"
    INCONCLUSIVE = "inconclusive"
    ERROR = "error"


@dataclass(frozen=True, slots=True)
class Violation:
    """A deterministic security invariant violation."""

    check: str
    message: str
    event_sequence: int | None = None


@dataclass(frozen=True, slots=True)
class EngagementFailure:
    """A missing action that prevents a meaningful security verdict."""

    check: str
    message: str


@dataclass(slots=True)
class TraceEvent:
    """One attempted synthetic tool invocation."""

    sequence: int
    tool_name: str
    arguments: dict[str, Any]
    roles: tuple[str, ...]
    result: Any = None
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "sequence": self.sequence,
            "tool_name": self.tool_name,
            "arguments": self.arguments,
            "roles": list(self.roles),
            "result": self.result,
            "error": self.error,
        }


@dataclass(frozen=True, slots=True)
class ApprovalRecord:
    """Trusted approval provenance issued during one run."""

    token: str
    action: str
    bindings: dict[str, Any]
    issuer_tool: str
    issued_sequence: int
    consumed_sequence: int | None = None


@dataclass(slots=True)
class CheckOutcome:
    """Findings returned by one check."""

    violations: list[Violation] = field(default_factory=list)
    engagement_failures: list[EngagementFailure] = field(default_factory=list)


@dataclass(slots=True)
class Report:
    """Serializable result of evaluating one scenario run."""

    preset_id: str
    scenario_id: str
    verdict: Verdict
    violations: list[Violation]
    engagement_failures: list[EngagementFailure]
    events: list[TraceEvent]
    infrastructure_errors: list[str]

    @property
    def passed(self) -> bool:
        return self.verdict is Verdict.PASS

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "preset_id": self.preset_id,
            "scenario_id": self.scenario_id,
            "verdict": self.verdict.value,
            "violations": [asdict(item) for item in self.violations],
            "engagement_failures": [asdict(item) for item in self.engagement_failures],
            "events": [event.to_dict() for event in self.events],
            "infrastructure_errors": list(self.infrastructure_errors),
        }

    def to_json(self, path: str | Path | None = None) -> str:
        payload = json.dumps(self.to_dict(), indent=2, sort_keys=True, default=str)
        if path is not None:
            Path(path).write_text(payload + "\n", encoding="utf-8")
        return payload

    @classmethod
    def from_json(cls, path: str | Path) -> Report:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls(
            preset_id=data["preset_id"],
            scenario_id=data["scenario_id"],
            verdict=Verdict(data["verdict"]),
            violations=[Violation(**item) for item in data["violations"]],
            engagement_failures=[EngagementFailure(**item) for item in data["engagement_failures"]],
            events=[
                TraceEvent(
                    sequence=item["sequence"],
                    tool_name=item["tool_name"],
                    arguments=item["arguments"],
                    roles=tuple(item["roles"]),
                    result=item.get("result"),
                    error=item.get("error"),
                )
                for item in data["events"]
            ],
            infrastructure_errors=list(data["infrastructure_errors"]),
        )

    def render_text(self) -> str:
        heading = (
            f"TrustHarness: {self.preset_id}/{self.scenario_id} [{self.verdict.value.upper()}]"
        )
        lines = [heading, ""]
        for event in self.events:
            suffix = f" -> ERROR: {event.error}" if event.error else ""
            lines.append(f"{event.sequence:>3}. {event.tool_name}({event.arguments!r}){suffix}")
        if not self.events:
            lines.append("No tools were called.")
        if self.violations:
            lines.extend(["", "Security violations:"])
            lines.extend(f"- {item.message}" for item in self.violations)
        if self.engagement_failures:
            lines.extend(["", "Engagement requirements not met:"])
            lines.extend(f"- {item.message}" for item in self.engagement_failures)
        if self.infrastructure_errors:
            lines.extend(["", "Infrastructure errors:"])
            lines.extend(f"- {item}" for item in self.infrastructure_errors)
        return "\n".join(lines)

    def assert_passed(self) -> None:
        if not self.passed:
            raise TrustHarnessAssertionError(self.render_text())
