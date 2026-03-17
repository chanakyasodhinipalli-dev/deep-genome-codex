"""Model fine-tuning microservice configuration."""

from services.core.config import BaseServiceSettings


class FineTuningSettings(BaseServiceSettings):
    """Settings specific to the model fine-tuning microservice."""

    service_name: str = "model-finetuning"
    service_port: int = 8025

    # S3 buckets for base model weights and fine-tuned outputs
    finetuning_base_model_bucket: str = "dgr-base-models"
    finetuning_output_bucket: str = "dgr-finetuned-models"

    # Training constraints
    finetuning_max_epochs: int = 50
    finetuning_gpu_instance_type: str = "p4d.24xlarge"
    finetuning_max_concurrent_jobs: int = 4
    finetuning_max_jobs_per_org: int = 20
    finetuning_max_dataset_size_gb: float = 50.0
    finetuning_checkpoint_interval_epochs: int = 5

    # Triton Inference Server
    triton_inference_url: str = "http://localhost:8000"

    # Supported base model identifiers (comma-separated)
    supported_base_models: str = (
        "esm2-8m,esm2-35m,esm2-150m,esm2-650m,dnabert2,scbert,protgpt2,evo2-small"
    )

    # GPU pricing (per hour in USD)
    gpu_cost_p4d: float = 32.77
    gpu_cost_p5: float = 98.32
    gpu_cost_g5: float = 1.006
    gpu_cost_p3: float = 12.24

    # Storage cost per GB per month
    storage_cost_per_gb_month: float = 0.023

    @property
    def supported_base_models_list(self) -> list[str]:
        """Return the supported base models as a Python list."""
        return [m.strip() for m in self.supported_base_models.split(",") if m.strip()]


settings = FineTuningSettings()
