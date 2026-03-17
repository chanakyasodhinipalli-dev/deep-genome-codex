"""FastAPI MCP server for variant annotation tools (ClinVar, AlphaMissense, gnomAD)."""

from __future__ import annotations

from typing import Any

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import ValidationError

from .schemas import AnnotateVariantsInput, ESM1vVariantInput, PopulationFrequencyInput, PredictPathogenicityInput
from .tools import annotate_variants, get_population_frequency, predict_esm1v_effects, predict_pathogenicity

app = FastAPI(
    title="DGR MCP Variant Annotation",
    version="0.1.0",
    description="MCP server for ClinVar annotation, AlphaMissense pathogenicity prediction, ESM-1v zero-shot variant effects, and gnomAD population frequencies",
)

TOOLS: dict[str, dict[str, Any]] = {
    "annotate_variants": {
        "name": "annotate_variants",
        "description": (
            "Annotate genomic variants with ClinVar clinical significance, review "
            "status, and associated conditions via NCBI E-utilities API. Supports "
            "GRCh37 and GRCh38 assemblies."
        ),
        "input_schema": AnnotateVariantsInput.model_json_schema(),
        "handler": annotate_variants,
        "input_model": AnnotateVariantsInput,
    },
    "predict_pathogenicity": {
        "name": "predict_pathogenicity",
        "description": (
            "Predict pathogenicity of missense variants using AlphaMissense scores. "
            "Returns pathogenicity score (0-1) and classification (benign, ambiguous, "
            "or pathogenic) based on published thresholds."
        ),
        "input_schema": PredictPathogenicityInput.model_json_schema(),
        "handler": predict_pathogenicity,
        "input_model": PredictPathogenicityInput,
    },
    "get_population_frequency": {
        "name": "get_population_frequency",
        "description": (
            "Query gnomAD for allele frequencies across global populations. Returns "
            "total allele frequency, per-population frequencies, and homozygote counts "
            "from combined genome and exome data."
        ),
        "input_schema": PopulationFrequencyInput.model_json_schema(),
        "handler": get_population_frequency,
        "input_model": PopulationFrequencyInput,
    },
    "predict_esm1v_effects": {
        "name": "predict_esm1v_effects",
        "description": (
            "Predict variant effects using ESM-1v zero-shot masked language modeling. "
            "Computes log-likelihood ratios for amino acid substitutions, providing an "
            "unsupervised measure of variant deleteriousness. Negative scores indicate "
            "likely deleterious substitutions; positive scores suggest benign changes. "
            "Fetches the canonical protein sequence from UniProt if not provided."
        ),
        "input_schema": ESM1vVariantInput.model_json_schema(),
        "handler": predict_esm1v_effects,
        "input_model": ESM1vVariantInput,
    },
}


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "variant-annotation"}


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

    uvicorn.run(app, host="0.0.0.0", port=8103)
