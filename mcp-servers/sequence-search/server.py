"""FastAPI MCP server for sequence search tools (BLAST, HMMER, Foldseek)."""

from __future__ import annotations

from typing import Any

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import ValidationError

from .schemas import BlastInput, FoldseekInput, HmmerInput
from .tools import blast_search, foldseek_search, hmmer_search

app = FastAPI(
    title="DGR MCP Sequence Search",
    version="0.1.0",
    description="MCP server exposing BLAST, HMMER, and Foldseek search tools",
)

# ── Tool registry ───────────────────────────────────────────────────────────

TOOLS: dict[str, dict[str, Any]] = {
    "blast_search": {
        "name": "blast_search",
        "description": (
            "Submit a nucleotide or protein sequence to NCBI BLAST+ and retrieve "
            "homologous sequences. Supports blastp, blastn, blastx, tblastn, tblastx "
            "against nr, swissprot, or pdb databases."
        ),
        "input_schema": BlastInput.model_json_schema(),
        "handler": blast_search,
        "input_model": BlastInput,
    },
    "hmmer_search": {
        "name": "hmmer_search",
        "description": (
            "Search a protein sequence against Pfam or TIGRfam HMM databases using "
            "HMMER hmmscan to identify protein domains and families."
        ),
        "input_schema": HmmerInput.model_json_schema(),
        "handler": hmmer_search,
        "input_model": HmmerInput,
    },
    "foldseek_search": {
        "name": "foldseek_search",
        "description": (
            "Perform structural similarity search using Foldseek. Accepts PDB-format "
            "structure data and searches against structural databases using 3Di+AA "
            "or TM-align modes."
        ),
        "input_schema": FoldseekInput.model_json_schema(),
        "handler": foldseek_search,
        "input_model": FoldseekInput,
    },
}


# ── Endpoints ────────────────────────────────────────────────────────────────

@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "sequence-search"}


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

    uvicorn.run(app, host="0.0.0.0", port=8100)
