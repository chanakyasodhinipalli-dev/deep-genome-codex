"""Tests for mcp_sdk.client with mocked httpx responses."""

from __future__ import annotations

import json

import httpx
import pytest
import respx

from mcp_sdk.client import MCPClient, MCPClientError
from mcp_sdk.models import MCPServerConfig


@pytest.fixture
def config() -> MCPServerConfig:
    return MCPServerConfig(
        url="http://testserver",
        name="test-mcp",
        description="Test MCP server",
        timeout_seconds=5,
        max_retries=2,
    )


@pytest.fixture
def config_with_auth() -> MCPServerConfig:
    return MCPServerConfig(
        url="http://testserver",
        name="test-mcp-auth",
        auth_token="secret-token-123",
        timeout_seconds=5,
        max_retries=0,
    )


# ---------------------------------------------------------------------------
# list_tools
# ---------------------------------------------------------------------------


class TestListTools:
    @respx.mock
    @pytest.mark.asyncio
    async def test_list_tools_returns_tools(self, config: MCPServerConfig) -> None:
        tools_response = [
            {
                "name": "blastp",
                "description": "Protein BLAST search",
                "input_schema": {"type": "object", "properties": {"query": {"type": "string"}}},
            },
            {
                "name": "blastx",
                "description": "Translated nucleotide BLAST",
                "inputSchema": {"type": "object"},
            },
        ]
        respx.get("http://testserver/tools").mock(
            return_value=httpx.Response(200, json=tools_response)
        )

        async with MCPClient(config) as client:
            tools = await client.list_tools()

        assert len(tools) == 2
        assert tools[0].name == "blastp"
        assert tools[0].server_name == "test-mcp"
        assert tools[0].input_schema == {
            "type": "object",
            "properties": {"query": {"type": "string"}},
        }
        assert tools[1].name == "blastx"

    @respx.mock
    @pytest.mark.asyncio
    async def test_list_tools_dict_response(self, config: MCPServerConfig) -> None:
        """Server returns {"tools": [...]} wrapper."""
        tools_response = {
            "tools": [
                {"name": "tool1", "description": "First tool"},
            ]
        }
        respx.get("http://testserver/tools").mock(
            return_value=httpx.Response(200, json=tools_response)
        )

        async with MCPClient(config) as client:
            tools = await client.list_tools()

        assert len(tools) == 1
        assert tools[0].name == "tool1"

    @respx.mock
    @pytest.mark.asyncio
    async def test_list_tools_server_error_retries(
        self, config: MCPServerConfig
    ) -> None:
        route = respx.get("http://testserver/tools")
        route.side_effect = [
            httpx.Response(500, text="Internal Server Error"),
            httpx.Response(500, text="Internal Server Error"),
            httpx.Response(500, text="Internal Server Error"),
        ]

        async with MCPClient(config) as client:
            with pytest.raises(MCPClientError, match="failed after 3 attempts"):
                await client.list_tools()


# ---------------------------------------------------------------------------
# call_tool
# ---------------------------------------------------------------------------


class TestCallTool:
    @respx.mock
    @pytest.mark.asyncio
    async def test_call_tool_success(self, config: MCPServerConfig) -> None:
        tool_response = {
            "jsonrpc": "2.0",
            "result": {"alignments": [{"score": 99.5}]},
            "id": "ignored",
        }
        respx.post("http://testserver/tools/blastp").mock(
            return_value=httpx.Response(200, json=tool_response)
        )

        async with MCPClient(config) as client:
            result = await client.call_tool("blastp", {"query": "MKWV"})

        assert result.tool_name == "blastp"
        assert result.error is None
        assert result.is_success is True
        assert result.result == {"alignments": [{"score": 99.5}]}
        assert result.duration_ms > 0
        assert result.metadata["server_name"] == "test-mcp"

    @respx.mock
    @pytest.mark.asyncio
    async def test_call_tool_json_rpc_error(self, config: MCPServerConfig) -> None:
        tool_response = {
            "jsonrpc": "2.0",
            "error": {"code": -32600, "message": "Invalid request"},
            "id": "abc",
        }
        respx.post("http://testserver/tools/bad_tool").mock(
            return_value=httpx.Response(200, json=tool_response)
        )

        async with MCPClient(config) as client:
            result = await client.call_tool("bad_tool", {})

        assert result.error is not None
        assert "Invalid request" in result.error
        assert result.is_success is False

    @respx.mock
    @pytest.mark.asyncio
    async def test_call_tool_retries_on_503(self, config: MCPServerConfig) -> None:
        route = respx.post("http://testserver/tools/flaky")
        route.side_effect = [
            httpx.Response(503, text="Service Unavailable"),
            httpx.Response(200, json={"result": "ok"}),
        ]

        async with MCPClient(config) as client:
            result = await client.call_tool("flaky", {})

        assert result.error is None
        assert result.result == "ok"

    @respx.mock
    @pytest.mark.asyncio
    async def test_call_tool_connection_error(
        self, config: MCPServerConfig
    ) -> None:
        respx.post("http://testserver/tools/unreachable").mock(
            side_effect=httpx.ConnectError("Connection refused")
        )

        async with MCPClient(config) as client:
            result = await client.call_tool("unreachable", {})

        assert result.error is not None
        assert "failed after" in result.error

    @respx.mock
    @pytest.mark.asyncio
    async def test_call_tool_sends_json_rpc_payload(
        self, config: MCPServerConfig
    ) -> None:
        route = respx.post("http://testserver/tools/mytool").mock(
            return_value=httpx.Response(200, json={"result": "ok"})
        )

        async with MCPClient(config) as client:
            await client.call_tool("mytool", {"param1": "value1"})

        request = route.calls[0].request
        body = json.loads(request.content)
        assert body["jsonrpc"] == "2.0"
        assert body["method"] == "tool/call"
        assert body["params"]["name"] == "mytool"
        assert body["params"]["arguments"] == {"param1": "value1"}


# ---------------------------------------------------------------------------
# health_check
# ---------------------------------------------------------------------------


class TestHealthCheck:
    @respx.mock
    @pytest.mark.asyncio
    async def test_healthy_server(self, config: MCPServerConfig) -> None:
        respx.get("http://testserver/health").mock(
            return_value=httpx.Response(200, json={"status": "ok"})
        )

        async with MCPClient(config) as client:
            status = await client.health_check()

        assert status.healthy is True
        assert status.server_name == "test-mcp"
        assert status.error is None
        assert status.latency_ms > 0

    @respx.mock
    @pytest.mark.asyncio
    async def test_unhealthy_server(self, config: MCPServerConfig) -> None:
        respx.get("http://testserver/health").mock(
            return_value=httpx.Response(503, text="Unhealthy")
        )

        async with MCPClient(config) as client:
            status = await client.health_check()

        assert status.healthy is False
        assert status.error is not None
        assert "503" in status.error

    @respx.mock
    @pytest.mark.asyncio
    async def test_unreachable_server(self, config: MCPServerConfig) -> None:
        respx.get("http://testserver/health").mock(
            side_effect=httpx.ConnectError("Connection refused")
        )

        async with MCPClient(config) as client:
            status = await client.health_check()

        assert status.healthy is False
        assert "Connection" in (status.error or "")


# ---------------------------------------------------------------------------
# Auth header
# ---------------------------------------------------------------------------


class TestAuth:
    @respx.mock
    @pytest.mark.asyncio
    async def test_auth_header_sent(
        self, config_with_auth: MCPServerConfig
    ) -> None:
        route = respx.get("http://testserver/tools").mock(
            return_value=httpx.Response(200, json=[])
        )

        async with MCPClient(config_with_auth) as client:
            await client.list_tools()

        request = route.calls[0].request
        assert request.headers["authorization"] == "Bearer secret-token-123"

    @respx.mock
    @pytest.mark.asyncio
    async def test_no_auth_header_when_none(
        self, config: MCPServerConfig
    ) -> None:
        route = respx.get("http://testserver/tools").mock(
            return_value=httpx.Response(200, json=[])
        )

        async with MCPClient(config) as client:
            await client.list_tools()

        request = route.calls[0].request
        assert "authorization" not in request.headers


# ---------------------------------------------------------------------------
# Context manager
# ---------------------------------------------------------------------------


class TestContextManager:
    @respx.mock
    @pytest.mark.asyncio
    async def test_context_manager_closes_client(
        self, config: MCPServerConfig
    ) -> None:
        async with MCPClient(config) as client:
            assert client is not None
        # After exit, the httpx client should be closed
        assert client._http.is_closed
