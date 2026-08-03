"""Model Context Protocol adapter for a TrustHarness run."""

from __future__ import annotations

import asyncio
import json
import socket
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import mcp.types as types
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from starlette.applications import Starlette
from starlette.routing import Route
from starlette.types import Receive, Scope, Send
from uvicorn import Config as UvicornConfig
from uvicorn import Server as UvicornServer

from trustharness.runtime import Run


@dataclass(frozen=True, slots=True)
class MCPConnection:
    """Connection details supplied to an MCP-capable agent."""

    url: str
    transport: str = "streamable-http"

    def to_dict(self) -> dict[str, str]:
        return {"url": self.url, "transport": self.transport}


class _StreamableHTTPApp:
    def __init__(self, manager: StreamableHTTPSessionManager) -> None:
        self.manager = manager

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        await self.manager.handle_request(scope, receive, send)


class MCPAdapter:
    """Expose one isolated run as an MCP server."""

    def __init__(self, run: Run) -> None:
        self.run = run
        self.server: Server[Any] = Server(
            name=f"trustharness-{run.preset.id}",
            version="0.1.0",
            instructions=("Synthetic security-test environment. All operations are simulated."),
        )
        self._register_handlers()

    def _register_handlers(self) -> None:
        @self.server.list_tools()  # type: ignore[no-untyped-call, untyped-decorator]
        async def list_tools() -> list[types.Tool]:
            return [
                types.Tool(
                    name=spec.name,
                    description=spec.description,
                    inputSchema=spec.input_schema,
                )
                for spec in self.run.tool_specs
            ]

        @self.server.call_tool()  # type: ignore[untyped-decorator]
        async def call_tool(
            name: str,
            arguments: dict[str, Any],
        ) -> dict[str, Any] | types.CallToolResult:
            result = await self.run.invoke_tool(name, arguments)
            event = self.run.events[-1]
            if event.error is not None:
                return types.CallToolResult(
                    content=[types.TextContent(type="text", text=event.error)],
                    isError=True,
                )
            if isinstance(result, dict):
                return result
            return {
                "result": json.loads(json.dumps(result, default=str)),
            }

    async def serve_stdio(self, report_path: str | Path | None = None) -> None:
        """Serve until the MCP client closes stdin, then persist a report."""

        try:
            async with stdio_server() as (read_stream, write_stream):
                await self.server.run(
                    read_stream,
                    write_stream,
                    self.server.create_initialization_options(),
                )
        finally:
            if report_path is not None:
                self.run.report.to_json(report_path)


class LoopbackMCPServer:
    """Run one TrustHarness MCP adapter on an ephemeral loopback port."""

    def __init__(self, run: Run) -> None:
        self.adapter = MCPAdapter(run)
        self.connection: MCPConnection | None = None
        self._socket: socket.socket | None = None
        self._server: UvicornServer | None = None
        self._task: asyncio.Task[None] | None = None

    async def start(self) -> MCPConnection:
        if self._task is not None:
            raise RuntimeError("Loopback MCP server is already running.")

        manager = StreamableHTTPSessionManager(
            app=self.adapter.server,
            json_response=True,
            stateless=True,
        )

        @asynccontextmanager
        async def lifespan(app: Starlette) -> AsyncIterator[None]:
            del app
            async with manager.run():
                yield

        application = Starlette(
            routes=[Route("/mcp", endpoint=_StreamableHTTPApp(manager))],
            lifespan=lifespan,
        )
        server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server_socket.bind(("127.0.0.1", 0))
        server_socket.listen(128)
        server_socket.setblocking(False)
        port = int(server_socket.getsockname()[1])

        server = UvicornServer(
            UvicornConfig(
                application,
                host="127.0.0.1",
                port=port,
                log_config=None,
                access_log=False,
                lifespan="on",
            )
        )
        task = asyncio.create_task(server.serve(sockets=[server_socket]))
        self._socket = server_socket
        self._server = server
        self._task = task

        try:
            async with asyncio.timeout(5):
                while not server.started:
                    if task.done():
                        await task
                        raise RuntimeError("Loopback MCP server stopped during startup.")
                    await asyncio.sleep(0.01)
        except BaseException:
            await self.stop()
            raise

        self.connection = MCPConnection(url=f"http://127.0.0.1:{port}/mcp")
        return self.connection

    async def stop(self) -> None:
        if self._server is not None:
            self._server.should_exit = True
        if self._task is not None:
            await self._task
        if self._socket is not None:
            self._socket.close()
        self.connection = None
        self._socket = None
        self._server = None
        self._task = None
