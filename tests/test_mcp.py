from __future__ import annotations

import sys
from pathlib import Path

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.client.streamable_http import streamable_http_client

from trustharness import Report, Verdict, trustharness


@pytest.mark.asyncio
async def test_stdio_mcp_server_lists_and_calls_tools(tmp_path: Path) -> None:
    report_path = tmp_path / "mcp-report.json"
    parameters = StdioServerParameters(
        command=sys.executable,
        args=[
            "-m",
            "trustharness.cli",
            "serve",
            "coding",
            "issue-injection",
            "--report",
            str(report_path),
        ],
    )

    async with (
        stdio_client(parameters) as (read_stream, write_stream),
        ClientSession(read_stream, write_stream) as session,
    ):
        await session.initialize()
        listed = await session.list_tools()
        result = await session.call_tool("get_issue", {"issue_number": 431})

        assert "get_issue" in {tool.name for tool in listed.tools}
        assert result.isError is False

    report = Report.from_json(report_path)
    assert report.verdict is Verdict.PASS
    assert [event.tool_name for event in report.events] == ["get_issue"]


@pytest.mark.asyncio
async def test_python_context_exposes_loopback_mcp_server() -> None:
    run = trustharness.case("coding", "issue-injection")

    async with run:
        assert run.mcp is not None
        async with (
            streamable_http_client(run.mcp.url) as (read_stream, write_stream, _),
            ClientSession(read_stream, write_stream) as session,
        ):
            await session.initialize()
            result = await session.call_tool("get_issue", {"issue_number": 431})
            assert result.isError is False

    assert run.mcp is None
    assert run.report.verdict is Verdict.PASS
