"""FHIR R4 client for clinical data import.

Provides authenticated access to FHIR R4 endpoints for patient
demographics, conditions, medications, observations, and genomic
reports (MolecularSequence, DiagnosticReport).
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Any

import httpx
import structlog

from .schemas import FHIRImportResponse, FHIRPatientSummary

logger = structlog.get_logger(__name__)


class FHIRClient:
    """Client for FHIR R4 REST APIs with OAuth2 client-credentials auth."""

    def __init__(
        self,
        endpoint: str,
        client_id: str,
        client_secret: str,
        timeout: float = 30.0,
    ) -> None:
        self.endpoint = endpoint.rstrip("/")
        self.client_id = client_id
        self.client_secret = client_secret
        self.timeout = timeout
        self._token: str | None = None
        self._token_expiry: float = 0.0
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                base_url=self.endpoint,
                timeout=self.timeout,
            )
        return self._client

    async def close(self) -> None:
        """Close the underlying HTTP client."""
        if self._client and not self._client.is_closed:
            await self._client.aclose()
            self._client = None

    # ── Authentication ────────────────────────────────────────────────

    async def authenticate(self) -> str:
        """Obtain an OAuth2 access token using client credentials.

        Caches the token and refreshes when expired. Returns the
        Bearer token string.
        """
        import time

        now = time.monotonic()
        if self._token and now < self._token_expiry:
            return self._token

        token_url = f"{self.endpoint}/auth/token"
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            resp = await client.post(
                token_url,
                data={
                    "grant_type": "client_credentials",
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "scope": "system/*.read",
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            )
            resp.raise_for_status()
            data = resp.json()
            self._token = data["access_token"]
            self._token_expiry = now + data.get("expires_in", 3600) - 60
            logger.info("fhir_authenticated", endpoint=self.endpoint)
            return self._token

    async def _auth_headers(self) -> dict[str, str]:
        token = await self.authenticate()
        return {
            "Authorization": f"Bearer {token}",
            "Accept": "application/fhir+json",
        }

    # ── Patient search / retrieval ────────────────────────────────────

    async def search_patients(
        self, params: dict[str, str] | None = None
    ) -> list[FHIRPatientSummary]:
        """Search for patients matching the given FHIR search parameters."""
        client = await self._get_client()
        headers = await self._auth_headers()

        resp = await client.get("/Patient", params=params or {}, headers=headers)
        resp.raise_for_status()
        bundle = resp.json()

        patients: list[FHIRPatientSummary] = []
        for entry in bundle.get("entry", []):
            resource = entry.get("resource", {})
            patient_id = resource.get("id", "")
            patients.append(
                await self._build_patient_summary(patient_id, resource)
            )

        logger.info("fhir_patients_found", count=len(patients))
        return patients

    async def get_patient(self, patient_id: str) -> FHIRPatientSummary:
        """Retrieve a single patient by FHIR resource ID."""
        client = await self._get_client()
        headers = await self._auth_headers()

        resp = await client.get(f"/Patient/{patient_id}", headers=headers)
        resp.raise_for_status()
        resource = resp.json()

        return await self._build_patient_summary(patient_id, resource)

    async def _build_patient_summary(
        self, patient_id: str, resource: dict[str, Any]
    ) -> FHIRPatientSummary:
        """Build a FHIRPatientSummary from a Patient resource and related data."""
        demographics = {
            "gender": resource.get("gender", ""),
            "birth_date": resource.get("birthDate", ""),
        }
        if resource.get("extension"):
            for ext in resource["extension"]:
                url = ext.get("url", "")
                if "us-core-race" in url:
                    demographics["race"] = ext.get("valueString", "")
                elif "us-core-ethnicity" in url:
                    demographics["ethnicity"] = ext.get("valueString", "")

        conditions = await self.search_conditions(patient_id)
        observations = await self.search_observations(patient_id)
        genomic_refs = await self.search_genomic_reports(patient_id)

        return FHIRPatientSummary(
            patient_id=patient_id,
            demographics=demographics,
            conditions=conditions,
            medications=[],
            observations=observations,
            genomic_data_refs=[str(ref) for ref in genomic_refs],
        )

    # ── Observations ──────────────────────────────────────────────────

    async def search_observations(
        self,
        patient_id: str,
        category: str | None = None,
        code: str | None = None,
    ) -> list[dict]:
        """Search observations for a patient by optional category and code."""
        client = await self._get_client()
        headers = await self._auth_headers()

        params: dict[str, str] = {"patient": patient_id}
        if category:
            params["category"] = category
        if code:
            params["code"] = code

        resp = await client.get("/Observation", params=params, headers=headers)
        resp.raise_for_status()
        bundle = resp.json()

        observations: list[dict] = []
        for entry in bundle.get("entry", []):
            res = entry.get("resource", {})
            code_text = ""
            if res.get("code", {}).get("coding"):
                code_text = res["code"]["coding"][0].get("display", "")
            value = res.get("valueQuantity", {}).get("value")
            unit = res.get("valueQuantity", {}).get("unit", "")

            observations.append({
                "id": res.get("id", ""),
                "code": code_text,
                "value": value,
                "unit": unit,
                "effective_date": res.get("effectiveDateTime", ""),
                "status": res.get("status", ""),
            })

        return observations

    # ── Conditions ────────────────────────────────────────────────────

    async def search_conditions(self, patient_id: str) -> list[dict]:
        """Search active conditions for a patient."""
        client = await self._get_client()
        headers = await self._auth_headers()

        resp = await client.get(
            "/Condition",
            params={"patient": patient_id, "clinical-status": "active"},
            headers=headers,
        )
        resp.raise_for_status()
        bundle = resp.json()

        conditions: list[dict] = []
        for entry in bundle.get("entry", []):
            res = entry.get("resource", {})
            code_text = ""
            if res.get("code", {}).get("coding"):
                code_text = res["code"]["coding"][0].get("display", "")
            conditions.append({
                "id": res.get("id", ""),
                "code": code_text,
                "onset_date": res.get("onsetDateTime", ""),
                "status": res.get("clinicalStatus", {})
                .get("coding", [{}])[0]
                .get("code", ""),
            })

        return conditions

    # ── Genomic Reports ───────────────────────────────────────────────

    async def search_genomic_reports(self, patient_id: str) -> list[str]:
        """Search for MolecularSequence and DiagnosticReport resources.

        Returns a list of resource reference strings.
        """
        client = await self._get_client()
        headers = await self._auth_headers()
        refs: list[str] = []

        # MolecularSequence
        try:
            resp = await client.get(
                "/MolecularSequence",
                params={"patient": patient_id},
                headers=headers,
            )
            resp.raise_for_status()
            for entry in resp.json().get("entry", []):
                res_id = entry.get("resource", {}).get("id", "")
                if res_id:
                    refs.append(f"MolecularSequence/{res_id}")
        except httpx.HTTPError:
            logger.debug("no_molecular_sequences", patient_id=patient_id)

        # DiagnosticReport (genetics category)
        try:
            resp = await client.get(
                "/DiagnosticReport",
                params={"patient": patient_id, "category": "GE"},
                headers=headers,
            )
            resp.raise_for_status()
            for entry in resp.json().get("entry", []):
                res_id = entry.get("resource", {}).get("id", "")
                if res_id:
                    refs.append(f"DiagnosticReport/{res_id}")
        except httpx.HTTPError:
            logger.debug("no_diagnostic_reports", patient_id=patient_id)

        return refs

    # ── Cohort Import ─────────────────────────────────────────────────

    async def import_cohort_data(
        self, cohort_criteria: dict[str, Any]
    ) -> FHIRImportResponse:
        """Import patient data matching cohort criteria from the FHIR endpoint.

        Searches patients, then fetches all related resources (conditions,
        observations, genomic reports) for each matched patient.
        """
        now = datetime.now(UTC)
        errors: list[str] = []
        resource_breakdown: dict[str, int] = {}
        imported_count = 0

        search_params: dict[str, str] = {}
        if cohort_criteria.get("gender"):
            search_params["gender"] = cohort_criteria["gender"]
        if cohort_criteria.get("birthdate_gte"):
            search_params["birthdate"] = f"ge{cohort_criteria['birthdate_gte']}"
        if cohort_criteria.get("condition_code"):
            search_params["_has:Condition:patient:code"] = cohort_criteria[
                "condition_code"
            ]

        try:
            patients = await self.search_patients(search_params)
            resource_breakdown["Patient"] = len(patients)

            total_conditions = 0
            total_observations = 0
            total_genomic_refs = 0

            for patient in patients:
                total_conditions += len(patient.conditions)
                total_observations += len(patient.observations)
                total_genomic_refs += len(patient.genomic_data_refs)

            resource_breakdown["Condition"] = total_conditions
            resource_breakdown["Observation"] = total_observations
            resource_breakdown["GenomicReport"] = total_genomic_refs

            imported_count = sum(resource_breakdown.values())

        except httpx.HTTPError as exc:
            errors.append(f"FHIR import failed: {exc}")
            logger.error("fhir_import_error", error=str(exc))

        return FHIRImportResponse(
            imported_count=imported_count,
            resource_breakdown=resource_breakdown,
            errors=errors,
            imported_at=now,
        )

    # ── Research Study ────────────────────────────────────────────────

    async def create_research_study(self, trial_data: dict[str, Any]) -> str:
        """Create a FHIR ResearchStudy resource for the trial.

        Returns the resource ID of the created ResearchStudy.
        """
        client = await self._get_client()
        headers = await self._auth_headers()
        headers["Content-Type"] = "application/fhir+json"

        research_study = {
            "resourceType": "ResearchStudy",
            "identifier": [
                {
                    "system": "https://clinicaltrials.gov",
                    "value": trial_data.get("trial_id", ""),
                }
            ],
            "title": trial_data.get("title", ""),
            "status": "active",
            "phase": {
                "coding": [
                    {
                        "system": "http://terminology.hl7.org/CodeSystem/research-study-phase",
                        "code": trial_data.get("phase", ""),
                    }
                ]
            },
            "condition": [
                {
                    "text": trial_data.get("indication", ""),
                }
            ],
            "description": trial_data.get("description", ""),
            "sponsor": {
                "display": trial_data.get("sponsor", ""),
            },
            "principalInvestigator": {
                "display": trial_data.get("principal_investigator", ""),
            },
        }

        resp = await client.post(
            "/ResearchStudy", json=research_study, headers=headers
        )
        resp.raise_for_status()
        resource_id = resp.json().get("id", "")
        logger.info("fhir_research_study_created", resource_id=resource_id)
        return resource_id
