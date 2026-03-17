"""FastAPI MCP server for protein structure prediction tools."""

from __future__ import annotations

from typing import Any

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import ValidationError

from .schemas import (
    AnnotationInput,
    BoltzAffinityInput,
    BoltzInput,
    ChaiInput,
    ESMFoldInput,
    ModelSelectionInput,
    QualityInput,
)
from .tools import (
    annotate_structure,
    assess_quality,
    predict_binding_affinity,
    predict_structure_boltz,
    predict_structure_chai,
    predict_structure_esmfold,
    select_optimal_model,
)

app = FastAPI(
    title="DGR MCP Structure Prediction",
    version="0.2.0",
    description=(
        "MCP server for protein structure prediction (ESMFold, Chai-1, Boltz-2), "
        "quality assessment, model selection, and structure annotation"
    ),
)

TOOLS: dict[str, dict[str, Any]] = {
    "predict_structure_esmfold": {
        "name": "predict_structure_esmfold",
        "description": (
            "Predict protein 3D structure from amino-acid sequence using ESMFold. "
            "Fast single-sequence prediction with per-residue pLDDT confidence scores."
        ),
        "input_schema": ESMFoldInput.model_json_schema(),
        "handler": predict_structure_esmfold,
        "input_model": ESMFoldInput,
    },
    "predict_structure_chai": {
        "name": "predict_structure_chai",
        "description": (
            "Predict protein complex structures using Chai-1 via local Triton inference. "
            "Supports multi-chain complexes (protein-protein, protein-ligand, "
            "protein-nucleic acid) and optional ligand molecules (SMILES). "
            "Highest accuracy for complex prediction."
        ),
        "input_schema": ChaiInput.model_json_schema(),
        "handler": predict_structure_chai,
        "input_model": ChaiInput,
    },
    "predict_structure_boltz": {
        "name": "predict_structure_boltz",
        "description": (
            "Predict protein structures using Boltz-2 (MIT license). "
            "Fast and accurate for single-chain and multi-chain proteins. "
            "Supports ligands and nucleic acids. Good balance of speed and accuracy."
        ),
        "input_schema": BoltzInput.model_json_schema(),
        "handler": predict_structure_boltz,
        "input_model": BoltzInput,
    },
    "assess_quality": {
        "name": "assess_quality",
        "description": (
            "Assess the quality of a predicted protein structure by parsing pLDDT scores "
            "from the B-factor column. Returns mean pLDDT, pTM, iPTM (for complexes), "
            "confidence percentages, and identifies low-confidence regions."
        ),
        "input_schema": QualityInput.model_json_schema(),
        "handler": assess_quality,
        "input_model": QualityInput,
    },
    "select_optimal_model": {
        "name": "select_optimal_model",
        "description": (
            "Recommend the best structure prediction model based on input characteristics. "
            "Considers sequence count, length, ligand presence, and complexity to suggest "
            "chai-1, boltz-2, or esmfold with optimal parameters."
        ),
        "input_schema": ModelSelectionInput.model_json_schema(),
        "handler": select_optimal_model,
        "input_model": ModelSelectionInput,
    },
    "annotate_structure": {
        "name": "annotate_structure",
        "description": (
            "Generate AI-assisted annotations for a predicted protein structure. "
            "Identifies binding sites, domain boundaries, and variant effect hotspots "
            "from the structure coordinates and B-factor column."
        ),
        "input_schema": AnnotationInput.model_json_schema(),
        "handler": annotate_structure,
        "input_model": AnnotationInput,
    },
    "predict_binding_affinity": {
        "name": "predict_binding_affinity",
        "description": (
            "Predict binding affinity between chains in a protein complex using "
            "Boltz-2 structure data. Analyzes inter-chain interfaces to compute "
            "buried surface area, hydrogen bonds, salt bridges, and estimates "
            "dissociation constant (Kd) and binding free energy (delta-G). "
            "Requires at least 2 chains in the input structure."
        ),
        "input_schema": BoltzAffinityInput.model_json_schema(),
        "handler": predict_binding_affinity,
        "input_model": BoltzAffinityInput,
    },
}


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "structure-prediction"}


@app.get("/tools")
async def list_tools() -> list[dict[str, Any]]:
    return [
        {
            "name": t["name"],
            "description": t["description"],
            "input_schema": t["input_schema"],
        }
        for t in TOOLS.values()
    ]


@app.post("/tools/{tool_name}")
async def invoke_tool(tool_name: str, body: dict[str, Any]) -> dict[str, Any]:
    tool = TOOLS.get(tool_name)
    if tool is None:
        raise HTTPException(status_code=404, detail=f"Tool '{tool_name}' not found.")

    try:
        validated = tool["input_model"].model_validate(body)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors()) from exc

    try:
        result = await tool["handler"](validated)
    except TimeoutError as exc:
        raise HTTPException(status_code=504, detail=str(exc)) from exc
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Upstream API error: {exc.response.status_code} — {exc.response.text[:500]}",
        ) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return {"tool": tool_name, "result": result.model_dump()}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8101)
