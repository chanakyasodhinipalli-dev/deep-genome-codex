"""FastAPI MCP server for pathway lookup tools (KEGG, STRING, Open Targets)."""

from __future__ import annotations

from typing import Any

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import ValidationError

from .schemas import DrugTargetInput, InteractionInput, PathwayInput
from .tools import get_drug_targets, get_interactions, get_pathways

app = FastAPI(
    title="DGR MCP Pathway Lookup",
    version="0.1.0",
    description="MCP server for KEGG pathway enrichment, STRING interactions, and Open Targets drug-target queries",
)

TOOLS: dict[str, dict[str, Any]] = {
    "get_pathways": {
        "name": "get_pathways",
        "description": (
            "Query KEGG REST API for pathway enrichment analysis of a gene list. "
            "Performs Fisher's exact test to compute enrichment p-values. "
            "Returns pathways sorted by significance."
        ),
        "input_schema": PathwayInput.model_json_schema(),
        "handler": get_pathways,
        "input_model": PathwayInput,
    },
    "get_interactions": {
        "name": "get_interactions",
        "description": (
            "Query STRING database for protein-protein interaction partners above "
            "a specified confidence threshold. Returns an interaction network with "
            "nodes and scored edges."
        ),
        "input_schema": InteractionInput.model_json_schema(),
        "handler": get_interactions,
        "input_model": InteractionInput,
    },
    "get_drug_targets": {
        "name": "get_drug_targets",
        "description": (
            "Query Open Targets Platform for drug-target associations. Returns "
            "known drugs, their mechanisms of action, clinical trial phases, and "
            "associated diseases for a given gene target."
        ),
        "input_schema": DrugTargetInput.model_json_schema(),
        "handler": get_drug_targets,
        "input_model": DrugTargetInput,
    },
}


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "pathway-lookup"}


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

    uvicorn.run(app, host="0.0.0.0", port=8102)
