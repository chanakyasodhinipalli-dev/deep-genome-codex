"""MCP gateway service business logic."""

from __future__ import annotations

import asyncio
import os
import signal
import subprocess
import time
from datetime import UTC, datetime
from typing import Any

from .config import MCPGatewaySettings, MCPServerConfig
from .schemas import (
    ContentBlock,
    MCPServerInfo,
    MCPToolInfo,
    ServerHealthResponse,
    ServerRestartResponse,
    ServerStatus,
    ServerTier,
    ToolCallResponse,
    ToolCallResult,
    ToolParameter,
)


class ManagedServer:
    """Represents a running MCP server process with its metadata."""

    def __init__(self, config: MCPServerConfig) -> None:
        self.config = config
        self.process: subprocess.Popen | None = None
        self.status: ServerStatus = ServerStatus.STOPPED
        self.started_at: datetime | None = None
        self.last_health_check: datetime | None = None
        self.error_message: str | None = None
        self.tools: list[MCPToolInfo] = []
        self._reader: Any = None
        self._writer: Any = None

    @property
    def uptime_seconds(self) -> float | None:
        if self.started_at is None:
            return None
        return (datetime.now(UTC) - self.started_at).total_seconds()

    @property
    def pid(self) -> int | None:
        if self.process is not None:
            return self.process.pid
        return None


class MCPGatewayService:
    """Manages MCP server lifecycle and routes tool calls to the correct server."""

    def __init__(self, settings: MCPGatewaySettings) -> None:
        self.settings = settings
        self._servers: dict[str, ManagedServer] = {}
        self._tool_registry: dict[str, str] = {}  # tool_name -> server_name

        # Initialize server entries from config
        for server_config in settings.mcp_servers:
            self._servers[server_config.name] = ManagedServer(server_config)

    # ── Server lifecycle ────────────────────────────────────────────

    async def start_server(self, name: str) -> None:
        """Start an MCP server subprocess using stdio transport."""
        server = self._servers.get(name)
        if server is None:
            raise ValueError(f"Unknown MCP server: {name}")

        if server.status == ServerStatus.RUNNING:
            return

        server.status = ServerStatus.STARTING

        try:
            env = {**os.environ, **server.config.env}
            server.process = subprocess.Popen(
                [server.config.command, *server.config.args],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                env=env,
            )
            server.started_at = datetime.now(UTC)
            server.status = ServerStatus.RUNNING
            server.error_message = None

            # Discover available tools via MCP initialize + tools/list
            await self._discover_tools(server)

        except Exception as exc:
            server.status = ServerStatus.ERROR
            server.error_message = str(exc)
            raise

    async def stop_server(self, name: str) -> None:
        """Stop an MCP server subprocess."""
        server = self._servers.get(name)
        if server is None or server.process is None:
            return

        try:
            server.process.terminate()
            server.process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            server.process.kill()
        finally:
            server.process = None
            server.status = ServerStatus.STOPPED
            server.started_at = None
            # Unregister tools
            self._tool_registry = {
                k: v for k, v in self._tool_registry.items() if v != name
            }
            server.tools.clear()

    async def restart_server(self, name: str) -> ServerRestartResponse:
        """Restart an MCP server."""
        server = self._servers.get(name)
        if server is None:
            raise ValueError(f"Unknown MCP server: {name}")

        server.status = ServerStatus.RESTARTING
        await self.stop_server(name)
        await self.start_server(name)

        return ServerRestartResponse(
            name=name,
            status=server.status,
            message=f"Server '{name}' restarted successfully",
        )

    async def _discover_tools(self, server: ManagedServer) -> None:
        """Discover available tools from an MCP server via the MCP protocol.

        Sends the initialize and tools/list JSON-RPC messages over stdio
        and parses the tool definitions from the response.
        """
        import json

        if server.process is None or server.process.stdin is None or server.process.stdout is None:
            return

        # Send initialize request
        init_request = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "dgr-mcp-gateway", "version": "0.1.0"},
            },
        }

        try:
            msg = json.dumps(init_request) + "\n"
            server.process.stdin.write(msg.encode())
            server.process.stdin.flush()

            # Read initialize response
            line = server.process.stdout.readline()
            if line:
                init_response = json.loads(line)

                # Send initialized notification
                initialized = {
                    "jsonrpc": "2.0",
                    "method": "notifications/initialized",
                }
                server.process.stdin.write((json.dumps(initialized) + "\n").encode())
                server.process.stdin.flush()

                # Request tools list
                tools_request = {
                    "jsonrpc": "2.0",
                    "id": 2,
                    "method": "tools/list",
                    "params": {},
                }
                server.process.stdin.write((json.dumps(tools_request) + "\n").encode())
                server.process.stdin.flush()

                line = server.process.stdout.readline()
                if line:
                    tools_response = json.loads(line)
                    tools_data = tools_response.get("result", {}).get("tools", [])

                    server.tools.clear()
                    for tool_data in tools_data:
                        params = []
                        input_schema = tool_data.get("inputSchema", {})
                        properties = input_schema.get("properties", {})
                        required_params = input_schema.get("required", [])

                        for param_name, param_info in properties.items():
                            params.append(
                                ToolParameter(
                                    name=param_name,
                                    type=param_info.get("type", "string"),
                                    description=param_info.get("description"),
                                    required=param_name in required_params,
                                    default=str(param_info["default"]) if "default" in param_info else None,
                                )
                            )

                        tool = MCPToolInfo(
                            name=tool_data["name"],
                            description=tool_data.get("description"),
                            server_name=server.config.name,
                            parameters=params,
                        )
                        server.tools.append(tool)
                        self._tool_registry[tool_data["name"]] = server.config.name

        except Exception as exc:
            server.error_message = f"Tool discovery failed: {exc}"

    # ── Server info ─────────────────────────────────────────────────

    async def list_servers(self) -> list[MCPServerInfo]:
        """List all registered MCP servers and their statuses."""
        return [
            MCPServerInfo(
                name=s.config.name,
                status=s.status,
                tier=ServerTier(s.config.tier),
                tools_count=len(s.tools),
                uptime_seconds=s.uptime_seconds,
                last_health_check=s.last_health_check,
                error_message=s.error_message,
                pid=s.pid,
            )
            for s in self._servers.values()
        ]

    async def list_tools(self) -> list[MCPToolInfo]:
        """List all available tools across all servers."""
        all_tools: list[MCPToolInfo] = []
        for server in self._servers.values():
            all_tools.extend(server.tools)
        return all_tools

    # ── Tool invocation ─────────────────────────────────────────────

    async def call_tool(
        self, tool_name: str, arguments: dict, timeout: int | None = None
    ) -> ToolCallResponse:
        """Invoke a tool on its registered MCP server.

        Sends a tools/call JSON-RPC message to the appropriate server
        and returns the result.
        """
        import json

        server_name = self._tool_registry.get(tool_name)
        if server_name is None:
            raise ValueError(f"Unknown tool: {tool_name}")

        server = self._servers.get(server_name)
        if server is None or server.status != ServerStatus.RUNNING:
            raise RuntimeError(f"Server '{server_name}' is not running")

        if server.process is None or server.process.stdin is None or server.process.stdout is None:
            raise RuntimeError(f"Server '{server_name}' has no active process")

        call_timeout = timeout or self.settings.tool_call_timeout_seconds
        start = time.monotonic()

        # Send tools/call request
        call_request = {
            "jsonrpc": "2.0",
            "id": int(time.time() * 1000),
            "method": "tools/call",
            "params": {
                "name": tool_name,
                "arguments": arguments,
            },
        }

        try:
            msg = json.dumps(call_request) + "\n"
            server.process.stdin.write(msg.encode())
            server.process.stdin.flush()

            # Read response with timeout
            loop = asyncio.get_event_loop()
            line = await asyncio.wait_for(
                loop.run_in_executor(None, server.process.stdout.readline),
                timeout=call_timeout,
            )

            elapsed = (time.monotonic() - start) * 1000
            response = json.loads(line)

            result_data = response.get("result", {})
            content_blocks = [
                ContentBlock(
                    type=c.get("type", "text"),
                    text=c.get("text"),
                    data=c.get("data"),
                    mime_type=c.get("mimeType"),
                    uri=c.get("uri"),
                )
                for c in result_data.get("content", [])
            ]

            return ToolCallResponse(
                tool_name=tool_name,
                server_name=server_name,
                result=ToolCallResult(
                    content=content_blocks,
                    is_error=result_data.get("isError", False),
                ),
                duration_ms=round(elapsed, 2),
            )

        except asyncio.TimeoutError:
            elapsed = (time.monotonic() - start) * 1000
            return ToolCallResponse(
                tool_name=tool_name,
                server_name=server_name,
                result=ToolCallResult(
                    content=[
                        ContentBlock(
                            type="text",
                            text=f"Tool call timed out after {call_timeout}s",
                        )
                    ],
                    is_error=True,
                ),
                duration_ms=round(elapsed, 2),
            )
        except Exception as exc:
            elapsed = (time.monotonic() - start) * 1000
            return ToolCallResponse(
                tool_name=tool_name,
                server_name=server_name,
                result=ToolCallResult(
                    content=[ContentBlock(type="text", text=str(exc))],
                    is_error=True,
                ),
                duration_ms=round(elapsed, 2),
            )

    # ── Health checks ───────────────────────────────────────────────

    async def check_server_health(self, name: str) -> ServerHealthResponse:
        """Health check a specific MCP server."""
        server = self._servers.get(name)
        if server is None:
            raise ValueError(f"Unknown MCP server: {name}")

        start = time.monotonic()

        if server.process is None or server.process.poll() is not None:
            server.status = ServerStatus.STOPPED
            server.last_health_check = datetime.now(UTC)
            return ServerHealthResponse(
                name=name,
                status=ServerStatus.STOPPED,
                tools_count=0,
                last_error="Process not running",
            )

        # Send a ping via MCP protocol
        import json

        try:
            ping_request = {
                "jsonrpc": "2.0",
                "id": 999,
                "method": "ping",
                "params": {},
            }
            server.process.stdin.write((json.dumps(ping_request) + "\n").encode())
            server.process.stdin.flush()

            loop = asyncio.get_event_loop()
            line = await asyncio.wait_for(
                loop.run_in_executor(None, server.process.stdout.readline),
                timeout=5,
            )

            elapsed = (time.monotonic() - start) * 1000
            server.last_health_check = datetime.now(UTC)
            server.status = ServerStatus.RUNNING

            return ServerHealthResponse(
                name=name,
                status=ServerStatus.RUNNING,
                response_time_ms=round(elapsed, 2),
                tools_count=len(server.tools),
                uptime_seconds=server.uptime_seconds,
            )
        except Exception as exc:
            elapsed = (time.monotonic() - start) * 1000
            server.error_message = str(exc)
            server.last_health_check = datetime.now(UTC)

            return ServerHealthResponse(
                name=name,
                status=ServerStatus.ERROR,
                response_time_ms=round(elapsed, 2),
                tools_count=len(server.tools),
                last_error=str(exc),
                uptime_seconds=server.uptime_seconds,
            )
