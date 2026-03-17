"""Base configuration for all Deep Genome Research microservices."""

from pydantic_settings import BaseSettings


class BaseServiceSettings(BaseSettings):
    """Base settings shared across all FastAPI backend services.

    Values are loaded from environment variables (case-insensitive) and
    optionally from a `.env` file located in the working directory.
    """

    # General
    environment: str = "development"
    debug: bool = False
    log_level: str = "INFO"
    service_name: str = "unknown"
    service_version: str = "0.1.0"

    # PostgreSQL
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_user: str = "deepgenome"
    postgres_password: str = "deepgenome_dev"
    postgres_db: str = "deepgenome"

    # Redis
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_password: str = ""

    # Qdrant
    qdrant_host: str = "localhost"
    qdrant_port: int = 6333
    qdrant_api_key: str = ""

    # Elasticsearch
    elasticsearch_host: str = "localhost"
    elasticsearch_port: int = 9200
    elasticsearch_password: str = "elastic_dev"

    # S3 / MinIO
    s3_endpoint: str = "http://localhost:9000"
    s3_access_key: str = "minioadmin"
    s3_secret_key: str = "minioadmin"
    s3_region: str = "us-east-1"
    s3_bucket_datasets: str = "dgr-datasets-dev"
    s3_bucket_reports: str = "dgr-reports-dev"
    s3_bucket_models: str = "dgr-models-dev"

    # Auth0
    auth0_domain: str = ""
    auth0_audience: str = ""
    auth0_issuer: str = ""

    # Anthropic
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-sonnet-4-20250514"

    # OpenTelemetry
    otel_exporter_otlp_endpoint: str = "http://localhost:4317"

    # Celery
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"

    # Phase 3: Security & Compliance
    encryption_key: str = ""
    rate_limit_per_minute: int = 60
    rate_limit_window_seconds: int = 60
    enable_security_headers: bool = True
    cors_allowed_origins: str = ""

    # Phase 3: LangSmith observability
    langsmith_api_key: str = ""
    langsmith_project: str = "deep-genome-research"
    langsmith_endpoint: str = "https://api.smith.langchain.com"

    # Phase 3: PagerDuty / Slack alerting
    pagerduty_routing_key: str = ""
    slack_security_webhook_url: str = ""

    # Phase 3: pgBouncer
    pgbouncer_enabled: bool = False
    pgbouncer_host: str = "localhost"
    pgbouncer_port: int = 6432

    # Phase 4: Advanced AI Models
    boltz2_endpoint: str = "http://localhost:8101"
    evo2_nim_endpoint: str = "http://localhost:8102"
    esm3_forge_api_key: str = ""
    esm3_forge_endpoint: str = "https://forge.evolutionaryscale.ai/api/v1"
    triton_inference_url: str = "http://localhost:8000"
    nextflow_api_url: str = "http://localhost:8103"
    nextflow_work_dir: str = "/tmp/nextflow-work"
    nf_tower_access_token: str = ""
    nf_tower_api_url: str = ""

    # Phase 4: Enterprise Features
    stripe_secret_key: str = ""
    stripe_publishable_key: str = ""
    stripe_webhook_secret: str = ""

    # Phase 4: HIPAA Compliance
    hipaa_mode_enabled: bool = False
    customer_managed_key_arn: str = ""
    phi_encryption_key: str = ""
    hipaa_audit_log_bucket: str = "dgr-hipaa-audit-dev"
    baa_template_s3_key: str = "templates/baa_template.pdf"

    # Phase 6: Enterprise Maturity
    hitrust_mode_enabled: bool = False
    hitrust_assessor_org: str = ""
    hitrust_assessment_id: str = ""

    # Phase 6: Federated Learning
    fl_coordinator_url: str = "http://localhost:8200"
    fl_min_participants: int = 3
    fl_aggregation_strategy: str = "fedavg"
    fl_differential_privacy_epsilon: float = 1.0
    fl_secure_aggregation_enabled: bool = True
    fl_max_rounds: int = 100
    fl_round_timeout_seconds: int = 3600

    # Phase 6: Custom Model Fine-tuning
    finetuning_base_model_bucket: str = "dgr-base-models"
    finetuning_output_bucket: str = "dgr-finetuned-models"
    finetuning_max_epochs: int = 50
    finetuning_gpu_instance_type: str = "p4d.24xlarge"
    finetuning_max_concurrent_jobs: int = 4

    # Phase 6: Wet-lab Integration
    wetlab_opentrons_api_url: str = ""
    wetlab_hamilton_api_url: str = ""
    wetlab_benchling_api_key: str = ""
    wetlab_benchling_tenant_url: str = ""

    # Phase 6: Clinical Trials
    clinical_trials_fhir_endpoint: str = ""
    clinical_trials_redcap_api_url: str = ""
    clinical_trials_redcap_api_token: str = ""
    clinical_trials_cdisc_validation_enabled: bool = True

    # Phase 6: Enterprise GPU Scaling
    enterprise_gpu_reserved_count: int = 0
    enterprise_gpu_instance_type: str = "p5.48xlarge"
    enterprise_storage_class: str = "INTELLIGENT_TIERING"

    # ── derived URLs ──────────────────────────────────────────────────

    @property
    def database_url(self) -> str:
        """Async (asyncpg) database URL.

        If pgBouncer is enabled, routes through the connection pooler
        for improved performance at scale (100+ concurrent users).
        """
        if self.pgbouncer_enabled:
            return (
                f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
                f"@{self.pgbouncer_host}:{self.pgbouncer_port}/{self.postgres_db}"
            )
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def sync_database_url(self) -> str:
        """Synchronous (psycopg2) database URL for Alembic migrations."""
        return (
            f"postgresql://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def redis_url(self) -> str:
        """Redis connection string."""
        if self.redis_password:
            return f"redis://:{self.redis_password}@{self.redis_host}:{self.redis_port}"
        return f"redis://{self.redis_host}:{self.redis_port}"

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "extra": "ignore",
    }
