"""MCP gateway service API routes with security hardening."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field

from services.core.security import SanitizationError

from .config import settings
from .schemas import (
    MCPServerInfo,
    MCPToolInfo,
    ServerHealthResponse,
    ServerRestartResponse,
    ToolCallRequest,
    ToolCallResponse,
)
from .security import mcp_security_gate
from .service import MCPGatewayService

router = APIRouter(prefix="/api/v1/mcp", tags=["mcp"])

_gateway_service = MCPGatewayService(settings)


# ── Kill Switch Schemas ──────────────────────────────────────────────


class KillSwitchRequest(BaseModel):
    """Request to activate a kill switch."""

    reason: str = Field(..., min_length=1, max_length=500)
    auto_resume_minutes: int | None = Field(default=None, ge=1, le=10080)


class KillSwitchResponse(BaseModel):
    """Response from kill switch operation."""

    server_name: str
    status: str
    reason: str | None = None
    auto_resume_at: str | None = None


# ── Server endpoints ─────────────────────────────────────────────────


@router.get("/servers", response_model=list[MCPServerInfo])
async def list_servers() -> list[MCPServerInfo]:
    """List all registered MCP servers and their statuses."""
    return await _gateway_service.list_servers()


@router.get("/tools", response_model=list[MCPToolInfo])
async def list_tools() -> list[MCPToolInfo]:
    """List all available tools across all MCP servers."""
    return await _gateway_service.list_tools()


@router.post("/tools/{tool_name}/call", response_model=ToolCallResponse)
async def call_tool(tool_name: str, body: ToolCallRequest) -> ToolCallResponse:
    """Invoke a tool on its MCP server with security gate checks.

    All tool calls pass through input sanitization, scope validation,
    and kill switch checks before execution.
    """
    # Look up which server owns this tool
    server_name = _gateway_service._tool_registry.get(tool_name)
    if server_name is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Unknown tool: {tool_name}",
        )

    # Security pre-check: sanitization + kill switch + scope validation
    try:
        sanitized_args = await mcp_security_gate.pre_check(
            tool_name=tool_name,
            server_name=server_name,
            arguments=body.arguments,
        )
    except SanitizationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Input sanitization failed: {exc}",
        ) from exc
    except PermissionError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc

    # Execute the tool call with sanitized arguments
    try:
        result = await _gateway_service.call_tool(
            tool_name=tool_name,
            arguments=sanitized_args,
            timeout=body.timeout_seconds,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    # Post-check: audit logging
    await mcp_security_gate.post_check(
        tool_name=tool_name,
        server_name=server_name,
        result=result,
        duration_ms=result.duration_ms,
        is_error=result.result.is_error,
    )

    return result


@router.get("/servers/{name}/health", response_model=ServerHealthResponse)
async def check_server_health(name: str) -> ServerHealthResponse:
    """Health check a specific MCP server."""
    try:
        return await _gateway_service.check_server_health(name)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc


@router.post("/servers/{name}/restart", response_model=ServerRestartResponse)
async def restart_server(name: str) -> ServerRestartResponse:
    """Restart an MCP server."""
    try:
        return await _gateway_service.restart_server(name)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to restart server: {exc}",
        ) from exc


# ── Kill Switch endpoints ────────────────────────────────────────────


@router.post("/servers/{name}/kill", response_model=KillSwitchResponse)
async def kill_server(name: str, body: KillSwitchRequest) -> KillSwitchResponse:
    """Activate the emergency kill switch for an MCP server.

    Immediately blocks all tool calls routed to this server.
    Optionally set an auto-resume timer.
    """
    result = mcp_security_gate.kill_switch.kill(
        server_name=name,
        reason=body.reason,
        auto_resume_minutes=body.auto_resume_minutes,
    )
    return KillSwitchResponse(**result)


@router.post("/servers/{name}/resume", response_model=KillSwitchResponse)
async def resume_server(name: str) -> KillSwitchResponse:
    """Deactivate the kill switch for an MCP server."""
    result = mcp_security_gate.kill_switch.resume(name)
    return KillSwitchResponse(**result)


@router.get("/kill-switches")
async def list_kill_switches() -> list[dict]:
    """List all currently active kill switches."""
    return mcp_security_gate.kill_switch.list_killed()
