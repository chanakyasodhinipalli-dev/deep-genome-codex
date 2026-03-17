"""Clinical trials integration service configuration."""

from services.core.config import BaseServiceSettings


class ClinicalTrialSettings(BaseServiceSettings):
    """Settings specific to the clinical trials integration service."""

    service_name: str = "clinical-trials"
    service_port: int = 8021

    # FHIR R4 endpoint
    clinical_trials_fhir_endpoint: str = ""
    clinical_trials_fhir_client_id: str = ""
    clinical_trials_fhir_client_secret: str = ""

    # REDCap
    clinical_trials_redcap_api_url: str = ""
    clinical_trials_redcap_api_token: str = ""

    # CDISC validation
    clinical_trials_cdisc_validation_enabled: bool = True

    # Limits
    clinical_trials_max_per_org: int = 50

    # PHI protection
    clinical_trials_phi_encryption_enabled: bool = True

    # Timeouts
    clinical_trials_fhir_timeout_seconds: float = 30.0
    clinical_trials_redcap_timeout_seconds: float = 30.0


settings = ClinicalTrialSettings()
