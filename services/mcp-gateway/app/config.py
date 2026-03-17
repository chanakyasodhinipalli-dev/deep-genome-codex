"""MCP gateway service configuration."""

from pydantic import BaseModel, Field

from services.core.config import BaseServiceSettings


class MCPServerConfig(BaseModel):
    """Configuration for a single MCP server."""

    name: str
    command: str
    args: list[str] = Field(default_factory=list)
    env: dict[str, str] = Field(default_factory=dict)
    tier: str = Field(default="tool", description="Server tier: tool, database, vault")
    auto_restart: bool = True
    health_check_interval: int = 30


class MCPGatewaySettings(BaseServiceSettings):
    """Settings specific to the MCP gateway service."""

    service_name: str = "mcp-gateway"
    service_port: int = 8007

    # MCP server registry
    mcp_servers: list[MCPServerConfig] = Field(default_factory=lambda: [
        MCPServerConfig(
            name="blast",
            command="python",
            args=["-m", "mcp_servers.blast"],
            tier="tool",
        ),
        MCPServerConfig(
            name="uniprot",
            command="python",
            args=["-m", "mcp_servers.uniprot"],
            tier="database",
        ),
        MCPServerConfig(
            name="kegg",
            command="python",
            args=["-m", "mcp_servers.kegg"],
            tier="database",
        ),
        MCPServerConfig(
            name="reactome",
            command="python",
            args=["-m", "mcp_servers.reactome"],
            tier="database",
        ),
        MCPServerConfig(
            name="string",
            command="python",
            args=["-m", "mcp_servers.string"],
            tier="database",
        ),
        MCPServerConfig(
            name="pubmed",
            command="python",
            args=["-m", "mcp_servers.pubmed"],
            tier="database",
        ),
        MCPServerConfig(
            name="clinvar",
            command="python",
            args=["-m", "mcp_servers.clinvar"],
            tier="database",
        ),
        MCPServerConfig(
            name="data-vault",
            command="python",
            args=["-m", "mcp_servers.data_vault"],
            tier="vault",
        ),
    ])

    # Timeouts
    tool_call_timeout_seconds: int = 120
    server_startup_timeout_seconds: int = 30

    # Connection pooling
    max_connections_per_server: int = 5


settings = MCPGatewaySettings()
