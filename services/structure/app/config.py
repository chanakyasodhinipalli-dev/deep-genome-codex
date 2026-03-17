"""Structure service configuration."""

from services.core.config import BaseServiceSettings


class StructureSettings(BaseServiceSettings):
    """Settings specific to the structure prediction service."""

    service_name: str = "structure"
    service_port: int = 8003

    # Prediction models
    default_prediction_model: str = "esmfold"
    supported_models: list[str] = [
        "esmfold",
        "chai-1",
        "boltz-2",
    ]

    # GPU / Triton
    triton_url: str = "localhost:8001"
    triton_grpc_port: int = 8001
    max_concurrent_predictions: int = 4

    # S3 storage for PDB files
    pdb_storage_prefix: str = "structures/predictions"

    # Celery queue
    celery_prediction_queue: str = "structure_predictions"

    # Limits
    max_sequence_length: int = 2500
    max_sequences_per_request: int = 10

    # MCP gateway for annotation calls
    mcp_gateway_host: str = "localhost"
    mcp_gateway_port: int = 8007


settings = StructureSettings()
