"""Dataset service configuration."""

from services.core.config import BaseServiceSettings


class DatasetSettings(BaseServiceSettings):
    """Settings specific to the dataset service."""

    service_name: str = "dataset"
    service_port: int = 8008

    # S3 storage
    upload_expiry_seconds: int = 3600
    max_upload_size_bytes: int = 10 * 1024 * 1024 * 1024  # 10 GB

    # Supported file formats
    supported_formats: list[str] = [
        "fasta", "fa", "fna", "faa",
        "fastq", "fq",
        "vcf", "bcf",
        "bam", "sam", "cram",
        "bed", "gff", "gff3", "gtf",
        "csv", "tsv", "xlsx",
        "pdb", "cif", "mmcif",
        "sdf", "mol2",
        "json", "jsonl",
    ]

    # Celery processing queue
    celery_processing_queue: str = "dataset_processing"

    # Embedding generation
    auto_embed: bool = True
    embedding_batch_size: int = 32


settings = DatasetSettings()
