"""FastAPI MCP server for CRISPR guide RNA design and validation tools."""

from __future__ import annotations

from typing import Any

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import ValidationError

from .schemas import (
    DesignOligosInput,
    DesignPrimersInput,
    DesignRepairTemplateInput,
    DesignScreeningLibraryInput,
    FetchGeneInfoInput,
    FindPAMSitesInput,
    PredictOffTargetsInput,
    ScoreGuideEfficiencyInput,
    ScoreSpecificityInput,
    ValidateGuideDesignInput,
)
from .tools import (
    design_oligos,
    design_primers,
    design_repair_template,
    design_screening_library,
    fetch_gene_info,
    find_pam_sites,
    predict_off_targets,
    score_guide_efficiency,
    score_specificity,
    validate_guide_design,
)

app = FastAPI(
    title="DGR MCP CRISPR Design",
    version="0.1.0",
    description=(
        "MCP server for CRISPR guide RNA design, on-target scoring, off-target "
        "prediction, repair template design, primer design, cloning oligo design, "
        "screening library generation, and comprehensive guide validation"
    ),
)

TOOLS: dict[str, dict[str, Any]] = {
    "fetch_gene_info": {
        "name": "fetch_gene_info",
        "description": (
            "Retrieve gene information from Ensembl including genomic coordinates, "
            "transcript IDs, exon boundaries, and coding sequence for a given gene "
            "symbol and species."
        ),
        "input_schema": FetchGeneInfoInput.model_json_schema(),
        "handler": fetch_gene_info,
        "input_model": FetchGeneInfoInput,
    },
    "find_pam_sites": {
        "name": "find_pam_sites",
        "description": (
            "Identify all PAM (Protospacer Adjacent Motif) sites in a target DNA "
            "sequence for SpCas9 (NGG), SaCas9 (NNGRRT), or Cas12a (TTTV). Returns "
            "guide sequences adjacent to each PAM on both strands."
        ),
        "input_schema": FindPAMSitesInput.model_json_schema(),
        "handler": find_pam_sites,
        "input_model": FindPAMSitesInput,
    },
    "score_guide_efficiency": {
        "name": "score_guide_efficiency",
        "description": (
            "Score on-target efficiency of guide RNA sequences using Rule Set 2 "
            "features: GC content, position-specific nucleotide preferences, "
            "melting temperature (nearest-neighbor), and secondary structure penalty."
        ),
        "input_schema": ScoreGuideEfficiencyInput.model_json_schema(),
        "handler": score_guide_efficiency,
        "input_model": ScoreGuideEfficiencyInput,
    },
    "predict_off_targets": {
        "name": "predict_off_targets",
        "description": (
            "Search a reference genome for potential off-target sites of a guide RNA. "
            "Enumerates sites with up to N mismatches, checks PAM compatibility, "
            "annotates gene context, and computes CFD scores for each off-target."
        ),
        "input_schema": PredictOffTargetsInput.model_json_schema(),
        "handler": predict_off_targets,
        "input_model": PredictOffTargetsInput,
    },
    "score_specificity": {
        "name": "score_specificity",
        "description": (
            "Calculate aggregate specificity scores (CFD aggregate and MIT specificity) "
            "for a guide RNA given its off-target sites. Higher scores indicate more "
            "specific guides with fewer problematic off-targets."
        ),
        "input_schema": ScoreSpecificityInput.model_json_schema(),
        "handler": score_specificity,
        "input_model": ScoreSpecificityInput,
    },
    "design_repair_template": {
        "name": "design_repair_template",
        "description": (
            "Design HDR/ssODN repair templates for precise genome editing. Constructs "
            "homology arms flanking the desired edit (insertion, deletion, or "
            "substitution) and suggests silent PAM-disrupting mutations to prevent re-cutting."
        ),
        "input_schema": DesignRepairTemplateInput.model_json_schema(),
        "handler": design_repair_template,
        "input_model": DesignRepairTemplateInput,
    },
    "design_primers": {
        "name": "design_primers",
        "description": (
            "Design PCR primers for CRISPR genotyping, sequencing, or qPCR validation. "
            "Optimizes primer pairs for GC content, melting temperature, amplicon size, "
            "and absence of self-complementarity."
        ),
        "input_schema": DesignPrimersInput.model_json_schema(),
        "handler": design_primers,
        "input_model": DesignPrimersInput,
    },
    "design_oligos": {
        "name": "design_oligos",
        "description": (
            "Design cloning-ready oligonucleotides for guide RNA insertion into CRISPR "
            "vectors (pX330, pLentiCRISPRv2, pAAV). Adds restriction enzyme overhangs "
            "and U6 promoter G prefix. Includes annealing protocol."
        ),
        "input_schema": DesignOligosInput.model_json_schema(),
        "handler": design_oligos,
        "input_model": DesignOligosInput,
    },
    "design_screening_library": {
        "name": "design_screening_library",
        "description": (
            "Design a pooled CRISPR screening library targeting a list of genes. "
            "Supports knockout, CRISPRa (activation), and CRISPRi (repression) "
            "libraries. Returns scored guides per gene and cloning-ready oligo pool."
        ),
        "input_schema": DesignScreeningLibraryInput.model_json_schema(),
        "handler": design_screening_library,
        "input_model": DesignScreeningLibraryInput,
    },
    "validate_guide_design": {
        "name": "validate_guide_design",
        "description": (
            "Comprehensive validation of a guide RNA design checking GC content, "
            "poly-T termination signal, secondary structure potential, restriction "
            "site conflicts, and DNA sequence validity."
        ),
        "input_schema": ValidateGuideDesignInput.model_json_schema(),
        "handler": validate_guide_design,
        "input_model": ValidateGuideDesignInput,
    },
}


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "crispr-design"}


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

    uvicorn.run(app, host="0.0.0.0", port=8115)
