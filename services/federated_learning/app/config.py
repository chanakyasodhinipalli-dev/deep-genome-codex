"""Federated Learning service configuration."""

from services.core.config import BaseServiceSettings


class FederatedLearningSettings(BaseServiceSettings):
    """Settings specific to the Federated Learning service."""

    service_name: str = "federated-learning"
    service_port: int = 8020

    # FL coordinator
    fl_coordinator_url: str = "http://localhost:8200"
    fl_min_participants: int = 3
    fl_aggregation_strategy: str = "fedavg"

    # Differential privacy
    fl_differential_privacy_epsilon: float = 1.0
    fl_differential_privacy_delta: float = 1e-5

    # Secure aggregation
    fl_secure_aggregation_enabled: bool = True

    # Training parameters
    fl_max_rounds: int = 100
    fl_round_timeout_seconds: int = 3600

    # Model storage
    fl_model_registry_bucket: str = "dgr-fl-models"

    # Limits
    fl_max_jobs_per_org: int = 10

    # Supported model architectures
    fl_supported_model_types: str = "esm2,dnabert2,scbert,custom"


settings = FederatedLearningSettings()
