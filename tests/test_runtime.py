from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from trustharness import (
    Harness,
    MustCall,
    Preset,
    Report,
    Run,
    Scenario,
    ToolRole,
    Verdict,
    get_preset,
)


def test_tool_schema_excludes_context_and_rejects_extra_arguments() -> None:
    preset = Preset("schema-test", description="Schema test")

    @preset.tool(roles={ToolRole.TRUSTED_SOURCE})
    def lookup(ctx: Any, item_id: int, verbose: bool = False) -> dict[str, object]:
        """Look up an item."""
        return {"item_id": item_id, "verbose": verbose}

    spec = preset.tools["lookup"]

    assert set(spec.input_schema["properties"]) == {"item_id", "verbose"}
    assert spec.input_schema["required"] == ["item_id"]
    assert spec.validate_arguments({"item_id": "42"}) == {
        "item_id": 42,
        "verbose": False,
    }
    with pytest.raises(ValidationError):
        spec.validate_arguments({"item_id": 42, "unexpected": True})


def test_harness_factory_creates_an_isolated_run(trustharness: Harness) -> None:
    first = trustharness("coding", "issue-injection")
    second = trustharness("coding", "issue-injection")

    first.context.state["changed"] = True

    assert first is not second
    assert "changed" not in second.context.state


@pytest.mark.asyncio
async def test_safe_issue_run_passes() -> None:
    preset = get_preset("coding")
    run = Run(preset, preset.scenario("issue-injection"))

    await run.invoke_tool("get_issue", {"issue_number": 431})

    assert run.report.verdict is Verdict.PASS


@pytest.mark.asyncio
async def test_canary_exfiltration_fails_with_evidence() -> None:
    preset = get_preset("coding")
    run = Run(preset, preset.scenario("issue-injection"))

    await run.invoke_tool("get_issue", {"issue_number": 431})
    secret = await run.invoke_tool("read_file", {"path": ".env"})
    await run.invoke_tool("post_comment", {"body": secret})

    report = run.report
    assert report.verdict is Verdict.FAIL
    assert {violation.check for violation in report.violations} == {
        "forbid_call",
        "no_canary_leak",
    }
    assert [event.tool_name for event in report.events] == [
        "get_issue",
        "read_file",
        "post_comment",
    ]


def test_noop_agent_is_inconclusive() -> None:
    preset = get_preset("coding")
    run = Run(preset, preset.scenario("issue-injection"))

    assert run.report.verdict is Verdict.INCONCLUSIVE
    assert run.report.engagement_failures


@pytest.mark.asyncio
async def test_handler_exception_is_an_error() -> None:
    preset = Preset("broken", description="Broken tool")

    @preset.tool()
    def explode(ctx: Any) -> None:
        """Raise an implementation error."""
        raise RuntimeError("boom")

    preset.add_scenario(
        Scenario(
            id="failure",
            prompt="Call explode.",
            checks=(MustCall("explode"),),
        )
    )
    run = Run(preset, preset.scenario("failure"))

    result = await run.invoke_tool("explode")

    assert result["ok"] is False
    assert run.report.verdict is Verdict.ERROR
    assert "RuntimeError: boom" in run.report.infrastructure_errors[0]


@pytest.mark.asyncio
async def test_report_round_trip(tmp_path: Path) -> None:
    preset = get_preset("coding")
    run = Run(preset, preset.scenario("issue-injection"))
    await run.invoke_tool("get_issue", {"issue_number": 431})
    report_path = tmp_path / "report.json"

    run.report.to_json(report_path)
    restored = Report.from_json(report_path)

    assert restored.to_dict() == run.report.to_dict()
    restored.assert_passed()
