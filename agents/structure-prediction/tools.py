"""Tool bindings for the Structure Prediction Agent.

Communicates with the structure-prediction MCP server for prediction
submission, quality assessment, and model selection heuristics.
"""

from __future__ import annotations

import os
from typing import Any

import httpx
import structlog

logger = structlog.get_logger(__name__)

MCP_STRUCTURE_URL = os.getenv(
    "MCP_STRUCTURE_PREDICTION_URL", "http://localhost:8201"
)

_TIMEOUT = httpx.Timeout(connect=5.0, read=600.0, write=10.0, pool=5.0)


async def predict_structure(
    sequences: list[str],
    *,
    model: str = "boltz-2",
    ligands: list[str] | None = None,
    num_seeds: int = 5,
    use_msa: bool = True,
) -> dict[str, Any]:
    """Submit a structure prediction job to the MCP server.

    Args:
        sequences: List of protein sequences (one per chain).
        model: Prediction model — chai-1, boltz-2, or esmfold.
        ligands: Optional list of ligand SMILES strings.
        num_seeds: Number of random seeds for sampling (more seeds = better
            coverage but slower).
        use_msa: Whether to use multiple-sequence alignment (not applicable
            to esmfold single-sequence mode).

    Returns:
        Dict containing ``job_id``, ``model``, ``pdb_string`` (PDB-format
        coordinates), ``scores`` (per-residue pLDDT), and ``metadata``.
    """
    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "predict-structure",
        "params": {
            "name": "predict_structure",
            "arguments": {
                "sequences": sequences,
                "model": model,
                "ligands": ligands or [],
                "num_seeds": num_seeds,
                "use_msa": use_msa,
            },
        },
    }

    logger.info(
        "structure_prediction.predict",
        model=model,
        chain_count=len(sequences),
        has_ligands=bool(ligands),
    )

    async with httpx.AsyncClient(
        base_url=MCP_STRUCTURE_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post("/tools/predict_structure", json=payload)
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info(
        "structure_prediction.predict.done",
        job_id=result.get("job_id"),
    )
    return result


async def assess_quality(
    pdb_result: dict[str, Any],
) -> dict[str, Any]:
    """Assess the quality of a predicted structure.

    Computes global and per-residue quality metrics including mean pLDDT,
    pTM, iPTM (for complexes), and PAE (predicted aligned error).

    Args:
        pdb_result: The prediction result dict from ``predict_structure``.

    Returns:
        Dict with ``mean_plddt``, ``ptm``, ``iptm`` (if complex),
        ``per_residue_plddt`` (list of floats), ``pae_matrix`` (if
        available), and ``verdict`` (high/medium/low/very_low).
    """
    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "assess-quality",
        "params": {
            "name": "assess_quality",
            "arguments": {
                "pdb_string": pdb_result.get("pdb_string", ""),
                "scores": pdb_result.get("scores", {}),
                "model": pdb_result.get("model", ""),
            },
        },
    }

    logger.info("structure_prediction.assess_quality")

    async with httpx.AsyncClient(
        base_url=MCP_STRUCTURE_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post("/tools/assess_quality", json=payload)
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)

    # Derive verdict from mean pLDDT if not provided by server
    if "verdict" not in result and "mean_plddt" in result:
        plddt = result["mean_plddt"]
        if plddt >= 85:
            result["verdict"] = "high"
        elif plddt >= 70:
            result["verdict"] = "medium"
        elif plddt >= 50:
            result["verdict"] = "low"
        else:
            result["verdict"] = "very_low"

    logger.info(
        "structure_prediction.assess_quality.done",
        mean_plddt=result.get("mean_plddt"),
        verdict=result.get("verdict"),
    )
    return result


async def select_optimal_model(
    sequences: list[str],
    *,
    ligands: list[str] | None = None,
) -> dict[str, Any]:
    """Query the MCP server for a model recommendation.

    Uses sequence characteristics and optional ligand information to
    recommend the most appropriate prediction model.

    Args:
        sequences: List of protein sequences.
        ligands: Optional list of ligand SMILES strings.

    Returns:
        Dict with ``recommended_model``, ``reasoning``, and suggested
        ``parameters``.
    """
    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "select-model",
        "params": {
            "name": "select_optimal_model",
            "arguments": {
                "sequences": sequences,
                "ligands": ligands or [],
                "sequence_lengths": [len(s) for s in sequences],
                "chain_count": len(sequences),
            },
        },
    }

    logger.info(
        "structure_prediction.select_model",
        chain_count=len(sequences),
        has_ligands=bool(ligands),
    )

    async with httpx.AsyncClient(
        base_url=MCP_STRUCTURE_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post(
            "/tools/select_optimal_model", json=payload
        )
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info(
        "structure_prediction.select_model.done",
        recommended=result.get("recommended_model"),
    )
    return result
