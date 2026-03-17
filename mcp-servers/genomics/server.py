"""FastAPI MCP server for Evo 2 genomic analysis and DNA generation tools."""

from __future__ import annotations

from typing import Any

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import ValidationError

from .schemas import (
    Evo2AnalyzeInput,
    Evo2GenerateInput,
    GenomeAlignInput,
    OrtholGroupInput,
)
from .tools import (
    align_genomes,
    analyze_genomic_sequence,
    find_ortholog_groups,
    generate_dna_sequence,
)

app = FastAPI(
    title="DGR MCP Genomics",
    version="0.1.0",
    description=(
        "MCP server for Evo 2 genomic sequence analysis, DNA generation, "
        "genome alignment, and ortholog group detection"
    ),
)

TOOLS: dict[str, dict[str, Any]] = {
    "analyze_genomic_sequence": {
        "name": "analyze_genomic_sequence",
        "description": (
            "Analyze a genomic DNA sequence using Evo 2. Predicts variant effects, "
            "detects regulatory elements (promoters, enhancers, silencers), scores "
            "gene function, and computes per-position conservation scores. "
            "Supports sequences up to 131,072 bp with configurable context window."
        ),
        "input_schema": Evo2AnalyzeInput.model_json_schema(),
        "handler": analyze_genomic_sequence,
        "input_model": Evo2AnalyzeInput,
    },
    "generate_dna_sequence": {
        "name": "generate_dna_sequence",
        "description": (
            "Generate novel DNA sequences using Evo 2. Supports unconditional generation, "
            "conditional generation with a prompt sequence, infilling of masked positions, "
            "and variant scanning. Generated sequences are scored for quality, GC content, "
            "and repetitiveness."
        ),
        "input_schema": Evo2GenerateInput.model_json_schema(),
        "handler": generate_dna_sequence,
        "input_model": Evo2GenerateInput,
    },
    "align_genomes": {
        "name": "align_genomes",
        "description": (
            "Perform comparative genomics alignment between a reference genome and "
            "query genomes. Detects syntenic blocks, conserved regions, and divergent "
            "regions. Supports whole-genome alignment, synteny analysis, ortholog "
            "detection, and phylogenetic tree construction."
        ),
        "input_schema": GenomeAlignInput.model_json_schema(),
        "handler": align_genomes,
        "input_model": GenomeAlignInput,
    },
    "find_ortholog_groups": {
        "name": "find_ortholog_groups",
        "description": (
            "Detect orthologous gene groups across multiple genomes using Evo 2 "
            "sequence embeddings. Clusters genes from different species based on "
            "sequence similarity and syntenic context. Returns conservation scores "
            "and pairwise identity matrices for each ortholog group."
        ),
        "input_schema": OrtholGroupInput.model_json_schema(),
        "handler": find_ortholog_groups,
        "input_model": OrtholGroupInput,
    },
}


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "genomics"}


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

    uvicorn.run(app, host="0.0.0.0", port=8105)
