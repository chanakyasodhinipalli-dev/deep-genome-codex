"""Registry for managing multiple MCP server connections."""

from __future__ import annotations

import asyncio
from typing import Any

import structlog

from mcp_sdk.client import MCPClient
from mcp_sdk.models import (
    MCPHealthStatus,
    MCPServerConfig,
    MCPTool,
    MCPToolResult,
)

logger = structlog.get_logger(__name__)


class MCPRegistryError(Exception):
    """Raised when an MCP registry operation fails."""


class MCPRegistry:
    """Manages multiple MCP server connections and routes tool calls.

    Usage::

        registry = MCPRegistry()
        registry.register(MCPServerConfig(url="http://blast:8000", name="blast"))
        registry.register(MCPServerConfig(url="http://kegg:8001", name="kegg"))

        tools = await registry.discover_tools()
        result = await registry.call_tool("blastp", {"query": "MKWV..."})

        await registry.close_all()
    """

    def __init__(self) -> None:
        self._clients: dict[str, MCPClient] = {}
        self._tool_to_server: dict[str, str] = {}
        self._log = logger.bind(component="mcp_registry")

    @property
    def server_names(self) -> list[str]:
        """Return the names of all registered servers."""
        return list(self._clients.keys())

    def register(self, config: MCPServerConfig) -> None:
        """Register an MCP server.

        If a server with the same name is already registered, it will be
        replaced (the old client is NOT automatically closed).

        Args:
            config: Server configuration.
        """
        if config.name in self._clients:
            self._log.warning(
                "mcp_registry.register.replace",
                server_name=config.name,
            )

        client = MCPClient(config)
        self._clients[config.name] = client
        self._log.info(
            "mcp_registry.register",
            server_name=config.name,
            server_url=config.url,
        )

    def get_client(self, server_name: str) -> MCPClient:
        """Return the MCPClient for a registered server.

        Args:
            server_name: Name of the server.

        Returns:
            The MCPClient instance.

        Raises:
            MCPRegistryError: If no server with that name is registered.
        """
        client = self._clients.get(server_name)
        if client is None:
            raise MCPRegistryError(
                f"No MCP server registered with name '{server_name}'. "
                f"Available: {', '.join(self._clients.keys()) or '(none)'}"
            )
        return client

    async def discover_tools(self) -> list[MCPTool]:
        """List all tools across all registered MCP servers.

        Queries each server in parallel and builds an internal mapping of
        tool names to server names for routing.

        Returns:
            Combined list of MCPTool objects from all servers.
        """
        if not self._clients:
            return []

        self._log.info(
            "mcp_registry.discover_tools",
            server_count=len(self._clients),
        )

        tasks = {
            name: asyncio.create_task(client.list_tools())
            for name, client in self._clients.items()
        }

        all_tools: list[MCPTool] = []
        errors: list[str] = []

        for name, task in tasks.items():
            try:
                tools = await task
                for tool in tools:
                    self._tool_to_server[tool.name] = name
                all_tools.extend(tools)
            except Exception as exc:
                errors.append(f"{name}: {exc}")
                self._log.warning(
                    "mcp_registry.discover_tools.server_error",
                    server_name=name,
                    error=str(exc),
                )

        self._log.info(
            "mcp_registry.discover_tools.done",
            total_tools=len(all_tools),
            failed_servers=len(errors),
        )

        return all_tools

    async def call_tool(
        self, tool_name: str, arguments: dict[str, Any] | None = None,
    ) -> MCPToolResult:
        """Route a tool call to the correct MCP server.

        The tool-to-server mapping is built by ``discover_tools()``. If the
        mapping hasn't been populated yet, ``discover_tools()`` is called
        automatically.

        Args:
            tool_name: Name of the tool to invoke.
            arguments: Arguments to pass to the tool.

        Returns:
            MCPToolResult from the server.

        Raises:
            MCPRegistryError: If the tool is not found on any server.
        """
        if arguments is None:
            arguments = {}

        # Auto-discover if mapping is empty
        if not self._tool_to_server:
            await self.discover_tools()

        server_name = self._tool_to_server.get(tool_name)
        if server_name is None:
            raise MCPRegistryError(
                f"Tool '{tool_name}' not found on any registered MCP server. "
                f"Known tools: {', '.join(sorted(self._tool_to_server.keys())) or '(none)'}"
            )

        client = self._clients[server_name]
        self._log.info(
            "mcp_registry.call_tool",
            tool_name=tool_name,
            server_name=server_name,
        )
        return await client.call_tool(tool_name, arguments)

    async def health_check_all(self) -> list[MCPHealthStatus]:
        """Run health checks on all registered servers in parallel.

        Returns:
            List of MCPHealthStatus objects, one per server.
        """
        if not self._clients:
            return []

        tasks = {
            name: asyncio.create_task(client.health_check())
            for name, client in self._clients.items()
        }

        results: list[MCPHealthStatus] = []
        for name, task in tasks.items():
            try:
                status = await task
                results.append(status)
            except Exception as exc:
                results.append(
                    MCPHealthStatus(
                        server_name=name,
                        healthy=False,
                        error=f"Health check failed: {exc}",
                    )
                )

        healthy_count = sum(1 for s in results if s.healthy)
        self._log.info(
            "mcp_registry.health_check_all.done",
            total=len(results),
            healthy=healthy_count,
            unhealthy=len(results) - healthy_count,
        )

        return results

    async def close_all(self) -> None:
        """Close all registered MCP clients and clear the registry."""
        self._log.info(
            "mcp_registry.close_all",
            server_count=len(self._clients),
        )

        for name, client in self._clients.items():
            try:
                await client.close()
            except Exception as exc:
                self._log.warning(
                    "mcp_registry.close_all.error",
                    server_name=name,
                    error=str(exc),
                )

        self._clients.clear()
        self._tool_to_server.clear()
