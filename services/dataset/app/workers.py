"""Celery workers for dataset processing, BLAST search, and structure prediction.

This module defines the Celery application and asynchronous tasks that handle:
- Dataset ingestion (FASTA/VCF parsing, embedding generation, indexing)
- BLAST sequence search via the MCP server
- Structure prediction via Triton Inference Server
"""

from __future__ import annotations

import hashlib
import io
import json
import logging
import struct
import tempfile
import uuid
from datetime import UTC, datetime
from typing import Any

import boto3
import httpx
import redis
from celery import Celery
from elasticsearch import Elasticsearch
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams
from sqlalchemy import create_engine, update
from sqlalchemy.orm import Session, sessionmaker

from bio_utils.file_formats import detect_file_format
from bio_utils.sequence import FastaRecord, detect_sequence_type, parse_fasta

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Environment-driven configuration
# ---------------------------------------------------------------------------

import os

CELERY_BROKER_URL = os.environ.get("CELERY_BROKER_URL", "redis://localhost:6379/0")
CELERY_RESULT_BACKEND = os.environ.get("CELERY_RESULT_BACKEND", "redis://localhost:6379/1")

# PostgreSQL (sync driver for Celery workers)
POSTGRES_HOST = os.environ.get("POSTGRES_HOST", "localhost")
POSTGRES_PORT = os.environ.get("POSTGRES_PORT", "5432")
POSTGRES_USER = os.environ.get("POSTGRES_USER", "deepgenome")
POSTGRES_PASSWORD = os.environ.get("POSTGRES_PASSWORD", "deepgenome_dev")
POSTGRES_DB = os.environ.get("POSTGRES_DB", "deepgenome")
DATABASE_URL = (
    f"postgresql://{POSTGRES_USER}:{POSTGRES_PASSWORD}"
    f"@{POSTGRES_HOST}:{POSTGRES_PORT}/{POSTGRES_DB}"
)

# S3 / MinIO
S3_ENDPOINT = os.environ.get("S3_ENDPOINT", "http://localhost:9000")
S3_ACCESS_KEY = os.environ.get("S3_ACCESS_KEY", "minioadmin")
S3_SECRET_KEY = os.environ.get("S3_SECRET_KEY", "minioadmin")
S3_REGION = os.environ.get("S3_REGION", "us-east-1")

# Qdrant
QDRANT_HOST = os.environ.get("QDRANT_HOST", "localhost")
QDRANT_PORT = int(os.environ.get("QDRANT_PORT", "6333"))
QDRANT_API_KEY = os.environ.get("QDRANT_API_KEY", "") or None

# Elasticsearch
ES_HOST = os.environ.get("ELASTICSEARCH_HOST", "localhost")
ES_PORT = int(os.environ.get("ELASTICSEARCH_PORT", "9200"))
ES_PASSWORD = os.environ.get("ELASTICSEARCH_PASSWORD", "elastic_dev")

# Redis (for pub/sub progress events)
REDIS_HOST = os.environ.get("REDIS_HOST", "localhost")
REDIS_PORT = int(os.environ.get("REDIS_PORT", "6379"))
REDIS_PASSWORD = os.environ.get("REDIS_PASSWORD", "") or None

# Triton Inference Server
TRITON_HOST = os.environ.get("TRITON_HOST", "localhost")
TRITON_HTTP_PORT = int(os.environ.get("TRITON_HTTP_PORT", "8000"))

# Embedding dimensions
PROTEIN_EMBEDDING_DIM = int(os.environ.get("PROTEIN_EMBEDDING_DIM", "1280"))
DNA_EMBEDDING_DIM = int(os.environ.get("DNA_EMBEDDING_DIM", "768"))

# BLAST MCP server
BLAST_MCP_URL = os.environ.get("BLAST_MCP_URL", "http://localhost:8020")

# ---------------------------------------------------------------------------
# Celery application
# ---------------------------------------------------------------------------

app = Celery("dataset_tasks", broker=CELERY_BROKER_URL, backend=CELERY_RESULT_BACKEND)

app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_routes={
        "dataset.process": {"queue": "dataset_processing"},
        "blast.run_search": {"queue": "blast_jobs"},
        "structure.predict": {"queue": "structure_jobs"},
    },
)

# ---------------------------------------------------------------------------
# Shared helpers (lazy singletons per worker process)
# ---------------------------------------------------------------------------

_db_engine = None
_db_session_factory = None


def _get_db_session() -> Session:
    """Return a synchronous SQLAlchemy session for use inside Celery tasks."""
    global _db_engine, _db_session_factory
    if _db_engine is None:
        _db_engine = create_engine(DATABASE_URL, pool_size=5, max_overflow=10, pool_pre_ping=True)
        _db_session_factory = sessionmaker(bind=_db_engine, expire_on_commit=False)
    return _db_session_factory()


def _get_s3_client() -> Any:
    """Return a boto3 S3 client."""
    return boto3.client(
        "s3",
        endpoint_url=S3_ENDPOINT,
        aws_access_key_id=S3_ACCESS_KEY,
        aws_secret_access_key=S3_SECRET_KEY,
        region_name=S3_REGION,
    )


def _get_qdrant() -> QdrantClient:
    """Return a synchronous Qdrant client."""
    return QdrantClient(host=QDRANT_HOST, port=QDRANT_PORT, api_key=QDRANT_API_KEY)


def _get_elasticsearch() -> Elasticsearch:
    """Return an Elasticsearch client."""
    return Elasticsearch(
        [{"host": ES_HOST, "port": ES_PORT, "scheme": "http"}],
        basic_auth=("elastic", ES_PASSWORD) if ES_PASSWORD else None,
    )


def _get_redis() -> redis.Redis:
    """Return a Redis client for pub/sub."""
    return redis.Redis(host=REDIS_HOST, port=REDIS_PORT, password=REDIS_PASSWORD, decode_responses=True)


def _publish_progress(dataset_id: str, stage: str, progress: float, detail: str = "") -> None:
    """Publish a processing progress event to Redis pub/sub."""
    r = _get_redis()
    event = json.dumps({
        "dataset_id": dataset_id,
        "stage": stage,
        "progress_percent": round(progress, 2),
        "detail": detail,
        "timestamp": datetime.now(UTC).isoformat(),
    })
    r.publish(f"dataset:progress:{dataset_id}", event)
    r.close()


def _update_dataset_status(
    dataset_id: str,
    *,
    status: str | None = None,
    progress: float | None = None,
    error: str | None = None,
    record_count: int | None = None,
    records_processed: int | None = None,
    embeddings_generated: int | None = None,
    processing_started_at: datetime | None = None,
    processing_completed_at: datetime | None = None,
) -> None:
    """Update dataset fields in PostgreSQL."""
    from .service import DatasetModel

    values: dict[str, Any] = {"updated_at": datetime.now(UTC)}
    if status is not None:
        values["processing_status"] = status
    if progress is not None:
        values["processing_progress"] = progress
    if error is not None:
        values["processing_error"] = error
    if record_count is not None:
        values["record_count"] = record_count
    if records_processed is not None:
        values["records_processed"] = records_processed
    if embeddings_generated is not None:
        values["embeddings_generated"] = embeddings_generated
    if processing_started_at is not None:
        values["processing_started_at"] = processing_started_at
    if processing_completed_at is not None:
        values["processing_completed_at"] = processing_completed_at

    session = _get_db_session()
    try:
        session.execute(
            update(DatasetModel).where(DatasetModel.id == uuid.UUID(dataset_id)).values(**values)
        )
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


# ---------------------------------------------------------------------------
# Embedding computation
# ---------------------------------------------------------------------------

def _compute_embedding_via_triton(sequence: str, seq_type: str) -> list[float] | None:
    """Attempt to compute an embedding vector via the Triton Inference Server.

    Returns None if Triton is unavailable or the request fails.
    """
    if seq_type == "protein":
        model_name = "esm2_t33_650M_UR50D"
        dim = PROTEIN_EMBEDDING_DIM
        # ESM-2 tokenization: each amino acid is a token, with CLS/EOS wrappers
        tokens = [0] + [ord(c) - 64 for c in sequence.upper() if c.isalpha()] + [2]
    else:
        model_name = "dnabert2"
        dim = DNA_EMBEDDING_DIM
        # DNABERT-2 tokenization: overlapping 6-mers
        upper_seq = sequence.upper()
        kmers: list[str] = []
        k = 6
        for i in range(len(upper_seq) - k + 1):
            kmers.append(upper_seq[i : i + k])
        # Map k-mers to integer tokens using a simple hash
        tokens = [hash(kmer) % 30000 + 1 for kmer in kmers] if kmers else [1]

    triton_url = f"http://{TRITON_HOST}:{TRITON_HTTP_PORT}/v2/models/{model_name}/infer"

    payload = {
        "inputs": [
            {
                "name": "input_ids",
                "shape": [1, len(tokens)],
                "datatype": "INT64",
                "data": [tokens],
            }
        ],
        "outputs": [
            {
                "name": "embeddings",
                "parameters": {"binary_data": False},
            }
        ],
    }

    try:
        with httpx.Client(timeout=60.0) as client:
            response = client.post(triton_url, json=payload)
            response.raise_for_status()
            result = response.json()

        # Extract embedding from Triton response
        outputs = result.get("outputs", [])
        for output in outputs:
            if output.get("name") == "embeddings":
                raw_data = output.get("data", [])
                # Triton returns a flat array; take the mean pooling result
                # The shape is typically [1, seq_len, dim] or [1, dim]
                shape = output.get("shape", [])
                if len(shape) == 3:
                    # Mean pool over sequence length
                    seq_len = shape[1]
                    embedding_dim = shape[2]
                    embedding = [0.0] * embedding_dim
                    for i in range(seq_len):
                        for j in range(embedding_dim):
                            embedding[j] += raw_data[i * embedding_dim + j]
                    embedding = [v / seq_len for v in embedding]
                elif len(shape) == 2:
                    embedding = raw_data[: shape[1]]
                else:
                    embedding = raw_data[:dim]

                # L2 normalize
                norm = sum(v * v for v in embedding) ** 0.5
                if norm > 0:
                    embedding = [v / norm for v in embedding]
                return embedding

        return None
    except (httpx.HTTPError, httpx.TimeoutException, KeyError, IndexError, ValueError) as exc:
        logger.warning("Triton embedding request failed for model %s: %s", model_name, exc)
        return None


def _compute_embedding_fallback(sequence: str, dim: int) -> list[float]:
    """Compute a deterministic, normalized embedding vector using SHA-512.

    This fallback produces well-distributed unit vectors by chaining SHA-512
    digests seeded from the input sequence. The result is deterministic for
    the same sequence and embedding dimension.
    """
    # Generate enough pseudo-random bytes to fill the embedding dimension
    # Each SHA-512 produces 64 bytes = 16 float32 values
    floats_per_hash = 16
    num_hashes = (dim // floats_per_hash) + 1

    raw_bytes = b""
    for i in range(num_hashes):
        hash_input = f"{sequence}:{i}".encode("utf-8")
        raw_bytes += hashlib.sha512(hash_input).digest()

    # Unpack as float32 values and take the first `dim`
    num_floats = len(raw_bytes) // 4
    all_values = struct.unpack(f"<{num_floats}f", raw_bytes[: num_floats * 4])
    values = list(all_values[:dim])

    # Replace any NaN or Inf values from random bit patterns
    for i in range(len(values)):
        v = values[i]
        if v != v or v == float("inf") or v == float("-inf"):
            # Use a deterministic replacement based on position
            replacement_hash = hashlib.sha512(f"{sequence}:replace:{i}".encode("utf-8")).digest()
            replacement_val = struct.unpack("<f", replacement_hash[:4])[0]
            # If still bad, use a small deterministic value
            if replacement_val != replacement_val or replacement_val == float("inf") or replacement_val == float("-inf"):
                replacement_val = (i % 100) / 100.0 - 0.5
            values[i] = replacement_val

    # L2 normalize to unit vector
    norm = sum(v * v for v in values) ** 0.5
    if norm == 0:
        # Extremely unlikely; provide a uniform unit vector
        val = 1.0 / (dim ** 0.5)
        return [val] * dim
    return [v / norm for v in values]


def _compute_embedding(sequence: str, seq_type: str) -> list[float]:
    """Compute embedding for a sequence, with Triton as primary and hash fallback."""
    dim = PROTEIN_EMBEDDING_DIM if seq_type == "protein" else DNA_EMBEDDING_DIM

    # Try Triton first
    embedding = _compute_embedding_via_triton(sequence, seq_type)
    if embedding is not None:
        return embedding

    # Fall back to deterministic SHA-512-based embedding
    logger.info("Using fallback embedding for %s sequence (length=%d)", seq_type, len(sequence))
    return _compute_embedding_fallback(sequence, dim)


# ---------------------------------------------------------------------------
# Qdrant collection management
# ---------------------------------------------------------------------------

def _ensure_qdrant_collection(qdrant: QdrantClient, collection_name: str, dim: int) -> None:
    """Create the Qdrant collection if it does not exist."""
    collections = [c.name for c in qdrant.get_collections().collections]
    if collection_name not in collections:
        qdrant.create_collection(
            collection_name=collection_name,
            vectors_config=VectorParams(size=dim, distance=Distance.COSINE),
        )
        logger.info("Created Qdrant collection %s (dim=%d)", collection_name, dim)


# ---------------------------------------------------------------------------
# Elasticsearch index management
# ---------------------------------------------------------------------------

ES_INDEX_DATASETS = "dgr_dataset_records"

_ES_DATASET_MAPPING = {
    "mappings": {
        "properties": {
            "dataset_id": {"type": "keyword"},
            "org_id": {"type": "keyword"},
            "record_id": {"type": "keyword"},
            "accession": {"type": "keyword", "copy_to": "all_text"},
            "description": {"type": "text", "analyzer": "standard", "copy_to": "all_text"},
            "organism": {"type": "keyword", "copy_to": "all_text"},
            "sequence_type": {"type": "keyword"},
            "sequence_length": {"type": "integer"},
            "format": {"type": "keyword"},
            "all_text": {"type": "text", "analyzer": "standard"},
            # VCF-specific fields
            "chrom": {"type": "keyword"},
            "pos": {"type": "integer"},
            "ref": {"type": "keyword"},
            "alt": {"type": "keyword"},
            "qual": {"type": "float"},
            "filter_status": {"type": "keyword"},
            "info": {"type": "text"},
            "gene": {"type": "keyword"},
            "created_at": {"type": "date"},
        }
    },
    "settings": {
        "number_of_shards": 1,
        "number_of_replicas": 0,
    },
}


def _ensure_es_index(es: Elasticsearch) -> None:
    """Create the Elasticsearch index if it does not exist."""
    if not es.indices.exists(index=ES_INDEX_DATASETS):
        es.indices.create(index=ES_INDEX_DATASETS, body=_ES_DATASET_MAPPING)
        logger.info("Created Elasticsearch index %s", ES_INDEX_DATASETS)


# ---------------------------------------------------------------------------
# VCF parsing
# ---------------------------------------------------------------------------

def _parse_vcf(content: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Parse VCF content into header metadata and variant records.

    Returns:
        A tuple of (header_info, variants) where header_info contains
        file format metadata and variants is a list of parsed variant dicts.
    """
    header_info: dict[str, Any] = {
        "meta_lines": [],
        "sample_names": [],
        "fileformat": "",
    }
    variants: list[dict[str, Any]] = []
    column_names: list[str] = []

    for line in content.splitlines():
        stripped = line.strip()
        if not stripped:
            continue

        if stripped.startswith("##"):
            header_info["meta_lines"].append(stripped)
            if stripped.startswith("##fileformat="):
                header_info["fileformat"] = stripped.split("=", 1)[1]
            continue

        if stripped.startswith("#CHROM"):
            columns = stripped.split("\t")
            column_names = columns
            # Sample names are columns after FORMAT (index 8)
            if len(columns) > 9:
                header_info["sample_names"] = columns[9:]
            continue

        # Data line
        fields = stripped.split("\t")
        if len(fields) < 8:
            continue

        variant: dict[str, Any] = {
            "chrom": fields[0],
            "pos": int(fields[1]) if fields[1].isdigit() else 0,
            "id": fields[2] if fields[2] != "." else None,
            "ref": fields[3],
            "alt": fields[4],
            "qual": float(fields[5]) if fields[5] != "." else None,
            "filter": fields[6] if fields[6] != "." else None,
            "info": fields[7] if fields[7] != "." else None,
        }

        # Parse INFO field for common annotations
        if variant["info"]:
            info_dict: dict[str, str] = {}
            for item in variant["info"].split(";"):
                if "=" in item:
                    k, v = item.split("=", 1)
                    info_dict[k] = v
                else:
                    info_dict[item] = "true"
            variant["info_parsed"] = info_dict
            # Extract gene name if present
            variant["gene"] = info_dict.get("GENE", info_dict.get("gene", info_dict.get("ANN", "")))

        # Include genotype data if present
        if len(fields) > 9:
            format_field = fields[8] if len(fields) > 8 else ""
            variant["format"] = format_field
            variant["samples"] = fields[9:]

        variants.append(variant)

    return header_info, variants


# ---------------------------------------------------------------------------
# Task: process_dataset
# ---------------------------------------------------------------------------

@app.task(name="dataset.process", bind=True, max_retries=3, default_retry_delay=60)
def process_dataset(
    self: Any,
    dataset_id: str,
    *,
    s3_key: str,
    format: str,
    s3_bucket: str,
    auto_embed: bool = True,
    embedding_batch_size: int = 32,
) -> dict[str, Any]:
    """Process an uploaded dataset: parse, embed, and index.

    This task downloads the file from S3, detects its format, parses
    the contents, generates embeddings (for FASTA), and indexes
    metadata in Elasticsearch. Progress is published to Redis pub/sub.
    """
    started_at = datetime.now(UTC)

    try:
        # Mark as processing
        _update_dataset_status(
            dataset_id,
            status="validating",
            progress=0.0,
            processing_started_at=started_at,
        )
        _publish_progress(dataset_id, "validating", 0.0, "Downloading file from S3")

        # 1. Download file from S3
        s3 = _get_s3_client()
        response = s3.get_object(Bucket=s3_bucket, Key=s3_key)
        raw_bytes: bytes = response["Body"].read()

        # 2. Detect format
        filename = s3_key.rsplit("/", 1)[-1] if "/" in s3_key else s3_key
        detected_format = detect_file_format(filename, content_peek=raw_bytes[:512])
        # Use provided format as hint; fall back to detected
        effective_format = format if format != "other" else detected_format

        _update_dataset_status(dataset_id, status="parsing", progress=5.0)
        _publish_progress(dataset_id, "parsing", 5.0, f"Detected format: {effective_format}")

        # 3. Route to format-specific handler
        if effective_format == "fasta":
            result = _process_fasta(
                dataset_id=dataset_id,
                raw_bytes=raw_bytes,
                auto_embed=auto_embed,
                embedding_batch_size=embedding_batch_size,
            )
        elif effective_format == "vcf":
            result = _process_vcf(
                dataset_id=dataset_id,
                raw_bytes=raw_bytes,
            )
        else:
            # For unsupported formats, just record metadata
            result = _process_generic(
                dataset_id=dataset_id,
                raw_bytes=raw_bytes,
                effective_format=effective_format,
            )

        # 4. Mark as completed
        completed_at = datetime.now(UTC)
        _update_dataset_status(
            dataset_id,
            status="completed",
            progress=100.0,
            processing_completed_at=completed_at,
            record_count=result.get("record_count", 0),
            records_processed=result.get("records_processed", 0),
            embeddings_generated=result.get("embeddings_generated", 0),
        )
        _publish_progress(dataset_id, "completed", 100.0, "Processing complete")

        return {
            "dataset_id": dataset_id,
            "status": "completed",
            "format": effective_format,
            **result,
        }

    except Exception as exc:
        logger.exception("Dataset processing failed for %s", dataset_id)
        error_msg = f"{type(exc).__name__}: {exc}"
        _update_dataset_status(
            dataset_id,
            status="failed",
            error=error_msg,
            processing_completed_at=datetime.now(UTC),
        )
        _publish_progress(dataset_id, "failed", 0.0, error_msg)
        raise self.retry(exc=exc) if self.request.retries < self.max_retries else exc


def _process_fasta(
    *,
    dataset_id: str,
    raw_bytes: bytes,
    auto_embed: bool,
    embedding_batch_size: int,
) -> dict[str, Any]:
    """Parse FASTA file, generate embeddings, and index records."""
    content = raw_bytes.decode("utf-8", errors="replace")
    records = parse_fasta(content)
    total = len(records)

    _update_dataset_status(dataset_id, record_count=total, progress=10.0)
    _publish_progress(dataset_id, "parsing", 10.0, f"Parsed {total} FASTA records")

    # Retrieve org_id from the dataset record
    org_id = _get_dataset_org_id(dataset_id)

    qdrant = _get_qdrant()
    es = _get_elasticsearch()
    _ensure_es_index(es)

    records_processed = 0
    embeddings_generated = 0

    # Process in batches
    for batch_start in range(0, total, embedding_batch_size):
        batch_end = min(batch_start + embedding_batch_size, total)
        batch = records[batch_start:batch_end]
        points: list[PointStruct] = []

        for record in batch:
            seq_type = detect_sequence_type(record.sequence)
            record_uuid = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{dataset_id}:{record.id}"))

            # Parse organism from description (common FASTA formats)
            organism = _extract_organism(record.description)

            # Index in Elasticsearch for BM25 search
            es_doc = {
                "dataset_id": dataset_id,
                "org_id": org_id,
                "record_id": record_uuid,
                "accession": record.id,
                "description": record.description,
                "organism": organism,
                "sequence_type": seq_type,
                "sequence_length": len(record.sequence),
                "format": "fasta",
                "created_at": datetime.now(UTC).isoformat(),
            }
            es.index(index=ES_INDEX_DATASETS, id=record_uuid, document=es_doc)

            # Generate embedding if auto-embedding is enabled
            if auto_embed and seq_type in ("protein", "dna"):
                collection = "protein_embeddings" if seq_type == "protein" else "dna_embeddings"
                dim = PROTEIN_EMBEDDING_DIM if seq_type == "protein" else DNA_EMBEDDING_DIM
                _ensure_qdrant_collection(qdrant, collection, dim)

                embedding = _compute_embedding(record.sequence, seq_type)

                payload = {
                    "org_id": org_id,
                    "dataset_id": dataset_id,
                    "accession": record.id,
                    "organism": organism,
                    "sequence_length": len(record.sequence),
                    "description": record.description,
                    "sequence_type": seq_type,
                }

                points.append(PointStruct(id=record_uuid, vector=embedding, payload=payload))
                embeddings_generated += 1

            records_processed += 1

        # Upsert batch of points to Qdrant
        if points:
            # Group by collection (protein vs DNA)
            protein_points = [p for p in points if p.payload.get("sequence_type") == "protein"]
            dna_points = [p for p in points if p.payload.get("sequence_type") == "dna"]
            if protein_points:
                qdrant.upsert(collection_name="protein_embeddings", points=protein_points)
            if dna_points:
                qdrant.upsert(collection_name="dna_embeddings", points=dna_points)

        # Update progress
        progress = 10.0 + (batch_end / total) * 85.0
        _update_dataset_status(
            dataset_id,
            progress=progress,
            status="embedding" if auto_embed else "indexing",
            records_processed=records_processed,
            embeddings_generated=embeddings_generated,
        )
        _publish_progress(
            dataset_id,
            "embedding" if auto_embed else "indexing",
            progress,
            f"Processed {records_processed}/{total} records",
        )

    return {
        "record_count": total,
        "records_processed": records_processed,
        "embeddings_generated": embeddings_generated,
    }


def _process_vcf(
    *,
    dataset_id: str,
    raw_bytes: bytes,
) -> dict[str, Any]:
    """Parse VCF file, store variants in PostgreSQL, and index in Elasticsearch."""
    content = raw_bytes.decode("utf-8", errors="replace")
    header_info, variants = _parse_vcf(content)
    total = len(variants)

    org_id = _get_dataset_org_id(dataset_id)

    _update_dataset_status(dataset_id, record_count=total, progress=10.0, status="parsing")
    _publish_progress(dataset_id, "parsing", 10.0, f"Parsed {total} VCF variants")

    # Store variant records in PostgreSQL via raw SQL
    session = _get_db_session()
    es = _get_elasticsearch()
    _ensure_es_index(es)

    records_processed = 0

    try:
        for i, variant in enumerate(variants):
            record_uuid = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{dataset_id}:vcf:{variant['chrom']}:{variant['pos']}:{variant['ref']}:{variant['alt']}"))

            # Insert into dataset_records table
            session.execute(
                _INSERT_VARIANT_SQL,
                {
                    "id": record_uuid,
                    "dataset_id": dataset_id,
                    "org_id": org_id,
                    "record_type": "variant",
                    "chrom": variant["chrom"],
                    "pos": variant["pos"],
                    "ref": variant["ref"],
                    "alt": variant["alt"],
                    "qual": variant.get("qual"),
                    "filter_status": variant.get("filter"),
                    "info": variant.get("info"),
                    "gene": variant.get("gene", ""),
                    "metadata_json": json.dumps({
                        "info_parsed": variant.get("info_parsed", {}),
                        "vcf_id": variant.get("id"),
                    }),
                },
            )

            # Index in Elasticsearch for BM25 search
            es_doc = {
                "dataset_id": dataset_id,
                "org_id": org_id,
                "record_id": record_uuid,
                "accession": variant.get("id", ""),
                "chrom": variant["chrom"],
                "pos": variant["pos"],
                "ref": variant["ref"],
                "alt": variant["alt"],
                "qual": variant.get("qual"),
                "filter_status": variant.get("filter"),
                "info": variant.get("info", ""),
                "gene": variant.get("gene", ""),
                "format": "vcf",
                "created_at": datetime.now(UTC).isoformat(),
            }
            es.index(index=ES_INDEX_DATASETS, id=record_uuid, document=es_doc)

            records_processed += 1

            # Update progress every 100 variants
            if records_processed % 100 == 0 or records_processed == total:
                progress = 10.0 + (records_processed / total) * 85.0
                _update_dataset_status(
                    dataset_id,
                    progress=progress,
                    status="indexing",
                    records_processed=records_processed,
                )
                _publish_progress(
                    dataset_id,
                    "indexing",
                    progress,
                    f"Indexed {records_processed}/{total} variants",
                )

        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()

    return {
        "record_count": total,
        "records_processed": records_processed,
        "embeddings_generated": 0,
        "header_info": {
            "fileformat": header_info.get("fileformat", ""),
            "sample_count": len(header_info.get("sample_names", [])),
            "meta_line_count": len(header_info.get("meta_lines", [])),
        },
    }


def _process_generic(
    *,
    dataset_id: str,
    raw_bytes: bytes,
    effective_format: str,
) -> dict[str, Any]:
    """Process a generic/unsupported format by recording basic metadata."""
    _update_dataset_status(dataset_id, status="indexing", progress=50.0)
    _publish_progress(dataset_id, "indexing", 50.0, f"Recording metadata for {effective_format} file")

    es = _get_elasticsearch()
    _ensure_es_index(es)
    org_id = _get_dataset_org_id(dataset_id)

    record_uuid = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{dataset_id}:file"))
    es_doc = {
        "dataset_id": dataset_id,
        "org_id": org_id,
        "record_id": record_uuid,
        "format": effective_format,
        "description": f"File in {effective_format} format ({len(raw_bytes)} bytes)",
        "created_at": datetime.now(UTC).isoformat(),
    }
    es.index(index=ES_INDEX_DATASETS, id=record_uuid, document=es_doc)

    return {
        "record_count": 1,
        "records_processed": 1,
        "embeddings_generated": 0,
    }


# ---------------------------------------------------------------------------
# Helper: extract org_id from dataset record
# ---------------------------------------------------------------------------

def _get_dataset_org_id(dataset_id: str) -> str:
    """Fetch the org_id for a dataset from PostgreSQL."""
    from .service import DatasetModel
    from sqlalchemy import select

    session = _get_db_session()
    try:
        result = session.execute(
            select(DatasetModel.org_id).where(DatasetModel.id == uuid.UUID(dataset_id))
        )
        row = result.scalar_one()
        return str(row)
    finally:
        session.close()


def _extract_organism(description: str) -> str:
    """Extract organism name from a FASTA description line.

    Handles common patterns like:
    - OS=Homo sapiens (UniProt)
    - [Homo sapiens] (NCBI)
    """
    if not description:
        return ""

    # UniProt style: OS=Homo sapiens
    if "OS=" in description:
        start = description.index("OS=") + 3
        # OS field ends at the next two-letter tag (e.g., OX=, GN=, PE=)
        end = len(description)
        for tag in (" OX=", " GN=", " PE=", " SV="):
            idx = description.find(tag, start)
            if idx != -1 and idx < end:
                end = idx
        return description[start:end].strip()

    # NCBI style: [Organism name]
    if "[" in description and "]" in description:
        start = description.rindex("[") + 1
        end = description.rindex("]")
        if start < end:
            return description[start:end].strip()

    return ""


# ---------------------------------------------------------------------------
# SQL for VCF variant insertion
# ---------------------------------------------------------------------------

from sqlalchemy import text

_INSERT_VARIANT_SQL = text("""
    INSERT INTO dataset_records (id, dataset_id, org_id, record_type, chrom, pos, ref, alt, qual, filter_status, info, gene, metadata_json)
    VALUES (:id, :dataset_id, :org_id, :record_type, :chrom, :pos, :ref, :alt, :qual, :filter_status, :info, :gene, CAST(:metadata_json AS jsonb))
    ON CONFLICT (id) DO UPDATE SET
        chrom = EXCLUDED.chrom,
        pos = EXCLUDED.pos,
        ref = EXCLUDED.ref,
        alt = EXCLUDED.alt,
        qual = EXCLUDED.qual,
        filter_status = EXCLUDED.filter_status,
        info = EXCLUDED.info,
        gene = EXCLUDED.gene,
        metadata_json = EXCLUDED.metadata_json
""")


# ---------------------------------------------------------------------------
# Task: blast.run_search
# ---------------------------------------------------------------------------

@app.task(name="blast.run_search", bind=True, max_retries=2, default_retry_delay=30)
def blast_run_search(
    self: Any,
    job_id: str,
    *,
    sequence: str,
    program: str = "blastp",
    database: str = "nr",
    evalue: float = 0.001,
    max_results: int = 50,
    word_size: int | None = None,
    matrix: str | None = None,
) -> dict[str, Any]:
    """Execute a BLAST search via the BLAST MCP server.

    Sends the request to the MCP server at POST /tools/blast_search and
    parses the structured result.
    """
    submitted_at = datetime.now(UTC).isoformat()

    mcp_payload = {
        "sequence": sequence,
        "program": program,
        "database": database,
        "evalue": evalue,
        "max_results": max_results,
    }
    if word_size is not None:
        mcp_payload["word_size"] = word_size
    if matrix is not None:
        mcp_payload["matrix"] = matrix

    try:
        with httpx.Client(timeout=300.0) as client:
            response = client.post(
                f"{BLAST_MCP_URL}/tools/blast_search",
                json=mcp_payload,
            )
            response.raise_for_status()
            mcp_result = response.json()

    except (httpx.HTTPError, httpx.TimeoutException) as exc:
        logger.exception("BLAST MCP call failed for job %s", job_id)
        raise self.retry(exc=exc)

    # Parse MCP response into structured alignments
    alignments: list[dict[str, Any]] = []

    raw_hits = mcp_result.get("hits", mcp_result.get("alignments", []))
    for hit in raw_hits:
        alignment = {
            "subject_id": hit.get("subject_id", hit.get("accession", "")),
            "subject_title": hit.get("subject_title", hit.get("title", hit.get("description", ""))),
            "score": hit.get("bit_score", hit.get("score", 0.0)),
            "bit_score": hit.get("bit_score", 0.0),
            "evalue": hit.get("evalue", hit.get("e_value", 0.0)),
            "identity_percent": hit.get("identity_percent", hit.get("identity", 0.0)),
            "query_start": hit.get("query_start", hit.get("q_start", 0)),
            "query_end": hit.get("query_end", hit.get("q_end", 0)),
            "subject_start": hit.get("subject_start", hit.get("s_start", 0)),
            "subject_end": hit.get("subject_end", hit.get("s_end", 0)),
            "alignment_length": hit.get("alignment_length", hit.get("align_len", 0)),
            "gaps": hit.get("gaps", 0),
            "query_sequence": hit.get("query_sequence", hit.get("qseq", "")),
            "subject_sequence": hit.get("subject_sequence", hit.get("sseq", "")),
            "midline": hit.get("midline", ""),
        }
        alignments.append(alignment)

    return {
        "job_id": job_id,
        "program": program,
        "database": database,
        "submitted_at": submitted_at,
        "query_length": len(sequence),
        "total_hits": len(alignments),
        "alignments": alignments,
        "search_stats": mcp_result.get("stats", {}),
    }


# ---------------------------------------------------------------------------
# Task: structure.predict
# ---------------------------------------------------------------------------

@app.task(name="structure.predict", bind=True, max_retries=2, default_retry_delay=60)
def structure_predict(
    self: Any,
    job_id: str,
    *,
    sequences: list[str],
    model: str = "esmfold",
    ligands: list[str] | None = None,
    num_models: int = 1,
    relax: bool = False,
    project_id: str = "",
    triton_url: str | None = None,
    s3_bucket: str | None = None,
    s3_prefix: str | None = None,
) -> dict[str, Any]:
    """Predict protein structure via Triton Inference Server (ESMFold).

    Steps:
    1. Call Triton inference server with the protein sequence(s)
    2. Parse PDB output from the model
    3. Upload PDB file(s) to S3
    4. Return result dict with model quality metrics
    """
    effective_triton_url = triton_url or f"http://{TRITON_HOST}:{TRITON_HTTP_PORT}"
    effective_s3_bucket = s3_bucket or os.environ.get("S3_BUCKET_MODELS", "dgr-models-dev")
    effective_s3_prefix = s3_prefix or f"structures/{project_id}/{job_id}"

    results: list[dict[str, Any]] = []

    for seq_idx, sequence in enumerate(sequences):
        # Prepare Triton request for ESMFold
        model_name = _triton_model_name(model)
        infer_url = f"{effective_triton_url}/v2/models/{model_name}/infer"

        # Tokenize: ESMFold accepts raw amino acid tokens
        tokens = [0] + [ord(c) - 64 for c in sequence.upper() if c.isalpha()] + [2]

        triton_payload = {
            "inputs": [
                {
                    "name": "input_ids",
                    "shape": [1, len(tokens)],
                    "datatype": "INT64",
                    "data": [tokens],
                }
            ],
            "outputs": [
                {"name": "pdb_output", "parameters": {"binary_data": False}},
                {"name": "plddt_scores", "parameters": {"binary_data": False}},
                {"name": "ptm_score", "parameters": {"binary_data": False}},
            ],
        }

        pdb_content = ""
        plddt_mean = 0.0
        ptm_score = 0.0

        try:
            with httpx.Client(timeout=600.0) as client:
                response = client.post(infer_url, json=triton_payload)
                response.raise_for_status()
                triton_result = response.json()

            # Extract outputs
            for output in triton_result.get("outputs", []):
                name = output.get("name", "")
                data = output.get("data", [])

                if name == "pdb_output":
                    # PDB content is returned as a single string or list of chars
                    if isinstance(data, list) and len(data) > 0:
                        if isinstance(data[0], str):
                            pdb_content = data[0]
                        else:
                            pdb_content = "".join(chr(int(c)) for c in data if c)
                    elif isinstance(data, str):
                        pdb_content = data

                elif name == "plddt_scores":
                    if isinstance(data, list) and data:
                        plddt_mean = sum(float(v) for v in data) / len(data) if data else 0.0

                elif name == "ptm_score":
                    if isinstance(data, list) and data:
                        ptm_score = float(data[0])
                    elif isinstance(data, (int, float)):
                        ptm_score = float(data)

        except (httpx.HTTPError, httpx.TimeoutException) as exc:
            logger.error("Triton structure prediction failed for job %s seq %d: %s", job_id, seq_idx, exc)
            # Generate a minimal error result instead of retrying per-sequence
            results.append({
                "sequence_index": seq_idx,
                "error": f"Triton inference failed: {exc}",
                "model": model,
            })
            continue

        if not pdb_content:
            results.append({
                "sequence_index": seq_idx,
                "error": "No PDB output received from Triton",
                "model": model,
            })
            continue

        # Upload PDB to S3
        s3_key = f"{effective_s3_prefix}/model_{seq_idx}.pdb"
        s3 = _get_s3_client()
        s3.put_object(
            Bucket=effective_s3_bucket,
            Key=s3_key,
            Body=pdb_content.encode("utf-8"),
            ContentType="chemical/x-pdb",
        )

        # Compute quality metrics from PDB
        quality_metrics = _compute_structure_quality(pdb_content, plddt_mean, ptm_score)

        results.append({
            "sequence_index": seq_idx,
            "model": model,
            "s3_key": s3_key,
            "s3_bucket": effective_s3_bucket,
            "pdb_size_bytes": len(pdb_content.encode("utf-8")),
            "sequence_length": len(sequence),
            "quality_metrics": quality_metrics,
        })

    return {
        "job_id": job_id,
        "model": model,
        "num_sequences": len(sequences),
        "num_successful": sum(1 for r in results if "error" not in r),
        "num_failed": sum(1 for r in results if "error" in r),
        "results": results,
    }


def _triton_model_name(model: str) -> str:
    """Map user-facing model name to Triton model repository name."""
    model_map = {
        "esmfold": "esmfold_v1",
        "esm_fold": "esmfold_v1",
        "chai1": "chai1",
        "chai-1": "chai1",
        "boltz2": "boltz2",
        "boltz-2": "boltz2",
    }
    return model_map.get(model.lower(), model)


def _compute_structure_quality(
    pdb_content: str,
    plddt_mean: float,
    ptm_score: float,
) -> dict[str, Any]:
    """Extract quality metrics from PDB content and model outputs.

    Returns a dict with:
    - plddt_mean: Average per-residue confidence (0-100)
    - ptm_score: Predicted TM-score (0-1)
    - num_residues: Number of residues in the structure
    - num_atoms: Number of atoms
    - confidence_category: "very_high" / "confident" / "low" / "very_low"
    """
    num_residues = 0
    num_atoms = 0
    b_factors: list[float] = []

    seen_residues: set[str] = set()

    for line in pdb_content.splitlines():
        if line.startswith("ATOM") and len(line) >= 66:
            num_atoms += 1
            # Extract residue identifier (chain + resSeq + iCode)
            res_key = line[21:27].strip()
            if res_key not in seen_residues:
                seen_residues.add(res_key)
                num_residues += 1

            # B-factor column (columns 61-66) often stores pLDDT in predicted structures
            try:
                b_factor = float(line[60:66].strip())
                b_factors.append(b_factor)
            except (ValueError, IndexError):
                pass

    # If pLDDT was not provided by Triton but is in B-factors, use that
    if plddt_mean == 0.0 and b_factors:
        plddt_mean = sum(b_factors) / len(b_factors)

    # Confidence category based on pLDDT
    if plddt_mean >= 90:
        confidence_category = "very_high"
    elif plddt_mean >= 70:
        confidence_category = "confident"
    elif plddt_mean >= 50:
        confidence_category = "low"
    else:
        confidence_category = "very_low"

    return {
        "plddt_mean": round(plddt_mean, 2),
        "ptm_score": round(ptm_score, 4),
        "num_residues": num_residues,
        "num_atoms": num_atoms,
        "confidence_category": confidence_category,
    }
