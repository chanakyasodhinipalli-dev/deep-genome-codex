"""FastAPI MCP server for literature mining tools (PubMed, bioRxiv)."""

from __future__ import annotations

from typing import Any

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import ValidationError

from .schemas import GeneAssociationInput, PaperDetailInput, SearchLiteratureInput
from .tools import extract_gene_associations, get_paper_details, search_literature

app = FastAPI(
    title="DGR MCP Literature Mining",
    version="0.1.0",
    description="MCP server for PubMed and bioRxiv literature search, paper details, and gene association extraction",
)

TOOLS: dict[str, dict[str, Any]] = {
    "search_literature": {
        "name": "search_literature",
        "description": (
            "Search PubMed, bioRxiv, and/or medRxiv for papers matching a query. "
            "Returns paper summaries with title, authors, journal, year, and DOI. "
            "Results are sorted by relevance and recency."
        ),
        "input_schema": SearchLiteratureInput.model_json_schema(),
        "handler": search_literature,
        "input_model": SearchLiteratureInput,
    },
    "get_paper_details": {
        "name": "get_paper_details",
        "description": (
            "Fetch full details for a paper including complete abstract, MeSH terms, "
            "reference list, DOI, and PMCID. Supports PubMed (by PMID) and "
            "bioRxiv/medRxiv (by DOI)."
        ),
        "input_schema": PaperDetailInput.model_json_schema(),
        "handler": get_paper_details,
        "input_model": PaperDetailInput,
    },
    "extract_gene_associations": {
        "name": "extract_gene_associations",
        "description": (
            "Extract gene and protein mentions from a PubMed paper's abstract using "
            "regex pattern matching for standard gene symbols. Returns gene symbols "
            "with mention counts and context sentences."
        ),
        "input_schema": GeneAssociationInput.model_json_schema(),
        "handler": extract_gene_associations,
        "input_model": GeneAssociationInput,
    },
}


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "literature-mining"}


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

    uvicorn.run(app, host="0.0.0.0", port=8104)
