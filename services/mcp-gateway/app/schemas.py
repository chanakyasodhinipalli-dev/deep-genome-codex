"""Pydantic v2 schemas for the MCP gateway service."""

from __future__ import annotations

from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


class ServerStatus(str, Enum):
    """MCP server operational statuses."""

    RUNNING = "running"
    STOPPED = "stopped"
    STARTING = "starting"
    ERROR = "error"
    RESTARTING = "restarting"


class ServerTier(str, Enum):
    """MCP server tiers."""

    TOOL = "tool"
    DATABASE = "database"
    VAULT = "vault"


# ── Server info ──────────────────────────────────────────────────────


class MCPServerInfo(BaseModel):
    """Information about a registered MCP server."""

    name: str
    status: ServerStatus
    tier: ServerTier
    tools_count: int = 0
    uptime_seconds: float | None = None
    last_health_check: datetime | None = None
    error_message: str | None = None
    version: str | None = None
    pid: int | None = None


# ── Tool info ────────────────────────────────────────────────────────


class ToolParameter(BaseModel):
    """A parameter for an MCP tool."""

    name: str
    type: str
    description: str | None = None
    required: bool = False
    default: str | None = None


class MCPToolInfo(BaseModel):
    """Information about an available MCP tool."""

    name: str
    description: str | None = None
    server_name: str
    parameters: list[ToolParameter] = Field(default_factory=list)
    category: str | None = None


# ── Tool call ────────────────────────────────────────────────────────


class ToolCallRequest(BaseModel):
    """Request to invoke an MCP tool."""

    arguments: dict = Field(default_factory=dict, description="Tool arguments as key-value pairs")
    timeout_seconds: int | None = Field(
        default=None, description="Override default timeout for this call"
    )


class ToolCallResult(BaseModel):
    """Result from an MCP tool invocation."""

    content: list[ContentBlock] = Field(default_factory=list)
    is_error: bool = False


class ContentBlock(BaseModel):
    """A content block returned by an MCP tool."""

    type: str = Field(..., description="Content type: text, image, resource")
    text: str | None = None
    data: str | None = None
    mime_type: str | None = None
    uri: str | None = None


# Fix forward reference
ToolCallResult.model_rebuild()


class ToolCallResponse(BaseModel):
    """Full response from a tool call including metadata."""

    tool_name: str
    server_name: str
    result: ToolCallResult
    duration_ms: float
    cached: bool = False


# ── Server health ────────────────────────────────────────────────────


class ServerHealthResponse(BaseModel):
    """Health check response for a specific MCP server."""

    name: str
    status: ServerStatus
    response_time_ms: float | None = None
    tools_count: int = 0
    last_error: str | None = None
    uptime_seconds: float | None = None
    memory_usage_mb: float | None = None


class ServerRestartResponse(BaseModel):
    """Response from restarting an MCP server."""

    name: str
    status: ServerStatus
    message: str
