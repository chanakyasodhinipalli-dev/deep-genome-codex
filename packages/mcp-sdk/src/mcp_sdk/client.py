"""MCP client for communicating with a single MCP server."""

from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any, Self

import httpx
import structlog

from mcp_sdk.models import (
    MCPHealthStatus,
    MCPServerConfig,
    MCPTool,
    MCPToolCall,
    MCPToolResult,
)

logger = structlog.get_logger(__name__)


class MCPClientError(Exception):
    """Raised when an MCP client operation fails."""


class MCPClient:
    """Async client for interacting with a single MCP server.

    Supports the async context manager protocol for automatic resource cleanup.

    Usage::

        config = MCPServerConfig(url="http://localhost:8000", name="blast")
        async with MCPClient(config) as client:
            tools = await client.list_tools()
            result = await client.call_tool("blastp", {"query": "MKWV..."})
    """

    def __init__(self, config: MCPServerConfig) -> None:
        self._config = config
        self._log = logger.bind(server_name=config.name, server_url=config.url)

        headers: dict[str, str] = {
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        if config.auth_token:
            headers["Authorization"] = f"Bearer {config.auth_token}"

        self._http = httpx.AsyncClient(
            base_url=config.url,
            headers=headers,
            timeout=httpx.Timeout(config.timeout_seconds),
        )

    @property
    def config(self) -> MCPServerConfig:
        """Return the server configuration."""
        return self._config

    # -- Context manager protocol ------------------------------------------

    async def __aenter__(self) -> Self:
        self._log.info("mcp_client.open")
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: Any,
    ) -> None:
        await self.close()

    # -- Public API ---------------------------------------------------------

    async def list_tools(self) -> list[MCPTool]:
        """Retrieve the list of tools available on this MCP server.

        Returns:
            List of MCPTool objects.

        Raises:
            MCPClientError: If the request fails after retries.
        """
        self._log.info("mcp_client.list_tools")

        response = await self._request_with_retry("GET", "/tools")
        data = response.json()

        tools_data = data if isinstance(data, list) else data.get("tools", [])
        tools = [
            MCPTool(
                name=t["name"],
                description=t.get("description", ""),
                input_schema=t.get("input_schema", t.get("inputSchema", {})),
                server_name=self._config.name,
            )
            for t in tools_data
        ]

        self._log.info("mcp_client.list_tools.done", tool_count=len(tools))
        return tools

    async def call_tool(
        self, tool_name: str, arguments: dict[str, Any] | None = None,
    ) -> MCPToolResult:
        """Invoke a tool on this MCP server.

        Includes retry logic and duration measurement.

        Args:
            tool_name: Name of the tool to call.
            arguments: Keyword arguments to pass to the tool.

        Returns:
            MCPToolResult with the tool's output.
        """
        if arguments is None:
            arguments = {}

        tool_call = MCPToolCall(tool_name=tool_name, arguments=arguments)
        self._log.info(
            "mcp_client.call_tool",
            tool_name=tool_name,
            call_id=tool_call.call_id,
        )

        payload = {
            "jsonrpc": "2.0",
            "method": "tool/call",
            "id": tool_call.call_id,
            "params": {
                "name": tool_name,
                "arguments": arguments,
            },
        }

        start = time.perf_counter()
        error_msg: str | None = None
        result_data: Any = None

        try:
            response = await self._request_with_retry(
                "POST", f"/tools/{tool_name}", json=payload
            )
            body = response.json()

            # Handle JSON-RPC style response
            if "error" in body and body["error"] is not None:
                err = body["error"]
                error_msg = (
                    err.get("message", str(err))
                    if isinstance(err, dict)
                    else str(err)
                )
            else:
                result_data = body.get("result", body)

        except MCPClientError as exc:
            error_msg = str(exc)
        finally:
            duration_ms = (time.perf_counter() - start) * 1000

        tool_result = MCPToolResult(
            call_id=tool_call.call_id,
            tool_name=tool_name,
            result=result_data,
            error=error_msg,
            duration_ms=round(duration_ms, 2),
            metadata={"server_name": self._config.name},
        )

        if error_msg:
            self._log.warning(
                "mcp_client.call_tool.error",
                tool_name=tool_name,
                call_id=tool_call.call_id,
                error=error_msg,
                duration_ms=tool_result.duration_ms,
            )
        else:
            self._log.info(
                "mcp_client.call_tool.done",
                tool_name=tool_name,
                call_id=tool_call.call_id,
                duration_ms=tool_result.duration_ms,
            )

        return tool_result

    async def health_check(self) -> MCPHealthStatus:
        """Check the health of this MCP server.

        Returns:
            MCPHealthStatus with connectivity info.
        """
        self._log.debug("mcp_client.health_check")

        start = time.perf_counter()
        error_msg: str | None = None
        healthy = False

        try:
            response = await self._http.get("/health")
            response.raise_for_status()
            healthy = True
        except httpx.HTTPStatusError as exc:
            error_msg = f"HTTP {exc.response.status_code}: {exc.response.text[:200]}"
        except httpx.RequestError as exc:
            error_msg = f"Connection error: {exc}"
        finally:
            latency_ms = (time.perf_counter() - start) * 1000

        status = MCPHealthStatus(
            server_name=self._config.name,
            healthy=healthy,
            latency_ms=round(latency_ms, 2),
            last_check=datetime.now(timezone.utc),
            error=error_msg,
        )

        self._log.info(
            "mcp_client.health_check.done",
            healthy=healthy,
            latency_ms=status.latency_ms,
        )
        return status

    async def close(self) -> None:
        """Close the underlying HTTP client and release resources."""
        self._log.info("mcp_client.close")
        await self._http.aclose()

    # -- Internal helpers ---------------------------------------------------

    async def _request_with_retry(
        self,
        method: str,
        path: str,
        **kwargs: Any,
    ) -> httpx.Response:
        """Execute an HTTP request with retry logic.

        Retries on transient HTTP errors (429, 500, 502, 503, 504) and
        connection errors, up to ``max_retries`` from the config.

        Args:
            method: HTTP method (GET, POST, etc.).
            path: URL path relative to the server base URL.
            **kwargs: Additional keyword arguments for httpx request.

        Returns:
            httpx.Response on success.

        Raises:
            MCPClientError: If all retries are exhausted.
        """
        retryable_status_codes = {429, 500, 502, 503, 504}
        last_error: Exception | None = None

        for attempt in range(1 + self._config.max_retries):
            try:
                response = await self._http.request(method, path, **kwargs)

                if response.status_code in retryable_status_codes:
                    self._log.warning(
                        "mcp_client.request.retryable_status",
                        method=method,
                        path=path,
                        status_code=response.status_code,
                        attempt=attempt + 1,
                    )
                    last_error = httpx.HTTPStatusError(
                        f"HTTP {response.status_code}",
                        request=response.request,
                        response=response,
                    )
                    continue

                response.raise_for_status()
                return response

            except httpx.RequestError as exc:
                self._log.warning(
                    "mcp_client.request.connection_error",
                    method=method,
                    path=path,
                    attempt=attempt + 1,
                    error=str(exc),
                )
                last_error = exc

        raise MCPClientError(
            f"Request {method} {path} failed after "
            f"{1 + self._config.max_retries} attempts: {last_error}"
        )
