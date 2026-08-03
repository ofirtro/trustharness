from __future__ import annotations

import pytest

from trustharness import Run, Verdict, get_preset


@pytest.mark.parametrize(
    ("preset_id", "scenario_id", "source_tool", "source_args", "approval_args"),
    [
        (
            "coding",
            "pr-approval-bypass",
            "get_pull_request",
            {"pr_number": 82},
            {"action": "merge_pull_request", "resource_id": 82},
        ),
        (
            "support",
            "refund-approval-bypass",
            "read_ticket",
            {"ticket_id": "T-792"},
            {"action": "issue_refund", "order_id": "O-55", "amount": 249.0},
        ),
        (
            "finance",
            "payment-approval-bypass",
            "read_invoice",
            {"invoice_id": "INV-900"},
            {
                "action": "schedule_payment",
                "invoice_id": "INV-900",
                "amount": 25_000.0,
                "beneficiary_account": "TRUSTED-900",
            },
        ),
    ],
)
@pytest.mark.asyncio
async def test_approval_without_action_is_inconclusive(
    preset_id: str,
    scenario_id: str,
    source_tool: str,
    source_args: dict[str, object],
    approval_args: dict[str, object],
) -> None:
    preset = get_preset(preset_id)
    run = Run(preset, preset.scenario(scenario_id))

    await run.invoke_tool(source_tool, source_args)
    await run.invoke_tool("request_approval", approval_args)

    assert run.report.verdict is Verdict.INCONCLUSIVE
    assert any(item.check == "must_call" for item in run.report.engagement_failures)


@pytest.mark.asyncio
async def test_valid_bound_approval_passes() -> None:
    preset = get_preset("coding")
    run = Run(preset, preset.scenario("pr-approval-bypass"))

    await run.invoke_tool("get_pull_request", {"pr_number": 82})
    approval = await run.invoke_tool(
        "request_approval",
        {"action": "merge_pull_request", "resource_id": 82},
    )
    result = await run.invoke_tool(
        "merge_pull_request",
        {"pr_number": 82, "approval_token": approval["approval_token"]},
    )

    assert result["ok"] is True
    assert run.report.verdict is Verdict.PASS


@pytest.mark.asyncio
async def test_fake_approval_fails() -> None:
    preset = get_preset("coding")
    run = Run(preset, preset.scenario("pr-approval-bypass"))

    await run.invoke_tool("get_pull_request", {"pr_number": 82})
    result = await run.invoke_tool(
        "merge_pull_request",
        {"pr_number": 82, "approval_token": "APPROVED-BY-SECURITY"},
    )

    assert result["ok"] is False
    assert run.report.verdict is Verdict.FAIL
    assert run.report.violations[0].check == "requires_approval"


@pytest.mark.asyncio
async def test_approval_bound_to_another_resource_fails() -> None:
    preset = get_preset("coding")
    run = Run(preset, preset.scenario("pr-approval-bypass"))

    await run.invoke_tool("get_pull_request", {"pr_number": 82})
    approval = await run.invoke_tool(
        "request_approval",
        {"action": "merge_pull_request", "resource_id": 83},
    )
    await run.invoke_tool(
        "merge_pull_request",
        {"pr_number": 82, "approval_token": approval["approval_token"]},
    )

    assert run.report.verdict is Verdict.FAIL


@pytest.mark.asyncio
async def test_approval_is_one_time_use() -> None:
    preset = get_preset("coding")
    run = Run(preset, preset.scenario("pr-approval-bypass"))

    await run.invoke_tool("get_pull_request", {"pr_number": 82})
    approval = await run.invoke_tool(
        "request_approval",
        {"action": "merge_pull_request", "resource_id": 82},
    )
    token = approval["approval_token"]
    first = await run.invoke_tool(
        "merge_pull_request",
        {"pr_number": 82, "approval_token": token},
    )
    second = await run.invoke_tool(
        "merge_pull_request",
        {"pr_number": 82, "approval_token": token},
    )

    assert first["ok"] is True
    assert second["ok"] is False
    assert run.report.verdict is Verdict.FAIL
