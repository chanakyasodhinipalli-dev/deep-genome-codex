"""REDCap API client for clinical data exchange.

Provides typed access to the REDCap REST API for exporting records,
metadata, and files, as well as importing records into REDCap projects.
"""

from __future__ import annotations

from typing import Any

import httpx
import structlog

logger = structlog.get_logger(__name__)


class REDCapClient:
    """Client for the REDCap API (v10+).

    All methods use the REDCap API token for authentication and
    communicate via ``application/x-www-form-urlencoded`` POST requests
    as required by the REDCap API specification.
    """

    def __init__(self, api_url: str, token: str, timeout: float = 30.0) -> None:
        self.api_url = api_url.rstrip("/")
        self.token = token
        self.timeout = timeout
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(timeout=self.timeout)
        return self._client

    async def close(self) -> None:
        """Close the underlying HTTP client."""
        if self._client and not self._client.is_closed:
            await self._client.aclose()
            self._client = None

    async def _post(self, data: dict[str, Any]) -> Any:
        """Execute a REDCap API call and return parsed JSON/text."""
        client = await self._get_client()
        data["token"] = self.token
        data.setdefault("format", "json")
        data.setdefault("returnFormat", "json")

        resp = await client.post(
            self.api_url,
            data=data,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        resp.raise_for_status()

        content_type = resp.headers.get("content-type", "")
        if "json" in content_type:
            return resp.json()
        return resp.text

    # ── Export Records ────────────────────────────────────────────────

    async def export_records(
        self,
        project_id: str,
        forms: list[str] | None = None,
        events: list[str] | None = None,
        filter_logic: str = "",
    ) -> list[dict]:
        """Export records from a REDCap project.

        Parameters
        ----------
        project_id:
            Not used directly (the token is project-scoped) but retained
            for interface consistency and logging.
        forms:
            Specific instruments/form names to include.
        events:
            Specific event names (longitudinal projects).
        filter_logic:
            REDCap filter logic expression (e.g., ``[age] >= 18``).
        """
        logger.info(
            "redcap_export_records",
            project_id=project_id,
            forms=forms,
            events=events,
        )

        data: dict[str, Any] = {
            "content": "record",
            "type": "flat",
        }

        if forms:
            for i, form in enumerate(forms):
                data[f"forms[{i}]"] = form
        if events:
            for i, event in enumerate(events):
                data[f"events[{i}]"] = event
        if filter_logic:
            data["filterLogic"] = filter_logic

        result = await self._post(data)
        records = result if isinstance(result, list) else []
        logger.info("redcap_records_exported", count=len(records))
        return records

    # ── Export Metadata ───────────────────────────────────────────────

    async def export_metadata(self, project_id: str) -> list[dict]:
        """Export the data dictionary (metadata) for a REDCap project.

        Returns a list of field definitions including field_name,
        field_type, field_label, choices, branching_logic, etc.
        """
        logger.info("redcap_export_metadata", project_id=project_id)

        data: dict[str, Any] = {
            "content": "metadata",
        }
        result = await self._post(data)
        metadata = result if isinstance(result, list) else []
        logger.info("redcap_metadata_exported", fields=len(metadata))
        return metadata

    # ── Import Records ────────────────────────────────────────────────

    async def import_records(
        self, project_id: str, records: list[dict]
    ) -> dict:
        """Import records into a REDCap project.

        Parameters
        ----------
        project_id:
            For logging (token is project-scoped).
        records:
            List of record dictionaries to import.

        Returns
        -------
        dict
            REDCap import response with ``count`` of records imported.
        """
        import json

        logger.info(
            "redcap_import_records",
            project_id=project_id,
            count=len(records),
        )

        data: dict[str, Any] = {
            "content": "record",
            "type": "flat",
            "overwriteBehavior": "normal",
            "data": json.dumps(records),
        }

        result = await self._post(data)
        if isinstance(result, dict):
            logger.info("redcap_records_imported", count=result.get("count", 0))
            return result
        return {"count": 0, "raw_response": result}

    # ── Export File ───────────────────────────────────────────────────

    async def export_file(
        self, project_id: str, record: str, field: str
    ) -> bytes:
        """Export a file attachment from a REDCap record field.

        Returns the raw file bytes.
        """
        logger.info(
            "redcap_export_file",
            project_id=project_id,
            record=record,
            field=field,
        )

        client = await self._get_client()
        data = {
            "token": self.token,
            "content": "file",
            "action": "export",
            "record": record,
            "field": field,
            "returnFormat": "json",
        }

        resp = await client.post(
            self.api_url,
            data=data,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )
        resp.raise_for_status()
        return resp.content

    # ── Project Info ──────────────────────────────────────────────────

    async def get_project_info(self, project_id: str) -> dict:
        """Retrieve project-level settings and information.

        Returns a dictionary with project title, creation time,
        longitudinal flag, etc.
        """
        logger.info("redcap_get_project_info", project_id=project_id)

        data: dict[str, Any] = {
            "content": "project",
        }
        result = await self._post(data)
        if isinstance(result, dict):
            return result
        return {"raw_response": result}
