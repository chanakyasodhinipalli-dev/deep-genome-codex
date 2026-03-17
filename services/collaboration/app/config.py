"""Collaboration service configuration."""

from services.core.config import BaseServiceSettings


class CollaborationSettings(BaseServiceSettings):
    """Settings specific to the collaboration service."""

    service_name: str = "collaboration"
    service_port: int = 8016

    # Redis pub/sub channel for collaboration events
    redis_collaboration_channel: str = "dgr:collaboration"

    # Comment settings
    max_comment_body_length: int = 10000
    max_mentions_per_comment: int = 20

    # Workspace settings
    max_workspace_members: int = 50
    max_workspaces_per_project: int = 20

    # Config versioning
    max_config_versions_per_analysis: int = 100
    config_diff_max_size_bytes: int = 1048576  # 1 MB


settings = CollaborationSettings()
