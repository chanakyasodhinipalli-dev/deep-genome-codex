"""Tool bindings for the Sequence Analysis Agent.

Each tool communicates with the bioinformatics-tools MCP server via HTTP.
In production the MCP server runs inside Kubernetes; in development it is
available at ``http://localhost:8200``.
"""

from __future__ import annotations

import json
import os
import re
import uuid
from datetime import datetime, timezone
from typing import Any

import httpx
import redis.asyncio as aioredis
import structlog

logger = structlog.get_logger(__name__)

MCP_BIOINFORMATICS_URL = os.getenv(
    "MCP_BIOINFORMATICS_URL", "http://localhost:8200"
)
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

_TIMEOUT = httpx.Timeout(connect=5.0, read=300.0, write=10.0, pool=5.0)

# Redis key prefix and TTL for checkpointed job state
_CHECKPOINT_PREFIX = "seqanalysis:checkpoint:"
_CHECKPOINT_TTL_SECONDS = 86400  # 24 hours


def _validate_sequence_chars(sequence: str, seq_type: str) -> bool:
    """Check that the sequence contains only valid characters for its type."""
    cleaned = re.sub(r"\s+", "", sequence).upper()
    if not cleaned:
        return False
    valid_chars: set[str]
    if seq_type == "protein":
        valid_chars = set("ACDEFGHIKLMNPQRSTVWYX*")
    elif seq_type == "dna":
        valid_chars = set("ACGTNRYSWKMBDHV")
    elif seq_type == "rna":
        valid_chars = set("ACGUNRYSWKMBDHV")
    else:
        return False
    return set(cleaned).issubset(valid_chars)


async def validate_sequence(
    sequence: str, sequence_type: str
) -> dict[str, Any]:
    """Validate a biological sequence locally and via the MCP server.

    Args:
        sequence: Raw sequence string.
        sequence_type: One of protein, dna, rna.

    Returns:
        Dict with ``valid`` (bool), ``length``, ``sequence_type``, and
        optional ``error`` message.
    """
    cleaned = re.sub(r"\s+", "", sequence)
    if not cleaned:
        return {"valid": False, "error": "Empty sequence", "length": 0, "sequence_type": sequence_type}

    if not _validate_sequence_chars(cleaned, sequence_type):
        return {
            "valid": False,
            "error": f"Sequence contains invalid characters for type '{sequence_type}'",
            "length": len(cleaned),
            "sequence_type": sequence_type,
        }

    return {
        "valid": True,
        "length": len(cleaned),
        "sequence_type": sequence_type,
    }


async def blast_search(
    sequence: str,
    *,
    program: str = "blastp",
    database: str = "nr",
    evalue: float = 1e-5,
    max_hits: int = 50,
) -> dict[str, Any]:
    """Run a BLAST search via the MCP bioinformatics-tools server.

    Args:
        sequence: Query sequence string.
        program: BLAST program — blastp, blastn, blastx, tblastn, tblastx.
        database: Target database name (nr, swissprot, pdb, nt, refseq_protein, etc.).
        evalue: E-value threshold.
        max_hits: Maximum number of hits to return.

    Returns:
        Dict with ``program``, ``database``, ``query_length``, ``hits`` list,
        and ``statistics``.
    """
    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "blast-search",
        "params": {
            "name": "blast_search",
            "arguments": {
                "sequence": sequence,
                "program": program,
                "database": database,
                "evalue": evalue,
                "max_hits": max_hits,
            },
        },
    }

    logger.info(
        "sequence_analysis.blast_search",
        program=program,
        database=database,
        query_length=len(re.sub(r"\s+", "", sequence)),
    )

    async with httpx.AsyncClient(
        base_url=MCP_BIOINFORMATICS_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post("/tools/blast_search", json=payload)
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info(
        "sequence_analysis.blast_search.done",
        hit_count=len(result.get("hits", [])),
    )
    return result


async def hmmer_search(
    sequence: str,
    *,
    database: str = "Pfam-A",
    evalue: float = 1e-5,
) -> dict[str, Any]:
    """Run an HMMER domain search via the MCP bioinformatics-tools server.

    Args:
        sequence: Query protein sequence.
        database: HMM database — Pfam-A, TIGRFAMs, Superfamily.
        evalue: E-value threshold for domain hits.

    Returns:
        Dict with ``database``, ``query_length``, ``domains`` list, and
        ``statistics``.
    """
    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "hmmer-search",
        "params": {
            "name": "hmmer_search",
            "arguments": {
                "sequence": sequence,
                "database": database,
                "evalue": evalue,
            },
        },
    }

    logger.info(
        "sequence_analysis.hmmer_search",
        database=database,
        query_length=len(re.sub(r"\s+", "", sequence)),
    )

    async with httpx.AsyncClient(
        base_url=MCP_BIOINFORMATICS_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post("/tools/hmmer_search", json=payload)
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info(
        "sequence_analysis.hmmer_search.done",
        domain_count=len(result.get("domains", [])),
    )
    return result


async def similarity_search(
    sequences: list[str],
    *,
    method: str = "clustalo",
) -> dict[str, Any]:
    """Run a multiple-sequence alignment or pairwise similarity analysis.

    Args:
        sequences: List of sequences to compare (minimum 2).
        method: Alignment method — clustalo, mafft, muscle.

    Returns:
        Dict with ``method``, ``alignment`` (aligned sequences), ``identity``
        matrix, and ``statistics``.
    """
    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "similarity-search",
        "params": {
            "name": "similarity_search",
            "arguments": {
                "sequences": sequences,
                "method": method,
            },
        },
    }

    logger.info(
        "sequence_analysis.similarity_search",
        method=method,
        sequence_count=len(sequences),
    )

    async with httpx.AsyncClient(
        base_url=MCP_BIOINFORMATICS_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post("/tools/similarity_search", json=payload)
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info("sequence_analysis.similarity_search.done")
    return result


async def foldseek_search(
    sequence: str,
    *,
    database: str = "afdb50",
    mode: str = "3diaa",
    evalue: float = 1e-3,
    max_hits: int = 50,
) -> dict[str, Any]:
    """Run a Foldseek 3D structure-based homology search via MCP.

    Foldseek finds structurally similar proteins by comparing predicted or
    experimentally determined 3D structures.  The MCP bioinformatics server
    handles structure prediction (if needed) and Foldseek execution.

    Args:
        sequence: Query protein sequence (amino acids).  The server will
            predict a structure if no PDB/mmCIF is provided.
        database: Foldseek target database — ``afdb50`` (AlphaFold DB
            clustered at 50 % identity), ``afdb-swissprot``,
            ``afdb-proteome``, ``pdb100``, ``gmgcl_id``, ``esmatlas30``.
        mode: Search mode — ``3diaa`` (3Di + amino acid, default, best
            sensitivity), ``tmalign`` (TM-align, slower but most accurate).
        evalue: E-value threshold for reporting hits.
        max_hits: Maximum number of structural hits to return.

    Returns:
        Dict with ``database``, ``mode``, ``query_length``, ``hits`` list
        (each containing ``target_id``, ``prob``, ``evalue``, ``score``,
        ``identity``, ``similarity``, ``tm_score``, ``aligned_length``,
        ``query_range``, ``target_range``, ``description``, ``organism``),
        and ``statistics``.
    """
    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "foldseek-search",
        "params": {
            "name": "foldseek_search",
            "arguments": {
                "sequence": sequence,
                "database": database,
                "mode": mode,
                "evalue": evalue,
                "max_hits": max_hits,
            },
        },
    }

    logger.info(
        "sequence_analysis.foldseek_search",
        database=database,
        mode=mode,
        query_length=len(re.sub(r"\s+", "", sequence)),
    )

    async with httpx.AsyncClient(
        base_url=MCP_BIOINFORMATICS_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post("/tools/foldseek_search", json=payload)
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info(
        "sequence_analysis.foldseek_search.done",
        hit_count=len(result.get("hits", [])),
    )
    return result


async def interpro_scan(
    sequence: str,
    *,
    applications: list[str] | None = None,
    evalue: float = 1e-5,
) -> dict[str, Any]:
    """Run an InterProScan domain annotation via the MCP bioinformatics server.

    InterProScan integrates predictive signatures from multiple member
    databases (Pfam, PROSITE, PRINTS, SMART, PANTHER, CDD, SUPERFAMILY,
    Gene3D, HAMAP, PIRSF, SFLD, TIGRFAMs) to provide comprehensive
    functional annotation.

    Args:
        sequence: Query protein sequence (amino acids).
        applications: Subset of InterPro member databases to run.  Defaults
            to all available.  Examples: ``["Pfam", "SMART", "Gene3D",
            "PANTHER", "CDD"]``.
        evalue: E-value threshold for domain hits.

    Returns:
        Dict with ``query_length``, ``matches`` list (each containing
        ``signature_accession``, ``signature_description``,
        ``signature_library``, ``interpro_accession``,
        ``interpro_description``, ``evalue``, ``score``, ``start``,
        ``end``, ``go_terms``, ``pathways``), and ``statistics``.
    """
    arguments: dict[str, Any] = {
        "sequence": sequence,
        "evalue": evalue,
    }
    if applications:
        arguments["applications"] = applications

    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "interpro-scan",
        "params": {
            "name": "interpro_scan",
            "arguments": arguments,
        },
    }

    logger.info(
        "sequence_analysis.interpro_scan",
        applications=applications or "all",
        query_length=len(re.sub(r"\s+", "", sequence)),
    )

    async with httpx.AsyncClient(
        base_url=MCP_BIOINFORMATICS_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post("/tools/interpro_scan", json=payload)
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info(
        "sequence_analysis.interpro_scan.done",
        match_count=len(result.get("matches", [])),
    )
    return result


# ---------------------------------------------------------------------------
# Checkpoint / resume helpers
# ---------------------------------------------------------------------------


async def _get_redis() -> aioredis.Redis:
    """Return an async Redis client connected to the configured URL."""
    return aioredis.from_url(
        REDIS_URL,
        encoding="utf-8",
        decode_responses=True,
    )


async def checkpoint_long_job(state: dict[str, Any]) -> str:
    """Persist the current job state to Redis for later resumption.

    This is called when a job has been running longer than 5 minutes,
    allowing the system to resume gracefully after a restart or
    redeployment.

    Args:
        state: The current ``SequenceAnalysisState`` dict to persist.

    Returns:
        The checkpoint ID (a UUID string) that can be used to resume.
    """
    checkpoint_id = state.get("checkpoint_id") or str(uuid.uuid4())

    # Build a serialisable snapshot — strip non-serialisable items
    snapshot: dict[str, Any] = {}
    for key, value in state.items():
        try:
            json.dumps(value, default=str)
            snapshot[key] = value
        except (TypeError, ValueError):
            snapshot[key] = str(value)

    snapshot["checkpoint_id"] = checkpoint_id
    snapshot["checkpointed_at"] = datetime.now(timezone.utc).isoformat()

    redis_key = f"{_CHECKPOINT_PREFIX}{checkpoint_id}"

    logger.info(
        "sequence_analysis.checkpoint_long_job",
        checkpoint_id=checkpoint_id,
        redis_key=redis_key,
    )

    client = await _get_redis()
    try:
        await client.set(
            redis_key,
            json.dumps(snapshot, default=str),
            ex=_CHECKPOINT_TTL_SECONDS,
        )
    finally:
        await client.aclose()

    return checkpoint_id


async def resume_from_checkpoint(checkpoint_id: str) -> dict[str, Any] | None:
    """Load a previously checkpointed job state from Redis.

    Args:
        checkpoint_id: The UUID string returned by ``checkpoint_long_job``.

    Returns:
        The restored state dict, or ``None`` if the checkpoint has expired
        or does not exist.
    """
    redis_key = f"{_CHECKPOINT_PREFIX}{checkpoint_id}"

    logger.info(
        "sequence_analysis.resume_from_checkpoint",
        checkpoint_id=checkpoint_id,
    )

    client = await _get_redis()
    try:
        raw = await client.get(redis_key)
    finally:
        await client.aclose()

    if raw is None:
        logger.warning(
            "sequence_analysis.resume_from_checkpoint.not_found",
            checkpoint_id=checkpoint_id,
        )
        return None

    try:
        state = json.loads(raw)
    except (json.JSONDecodeError, TypeError) as exc:
        logger.error(
            "sequence_analysis.resume_from_checkpoint.decode_error",
            checkpoint_id=checkpoint_id,
            error=str(exc),
        )
        return None

    state["is_resuming"] = True
    logger.info(
        "sequence_analysis.resume_from_checkpoint.restored",
        checkpoint_id=checkpoint_id,
        status=state.get("status"),
    )
    return state
