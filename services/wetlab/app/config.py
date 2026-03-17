"""Wet-lab integration service configuration."""

from services.core.config import BaseServiceSettings


class WetlabSettings(BaseServiceSettings):
    """Settings specific to the wet-lab integration service."""

    service_name: str = "wetlab"
    service_port: int = 8020

    # Robot platform endpoints
    wetlab_opentrons_api_url: str = ""
    wetlab_hamilton_api_url: str = ""
    wetlab_beckman_api_url: str = ""
    wetlab_tecan_api_url: str = ""

    # Benchling LIMS
    wetlab_benchling_api_key: str = ""
    wetlab_benchling_tenant_url: str = ""

    # Limits and behaviour
    wetlab_max_experiments_per_project: int = 100
    wetlab_protocol_validation_enabled: bool = True

    # Connector timeouts
    wetlab_connector_timeout_seconds: float = 30.0
    wetlab_run_poll_interval_seconds: float = 5.0


settings = WetlabSettings()
