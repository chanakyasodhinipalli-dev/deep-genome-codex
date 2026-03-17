"""FastAPI MCP server for per-tenant proprietary data access."""

from __future__ import annotations

from typing import Any

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import ValidationError

from .schemas import DatasetRecordsInput, DatasetStatsInput, TenantSearchInput
from .tools import get_dataset_records, get_dataset_statistics, search_tenant_data

app = FastAPI(
    title="DGR MCP Data Vault",
    version="0.1.0",
    description="MCP server for per-tenant proprietary data access via Qdrant vector search and PostgreSQL",
)

TOOLS: dict[str, dict[str, Any]] = {
    "search_tenant_data": {
        "name": "search_tenant_data",
        "description": (
            "Search tenant's uploaded data via Qdrant vector search with tenant "
            "filtering. Supports natural language queries and sequence similarity "
            "search. Results are scoped to the tenant's org_id and optionally "
            "filtered by dataset IDs."
        ),
        "input_schema": TenantSearchInput.model_json_schema(),
        "handler": search_tenant_data,
        "input_model": TenantSearchInput,
    },
    "get_dataset_records": {
        "name": "get_dataset_records",
        "description": (
            "Retrieve paginated records from a tenant's dataset stored in "
            "PostgreSQL. Validates org_id ownership before returning data."
        ),
        "input_schema": DatasetRecordsInput.model_json_schema(),
        "handler": get_dataset_records,
        "input_model": DatasetRecordsInput,
    },
    "get_dataset_statistics": {
        "name": "get_dataset_statistics",
        "description": (
            "Return aggregate statistics about a tenant's dataset including "
            "record count, total size, sequence length distribution, and organism "
            "breakdown. Enforces tenant isolation via org_id."
        ),
        "input_schema": DatasetStatsInput.model_json_schema(),
        "handler": get_dataset_statistics,
        "input_model": DatasetStatsInput,
    },
}


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "data-vault"}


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
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except TimeoutError as exc:
        raise HTTPException(status_code=504, detail=str(exc)) from exc
    except httpx.HTTPStatusError as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Upstream API error: {exc.response.status_code} — {exc.response.text[:500]}",
        ) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return {"tool": tool_name, "result": result.model_dump(mode="json")}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8105)
