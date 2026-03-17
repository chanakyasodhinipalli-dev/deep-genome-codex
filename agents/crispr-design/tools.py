"""Tool bindings for the CRISPR Design Agent.

Each tool communicates with the CRISPR-design MCP server via HTTP.  In
production the MCP server runs inside Kubernetes; in development it is
available at ``http://localhost:8220``.
"""

from __future__ import annotations

import json
import os
import uuid
from datetime import datetime, timezone
from typing import Any

import httpx
import redis.asyncio as aioredis
import structlog

logger = structlog.get_logger(__name__)

MCP_CRISPR_URL = os.getenv("MCP_CRISPR_URL", "http://localhost:8220")
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

_TIMEOUT = httpx.Timeout(connect=5.0, read=300.0, write=10.0, pool=5.0)

# Redis key prefix and TTL for checkpointed job state
_CHECKPOINT_PREFIX = "crispr_design:checkpoint:"
_CHECKPOINT_TTL_SECONDS = 86400  # 24 hours


# ---------------------------------------------------------------------------
# Gene information
# ---------------------------------------------------------------------------


async def fetch_gene_info(
    gene_symbol: str,
    species: str,
) -> dict[str, Any]:
    """Fetch gene metadata from Ensembl/NCBI via the MCP server.

    Args:
        gene_symbol: Gene symbol (e.g., BRCA1, TP53).
        species: Species name (e.g., human, mouse).

    Returns:
        Dict with ``gene_id``, ``symbol``, ``chromosome``, ``start``,
        ``end``, ``strand``, ``transcript_ids`` (list), and
        ``exon_coordinates`` (list of dicts with ``exon_number``,
        ``start``, ``end``, ``length``).
    """
    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "fetch-gene-info",
        "params": {
            "name": "fetch_gene_info",
            "arguments": {
                "gene_symbol": gene_symbol,
                "species": species,
            },
        },
    }

    logger.info(
        "crispr_design.fetch_gene_info",
        gene_symbol=gene_symbol,
        species=species,
    )

    async with httpx.AsyncClient(
        base_url=MCP_CRISPR_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post("/tools/fetch_gene_info", json=payload)
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info(
        "crispr_design.fetch_gene_info.done",
        gene_id=result.get("gene_id"),
        n_exons=len(result.get("exon_coordinates", [])),
    )
    return result


# ---------------------------------------------------------------------------
# Target sequence extraction
# ---------------------------------------------------------------------------


async def extract_target_sequences(
    gene_info: dict[str, Any],
    target_region: str,
    *,
    flanking_bp: int = 200,
) -> dict[str, Any]:
    """Extract genomic sequences around the target region.

    Args:
        gene_info: Gene metadata dict from ``fetch_gene_info``.
        target_region: Target region specification -- exon number (e.g., "exon3"),
            coordinates (e.g., "chr17:43094000-43094500"), or "knockout".
        flanking_bp: Number of flanking base pairs to include around the target.

    Returns:
        Dict with ``genomic_sequence``, ``exon_sequences`` (dict mapping exon
        number to sequence), and ``target_coordinates``.
    """
    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "extract-target-sequences",
        "params": {
            "name": "extract_target_sequences",
            "arguments": {
                "gene_info": gene_info,
                "target_region": target_region,
                "flanking_bp": flanking_bp,
            },
        },
    }

    logger.info(
        "crispr_design.extract_target_sequences",
        target_region=target_region,
        flanking_bp=flanking_bp,
    )

    async with httpx.AsyncClient(
        base_url=MCP_CRISPR_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post(
            "/tools/extract_target_sequences", json=payload
        )
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info(
        "crispr_design.extract_target_sequences.done",
        n_exons=len(result.get("exon_sequences", {})),
    )
    return result


async def find_pam_sites(
    sequences: dict[str, Any],
    crispr_system: str,
) -> dict[str, Any]:
    """Identify PAM sites in the target sequences for the given CRISPR system.

    Args:
        sequences: Target sequences dict from ``extract_target_sequences``.
        crispr_system: CRISPR system name -- SpCas9, SaCas9, Cas12a, etc.

    Returns:
        Dict with ``pam_sites`` (list of dicts with ``position``, ``strand``,
        ``pam_sequence``, ``guide_sequence``, ``gc_content``).
    """
    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "find-pam-sites",
        "params": {
            "name": "find_pam_sites",
            "arguments": {
                "sequences": sequences,
                "crispr_system": crispr_system,
            },
        },
    }

    logger.info(
        "crispr_design.find_pam_sites",
        crispr_system=crispr_system,
    )

    async with httpx.AsyncClient(
        base_url=MCP_CRISPR_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post("/tools/find_pam_sites", json=payload)
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info(
        "crispr_design.find_pam_sites.done",
        n_pam_sites=len(result.get("pam_sites", [])),
    )
    return result


# ---------------------------------------------------------------------------
# On-target scoring
# ---------------------------------------------------------------------------


async def score_on_target_efficiency(
    guides: list[dict[str, Any]],
    crispr_system: str,
) -> dict[str, Any]:
    """Score guide candidates for on-target cutting efficiency.

    Uses Rule Set 2 (Doench 2016), DeepCRISPR, or CHOPCHOP scoring
    depending on the CRISPR system.

    Args:
        guides: List of guide dicts with ``sequence``, ``pam``, ``position``,
            ``strand``, and ``gc_content``.
        crispr_system: CRISPR system name for model selection.

    Returns:
        Dict with ``scores`` (list of dicts per guide with
        ``predicted_efficiency``, ``model_used``, and ``confidence``).
    """
    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "score-on-target",
        "params": {
            "name": "score_on_target_efficiency",
            "arguments": {
                "guides": guides,
                "crispr_system": crispr_system,
            },
        },
    }

    logger.info(
        "crispr_design.score_on_target_efficiency",
        n_guides=len(guides),
        crispr_system=crispr_system,
    )

    async with httpx.AsyncClient(
        base_url=MCP_CRISPR_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post(
            "/tools/score_on_target_efficiency", json=payload
        )
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info(
        "crispr_design.score_on_target_efficiency.done",
        n_scored=len(result.get("scores", [])),
    )
    return result


# ---------------------------------------------------------------------------
# Off-target prediction
# ---------------------------------------------------------------------------


async def predict_off_targets(
    guides: list[dict[str, Any]],
    genome: str,
    *,
    max_mismatches: int = 4,
    crispr_system: str = "SpCas9",
) -> dict[str, Any]:
    """Predict off-target sites for each guide using Cas-OFFinder-like analysis.

    Args:
        guides: List of guide dicts with ``sequence`` and ``pam``.
        genome: Reference genome assembly (e.g., hg38, mm10).
        max_mismatches: Maximum number of mismatches to consider.
        crispr_system: CRISPR system for PAM-aware off-target search.

    Returns:
        Dict with ``per_guide`` (list of dicts per guide with
        ``guide_sequence``, ``off_target_sites`` list containing
        ``chromosome``, ``position``, ``strand``, ``mismatch_count``,
        ``mismatch_positions``, ``sequence``, ``gene_context``).
    """
    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "predict-off-targets",
        "params": {
            "name": "predict_off_targets",
            "arguments": {
                "guides": guides,
                "genome": genome,
                "max_mismatches": max_mismatches,
                "crispr_system": crispr_system,
            },
        },
    }

    logger.info(
        "crispr_design.predict_off_targets",
        n_guides=len(guides),
        genome=genome,
        max_mismatches=max_mismatches,
    )

    async with httpx.AsyncClient(
        base_url=MCP_CRISPR_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post("/tools/predict_off_targets", json=payload)
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info(
        "crispr_design.predict_off_targets.done",
        n_guides_analyzed=len(result.get("per_guide", [])),
    )
    return result


async def score_specificity(
    guides: list[dict[str, Any]],
    off_targets: dict[str, Any],
) -> dict[str, Any]:
    """Score guide specificity using CFD and MIT specificity metrics.

    Args:
        guides: List of guide dicts with ``sequence`` and ``pam``.
        off_targets: Off-target results from ``predict_off_targets``.

    Returns:
        Dict with ``per_guide`` (list of dicts with ``guide_sequence``,
        ``cfd_score``, ``mit_specificity``, ``aggregate_specificity``).
    """
    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "score-specificity",
        "params": {
            "name": "score_specificity",
            "arguments": {
                "guides": guides,
                "off_targets": off_targets,
            },
        },
    }

    logger.info(
        "crispr_design.score_specificity",
        n_guides=len(guides),
    )

    async with httpx.AsyncClient(
        base_url=MCP_CRISPR_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post("/tools/score_specificity", json=payload)
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info("crispr_design.score_specificity.done")
    return result


# ---------------------------------------------------------------------------
# Repair template design
# ---------------------------------------------------------------------------


async def design_repair_template(
    gene_info: dict[str, Any],
    edit_type: str,
    desired_edit: str,
    *,
    homology_arm_length: int = 800,
) -> dict[str, Any]:
    """Design HDR repair template or ssODN for knockin applications.

    Args:
        gene_info: Gene metadata dict from ``fetch_gene_info``.
        edit_type: Type of edit -- insertion, substitution, or tag.
        desired_edit: Description of the desired modification (e.g.,
            "GFP tag at C-terminus", "S473A point mutation").
        homology_arm_length: Length of each homology arm in bp.

    Returns:
        Dict with ``HDR_template`` (full template sequence),
        ``ssODN_design`` (if applicable), ``homology_arms`` (dict with
        ``left_arm`` and ``right_arm`` sequences), ``edit_sequence``,
        and ``total_length``.
    """
    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "design-repair-template",
        "params": {
            "name": "design_repair_template",
            "arguments": {
                "gene_info": gene_info,
                "edit_type": edit_type,
                "desired_edit": desired_edit,
                "homology_arm_length": homology_arm_length,
            },
        },
    }

    logger.info(
        "crispr_design.design_repair_template",
        edit_type=edit_type,
        homology_arm_length=homology_arm_length,
    )

    async with httpx.AsyncClient(
        base_url=MCP_CRISPR_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post(
            "/tools/design_repair_template", json=payload
        )
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info(
        "crispr_design.design_repair_template.done",
        total_length=result.get("total_length"),
    )
    return result


# ---------------------------------------------------------------------------
# Screening library design
# ---------------------------------------------------------------------------


async def design_screening_library(
    gene_list: list[str],
    crispr_system: str,
    *,
    guides_per_gene: int = 6,
    library_type: str = "knockout",
) -> dict[str, Any]:
    """Design a CRISPR screening library for a list of genes.

    Args:
        gene_list: List of gene symbols to include in the library.
        crispr_system: CRISPR system for guide design.
        guides_per_gene: Number of guides to design per gene.
        library_type: Library type -- knockout, activation, or repression.

    Returns:
        Dict with ``library_design`` (list of guide entries), ``coverage``
        (dict with ``total_guides``, ``genes_covered``, ``genes_failed``),
        and ``guide_distribution`` (statistics on score distribution).
    """
    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "design-screening-library",
        "params": {
            "name": "design_screening_library",
            "arguments": {
                "gene_list": gene_list,
                "crispr_system": crispr_system,
                "guides_per_gene": guides_per_gene,
                "library_type": library_type,
            },
        },
    }

    logger.info(
        "crispr_design.design_screening_library",
        n_genes=len(gene_list),
        guides_per_gene=guides_per_gene,
        library_type=library_type,
    )

    async with httpx.AsyncClient(
        base_url=MCP_CRISPR_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post(
            "/tools/design_screening_library", json=payload
        )
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info(
        "crispr_design.design_screening_library.done",
        total_guides=result.get("coverage", {}).get("total_guides"),
    )
    return result


# ---------------------------------------------------------------------------
# Primer and oligo design
# ---------------------------------------------------------------------------


async def design_genotyping_primers(
    target_region: dict[str, Any],
    *,
    amplicon_size_range: tuple[int, int] = (400, 800),
) -> dict[str, Any]:
    """Design genotyping, sequencing, and qPCR primers for edit validation.

    Args:
        target_region: Target region dict with coordinates and sequence.
        amplicon_size_range: Desired amplicon size range in bp.

    Returns:
        Dict with ``genotyping_primers`` (forward/reverse pairs),
        ``sequencing_primers`` (for Sanger sequencing), and
        ``qpcr_primers`` (for quantitative PCR validation).
    """
    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "design-genotyping-primers",
        "params": {
            "name": "design_genotyping_primers",
            "arguments": {
                "target_region": target_region,
                "amplicon_size_range": list(amplicon_size_range),
            },
        },
    }

    logger.info(
        "crispr_design.design_genotyping_primers",
        amplicon_size_range=amplicon_size_range,
    )

    async with httpx.AsyncClient(
        base_url=MCP_CRISPR_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post(
            "/tools/design_genotyping_primers", json=payload
        )
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info("crispr_design.design_genotyping_primers.done")
    return result


async def design_oligos(
    selected_guides: list[dict[str, Any]],
    vector_backbone: str,
    crispr_system: str,
) -> dict[str, Any]:
    """Design cloning-ready oligonucleotides for the selected guides.

    Generates top and bottom strand oligos with appropriate overhangs
    for the specified vector backbone (e.g., pX330, pLentiCRISPRv2,
    pLentiGuide).

    Args:
        selected_guides: List of selected guide dicts with ``sequence``
            and ``pam``.
        vector_backbone: Cloning vector name (determines overhang design).
        crispr_system: CRISPR system for scaffold sequence selection.

    Returns:
        Dict with ``oligos`` (list of dicts per guide with
        ``guide_sequence``, ``top_strand``, ``bottom_strand``,
        ``vector_backbone``, ``scaffold_sequence``).
    """
    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "design-oligos",
        "params": {
            "name": "design_oligos",
            "arguments": {
                "selected_guides": selected_guides,
                "vector_backbone": vector_backbone,
                "crispr_system": crispr_system,
            },
        },
    }

    logger.info(
        "crispr_design.design_oligos",
        n_guides=len(selected_guides),
        vector_backbone=vector_backbone,
    )

    async with httpx.AsyncClient(
        base_url=MCP_CRISPR_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post("/tools/design_oligos", json=payload)
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info(
        "crispr_design.design_oligos.done",
        n_oligos=len(result.get("oligos", [])),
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

    Args:
        state: The current ``CRISPRDesignState`` dict to persist.

    Returns:
        The checkpoint ID (a UUID string) that can be used to resume.
    """
    checkpoint_id = state.get("checkpoint_id") or str(uuid.uuid4())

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
        "crispr_design.checkpoint_long_job",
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
        "crispr_design.resume_from_checkpoint",
        checkpoint_id=checkpoint_id,
    )

    client = await _get_redis()
    try:
        raw = await client.get(redis_key)
    finally:
        await client.aclose()

    if raw is None:
        logger.warning(
            "crispr_design.resume_from_checkpoint.not_found",
            checkpoint_id=checkpoint_id,
        )
        return None

    try:
        state = json.loads(raw)
    except (json.JSONDecodeError, TypeError) as exc:
        logger.error(
            "crispr_design.resume_from_checkpoint.decode_error",
            checkpoint_id=checkpoint_id,
            error=str(exc),
        )
        return None

    state["is_resuming"] = True
    logger.info(
        "crispr_design.resume_from_checkpoint.restored",
        checkpoint_id=checkpoint_id,
        status=state.get("status"),
    )
    return state
