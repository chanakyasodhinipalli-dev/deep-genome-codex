"""Pydantic v2 models for the MCP protocol."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field


class MCPServerConfig(BaseModel):
    """Configuration for connecting to an MCP server."""

    url: str
    name: str
    description: str = ""
    auth_token: str | None = None
    timeout_seconds: int = Field(default=30, ge=1, le=300)
    max_retries: int = Field(default=3, ge=0, le=10)


class MCPTool(BaseModel):
    """Represents a tool exposed by an MCP server."""

    name: str
    description: str
    input_schema: dict[str, Any] = Field(default_factory=dict)
    server_name: str


class MCPToolCall(BaseModel):
    """Represents an invocation of an MCP tool."""

    tool_name: str
    arguments: dict[str, Any] = Field(default_factory=dict)
    call_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    timestamp: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )


class MCPToolResult(BaseModel):
    """Result returned from an MCP tool invocation."""

    call_id: str
    tool_name: str
    result: Any = None
    error: str | None = None
    duration_ms: float = 0.0
    metadata: dict[str, Any] = Field(default_factory=dict)

    @property
    def is_success(self) -> bool:
        """Return True if the tool call completed without error."""
        return self.error is None


class MCPHealthStatus(BaseModel):
    """Health check result for an MCP server."""

    server_name: str
    healthy: bool
    latency_ms: float = 0.0
    last_check: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
    error: str | None = None
