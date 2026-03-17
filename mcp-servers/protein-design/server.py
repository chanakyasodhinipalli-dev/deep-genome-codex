"""FastAPI MCP server for ESM-3 protein design and optimization tools."""

from __future__ import annotations

from typing import Any

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import ValidationError

from .schemas import (
    ESM3GenerateInput,
    ESM3OptimizeInput,
    PropertyPredictInput,
    SequenceValidateInput,
)
from .tools import (
    generate_protein_sequences,
    optimize_sequence,
    predict_properties,
    validate_designed_sequence,
)

app = FastAPI(
    title="DGR MCP Protein Design",
    version="0.1.0",
    description=(
        "MCP server for ESM-3 protein design, sequence optimization, "
        "validation, and property prediction"
    ),
)

TOOLS: dict[str, dict[str, Any]] = {
    "generate_protein_sequences": {
        "name": "generate_protein_sequences",
        "description": (
            "Generate novel protein sequences using ESM-3 masked language modeling. "
            "Supports unconditional generation, template-based design with fixed residues, "
            "scaffold design (redesign surface while keeping core), and motif scaffolding "
            "(build scaffold around functional motif). Returns ranked candidates with "
            "log-likelihood, perplexity, and property scores."
        ),
        "input_schema": ESM3GenerateInput.model_json_schema(),
        "handler": generate_protein_sequences,
        "input_model": ESM3GenerateInput,
    },
    "optimize_sequence": {
        "name": "optimize_sequence",
        "description": (
            "Optimize an existing protein sequence using iterative ESM-3 masked prediction. "
            "Identifies low-confidence positions, masks them, and predicts optimal replacements "
            "to improve target properties (stability, solubility, binding affinity). "
            "Respects fixed positions and maximum mutation count constraints."
        ),
        "input_schema": ESM3OptimizeInput.model_json_schema(),
        "handler": optimize_sequence,
        "input_model": ESM3OptimizeInput,
    },
    "validate_designed_sequence": {
        "name": "validate_designed_sequence",
        "description": (
            "Validate a designed protein sequence for structural and functional viability. "
            "Checks amino acid composition, predicts structural quality (pLDDT), "
            "solubility, thermodynamic stability (ddG), aggregation propensity, "
            "and immunogenicity. Returns pass/fail for each check with scores."
        ),
        "input_schema": SequenceValidateInput.model_json_schema(),
        "handler": validate_designed_sequence,
        "input_model": SequenceValidateInput,
    },
    "predict_properties": {
        "name": "predict_properties",
        "description": (
            "Predict biophysical and functional properties of a protein sequence. "
            "Available properties: stability (ddG), solubility, plddt, molecular_weight, "
            "isoelectric_point, hydrophobicity (GRAVY), aggregation propensity. "
            "Uses ESM-3 and sequence-based predictive models."
        ),
        "input_schema": PropertyPredictInput.model_json_schema(),
        "handler": predict_properties,
        "input_model": PropertyPredictInput,
    },
}


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "protein-design"}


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

    uvicorn.run(app, host="0.0.0.0", port=8106)
