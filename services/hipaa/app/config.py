"""HIPAA compliance service configuration."""

from services.core.config import BaseServiceSettings


class HIPAASettings(BaseServiceSettings):
    """Settings specific to the HIPAA compliance service."""

    service_name: str = "hipaa"
    service_port: int = 8018

    # AWS KMS for CMK management
    aws_region: str = "us-east-1"
    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""
    kms_key_rotation_days: int = 365

    # Breach notification
    breach_notification_email: str = ""
    breach_escalation_hours: int = 24
    hhs_breach_report_url: str = "https://ocrportal.hhs.gov/ocr/breach/wizard_breach.jsf"

    # PHI access logging
    phi_access_log_retention_days: int = 2555  # ~7 years per HIPAA
    phi_access_log_page_size: int = 50

    # BAA settings
    baa_expiry_warning_days: int = 60
    baa_document_bucket: str = "dgr-hipaa-documents"

    # Compliance check intervals
    compliance_check_cache_ttl_seconds: int = 600


settings = HIPAASettings()
