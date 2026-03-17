"""HITRUST CSF compliance service configuration."""

from services.core.config import BaseServiceSettings


class HITRUSTSettings(BaseServiceSettings):
    """Settings specific to the HITRUST CSF compliance service."""

    service_name: str = "hitrust"
    service_port: int = 8019

    # HITRUST assessment configuration
    hitrust_mode_enabled: bool = False
    hitrust_assessor_org: str = ""
    hitrust_assessment_id: str = ""
    csf_version: str = "11.3"

    # Control mapping limits
    max_control_mappings_per_assessment: int = 1000

    # Remediation alerting
    remediation_alert_days_before_deadline: int = 14

    # Automated evidence collection
    auto_evidence_collection_enabled: bool = True


settings = HITRUSTSettings()
