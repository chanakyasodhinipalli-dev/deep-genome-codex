"""Report service configuration."""

from services.core.config import BaseServiceSettings


class ReportSettings(BaseServiceSettings):
    """Settings specific to the report service."""

    service_name: str = "report"
    service_port: int = 8009

    # S3 storage for generated reports
    report_storage_prefix: str = "reports"
    report_download_expiry_seconds: int = 3600

    # Supported export formats
    supported_formats: list[str] = ["pdf", "docx", "md", "html"]
    default_format: str = "pdf"

    # Claude for report synthesis
    report_max_tokens: int = 8192
    report_system_prompt: str = (
        "You are a scientific report writer for a bioinformatics research platform. "
        "Generate publication-quality reports from research workflow results. "
        "Include proper citations, figures descriptions, and statistical summaries. "
        "Use clear scientific language appropriate for the target audience."
    )

    # Templates
    templates_path: str = "/app/templates"
    default_template: str = "standard"

    # Agent orchestrator
    agent_orchestrator_url: str = "http://localhost:8006"


settings = ReportSettings()
