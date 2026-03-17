"""FastAPI MCP server for UniProt protein knowledge base tools."""

from __future__ import annotations

from typing import Any

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import ValidationError

from .schemas import (
    ProteinDetailInput,
    ProteinFeaturesInput,
    ProteinFunctionInput,
    ProteinSearchInput,
    SequenceSearchInput,
)
from .tools import (
    get_protein,
    get_protein_features,
    get_protein_function,
    search_by_sequence,
    search_proteins,
)

app = FastAPI(
    title="DGR MCP UniProt",
    version="0.1.0",
    description="MCP server exposing UniProt protein search, retrieval, and annotation tools",
)

# ── Tool registry ───────────────────────────────────────────────────────────

TOOLS: dict[str, dict[str, Any]] = {
    "search_proteins": {
        "name": "search_proteins",
        "description": (
            "Search the UniProt protein knowledge base using free-text or advanced "
            "queries. Supports organism filtering and Swiss-Prot (reviewed) restriction. "
            "Returns accessions, protein names, gene names, organisms, and lengths."
        ),
        "input_schema": ProteinSearchInput.model_json_schema(),
        "handler": search_proteins,
        "input_model": ProteinSearchInput,
    },
    "get_protein": {
        "name": "get_protein",
        "description": (
            "Retrieve the full UniProt entry for a protein by accession. Returns "
            "sequence, function, GO terms, cross-references, features (domains, "
            "binding sites, active sites), keywords, and dates."
        ),
        "input_schema": ProteinDetailInput.model_json_schema(),
        "handler": get_protein,
        "input_model": ProteinDetailInput,
    },
    "search_by_sequence": {
        "name": "search_by_sequence",
        "description": (
            "Search UniProt by amino-acid sequence to find similar proteins. "
            "Returns hits with identity scores. Supports Swiss-Prot and TrEMBL "
            "database selection and identity threshold filtering."
        ),
        "input_schema": SequenceSearchInput.model_json_schema(),
        "handler": search_by_sequence,
        "input_model": SequenceSearchInput,
    },
    "get_protein_features": {
        "name": "get_protein_features",
        "description": (
            "Retrieve structural and functional features for a protein by accession. "
            "Returns domain boundaries, binding sites, active sites, signal peptides, "
            "transmembrane regions, disulfide bonds, and more."
        ),
        "input_schema": ProteinFeaturesInput.model_json_schema(),
        "handler": get_protein_features,
        "input_model": ProteinFeaturesInput,
    },
    "get_protein_function": {
        "name": "get_protein_function",
        "description": (
            "Extract functional annotations for a protein: function description, "
            "catalytic activities with EC numbers, pathway involvement, subunit "
            "structure, tissue specificity, and disease associations."
        ),
        "input_schema": ProteinFunctionInput.model_json_schema(),
        "handler": get_protein_function,
        "input_model": ProteinFunctionInput,
    },
}


# ── Endpoints ────────────────────────────────────────────────────────────────


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "uniprot"}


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
