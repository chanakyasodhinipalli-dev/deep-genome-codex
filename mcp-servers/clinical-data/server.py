"""FastAPI MCP server for clinical data integration tools (FHIR, REDCap, CDISC)."""

from __future__ import annotations

from typing import Any

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import ValidationError

from .schemas import (
    AnalyzeBiomarkersInput,
    ExportREDCapRecordsInput,
    GetPatientGenomicDataInput,
    MapVariantsToClinicalInput,
    QueryFHIRPatientsInput,
    ValidateCDISCSDTMInput,
)
from .tools import (
    analyze_biomarkers,
    export_redcap_records,
    get_patient_genomic_data,
    map_variants_to_clinical,
    query_fhir_patients,
    validate_cdisc_sdtm,
)

app = FastAPI(
    title="DGR MCP Clinical Data",
    version="0.1.0",
    description=(
        "MCP server for clinical data integration: FHIR R4 patient queries, "
        "genomic report retrieval, REDCap record export, CDISC SDTM validation, "
        "biomarker cohort analysis, and genomic variant-to-clinical mapping "
        "(ClinVar, PharmGKB)"
    ),
)

TOOLS: dict[str, dict[str, Any]] = {
    "query_fhir_patients": {
        "name": "query_fhir_patients",
        "description": (
            "Query a FHIR R4 server for Patient resources by name, birthdate, "
            "identifier, gender, or other search parameters. Returns structured "
            "patient demographics with pagination support."
        ),
        "input_schema": QueryFHIRPatientsInput.model_json_schema(),
        "handler": query_fhir_patients,
        "input_model": QueryFHIRPatientsInput,
    },
    "get_patient_genomic_data": {
        "name": "get_patient_genomic_data",
        "description": (
            "Retrieve genomic data for a patient from a FHIR R4 server. Returns "
            "MolecularSequence resources (raw sequence data) and DiagnosticReport "
            "resources (interpreted genomic reports with variant calls)."
        ),
        "input_schema": GetPatientGenomicDataInput.model_json_schema(),
        "handler": get_patient_genomic_data,
        "input_model": GetPatientGenomicDataInput,
    },
    "export_redcap_records": {
        "name": "export_redcap_records",
        "description": (
            "Export records from a REDCap project via the REDCap API. Supports "
            "filtering by instrument/form, longitudinal events, and filter logic "
            "expressions. Returns structured record data and project metadata."
        ),
        "input_schema": ExportREDCapRecordsInput.model_json_schema(),
        "handler": export_redcap_records,
        "input_model": ExportREDCapRecordsInput,
    },
    "validate_cdisc_sdtm": {
        "name": "validate_cdisc_sdtm",
        "description": (
            "Validate a dataset for CDISC SDTM compliance. Checks required variables, "
            "data types, controlled terminology, date formats, value ranges, and "
            "cross-domain consistency for DM, AE, LB, CM, EX, VS, MH domains."
        ),
        "input_schema": ValidateCDISCSDTMInput.model_json_schema(),
        "handler": validate_cdisc_sdtm,
        "input_model": ValidateCDISCSDTMInput,
    },
    "analyze_biomarkers": {
        "name": "analyze_biomarkers",
        "description": (
            "Analyze biomarker distributions in a patient cohort. Computes "
            "descriptive statistics, performs group comparisons (t-test, ANOVA), "
            "and stratifies results by treatment arm or cohort group."
        ),
        "input_schema": AnalyzeBiomarkersInput.model_json_schema(),
        "handler": analyze_biomarkers,
        "input_model": AnalyzeBiomarkersInput,
    },
    "map_variants_to_clinical": {
        "name": "map_variants_to_clinical",
        "description": (
            "Map genomic variants to clinical significance using ClinVar or "
            "PharmGKB. Returns pathogenicity classifications, associated conditions, "
            "pharmacogenomic drug annotations, evidence levels, and citations."
        ),
        "input_schema": MapVariantsToClinicalInput.model_json_schema(),
        "handler": map_variants_to_clinical,
        "input_model": MapVariantsToClinicalInput,
    },
}


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "clinical-data"}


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

    uvicorn.run(app, host="0.0.0.0", port=8120)
