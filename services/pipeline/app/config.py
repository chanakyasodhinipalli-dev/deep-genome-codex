"""Pipeline service configuration."""

from services.core.config import BaseServiceSettings


class PipelineSettings(BaseServiceSettings):
    """Settings specific to the Nextflow pipeline service."""

    service_name: str = "pipeline"
    service_port: int = 8014

    # Nextflow
    nextflow_binary: str = "nextflow"
    nextflow_work_dir: str = "/tmp/nextflow-work"
    nextflow_output_dir: str = "/tmp/nextflow-output"
    nextflow_max_concurrent_runs: int = 10
    nextflow_default_revision: str = "main"

    # Nextflow Tower / Seqera Platform
    nf_tower_api_url: str = ""
    nf_tower_access_token: str = ""
    nf_tower_workspace_id: str = ""

    # S3 storage for pipeline outputs
    pipeline_output_prefix: str = "pipelines/outputs"
    pipeline_log_prefix: str = "pipelines/logs"

    # Default nf-core pipelines
    default_pipelines: list[dict] = [
        {
            "name": "nf-core/rnaseq",
            "url": "https://github.com/nf-core/rnaseq",
            "description": "RNA sequencing analysis pipeline",
            "type": "nf-core",
        },
        {
            "name": "nf-core/sarek",
            "url": "https://github.com/nf-core/sarek",
            "description": "Germline and somatic variant calling pipeline",
            "type": "nf-core",
        },
        {
            "name": "nf-core/chipseq",
            "url": "https://github.com/nf-core/chipseq",
            "description": "ChIP-seq peak calling and analysis pipeline",
            "type": "nf-core",
        },
        {
            "name": "nf-core/atacseq",
            "url": "https://github.com/nf-core/atacseq",
            "description": "ATAC-seq peak calling and analysis pipeline",
            "type": "nf-core",
        },
        {
            "name": "nf-core/viralrecon",
            "url": "https://github.com/nf-core/viralrecon",
            "description": "Viral genome reconstruction and analysis",
            "type": "nf-core",
        },
    ]


settings = PipelineSettings()
