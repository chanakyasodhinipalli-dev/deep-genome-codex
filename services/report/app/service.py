"""Report service business logic."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from typing import Any

import anthropic
import boto3
import httpx
from sqlalchemy import delete, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from services.core.models import Report

from .config import ReportSettings
from .schemas import (
    ReportCitation,
    ReportCreateRequest,
    ReportDeleteResponse,
    ReportExportRequest,
    ReportExportResponse,
    ReportFigure,
    ReportFormat,
    ReportListResponse,
    ReportResponse,
    ReportSection,
    ReportSectionUpdateRequest,
    ReportStatus,
    ReportSummary,
    ReportTable,
    ReportTemplate,
    ReportUpdateRequest,
)


class ReportService:
    """Generates reports from agent workflow results."""

    def __init__(self, settings: ReportSettings) -> None:
        self.settings = settings
        self._s3_client: Any = None
        self._anthropic: anthropic.AsyncAnthropic | None = None

    def _get_s3_client(self) -> Any:
        if self._s3_client is None:
            self._s3_client = boto3.client(
                "s3",
                endpoint_url=self.settings.s3_endpoint,
                aws_access_key_id=self.settings.s3_access_key,
                aws_secret_access_key=self.settings.s3_secret_key,
                region_name=self.settings.s3_region,
            )
        return self._s3_client

    def _get_anthropic(self) -> anthropic.AsyncAnthropic:
        if self._anthropic is None:
            self._anthropic = anthropic.AsyncAnthropic(
                api_key=self.settings.anthropic_api_key,
            )
        return self._anthropic

    @staticmethod
    def _row_to_response(row: Report) -> ReportResponse:
        """Convert a DB model to a Pydantic response."""
        sections = None
        if row.sections:
            sections = [ReportSection(**s) for s in row.sections]

        figures: list[ReportFigure] = []
        if row.figures:
            figures = [ReportFigure(**f) for f in row.figures]

        tables: list[ReportTable] = []
        if row.tables:
            tables = [ReportTable(**t) for t in row.tables]

        citations: list[ReportCitation] = []
        if row.citations:
            citations = [ReportCitation(**c) for c in row.citations]

        return ReportResponse(
            id=row.id,
            org_id=row.org_id,
            project_id=row.project_id,
            workflow_id=row.workflow_id,
            title=row.title,
            template=row.template,
            format=row.format,
            content=row.content,
            sections=sections,
            figures=figures,
            tables=tables,
            citations=citations,
            s3_key=row.s3_key,
            status=row.status,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    @staticmethod
    def _row_to_summary(row: Report) -> ReportSummary:
        return ReportSummary(
            id=row.id,
            org_id=row.org_id,
            project_id=row.project_id,
            workflow_id=row.workflow_id,
            title=row.title,
            template=row.template,
            format=row.format,
            status=row.status,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    # ── Create ──────────────────────────────────────────────────────

    async def create_report(
        self, request: ReportCreateRequest, db: AsyncSession
    ) -> ReportResponse:
        """Create a new report record. If workflow_id is provided, trigger generation."""
        report = Report(
            org_id=request.org_id,
            project_id=request.project_id,
            workflow_id=request.workflow_id,
            title=request.title,
            template=request.template.value,
            format=request.format.value,
            status=ReportStatus.DRAFT.value,
        )
        db.add(report)
        await db.flush()

        # If a workflow is specified, immediately generate content
        if request.workflow_id:
            try:
                report.status = ReportStatus.GENERATING.value
                await db.flush()

                workflow_data = await self._fetch_workflow_results(request.workflow_id)
                content, sections, figures, tables, citations = await self._generate_report_content(
                    workflow_data=workflow_data,
                    title=request.title,
                    template=request.template,
                    include_figures=request.include_figures,
                    include_methodology=request.include_methodology,
                    custom_sections=request.custom_sections,
                    audience=request.audience,
                )

                report.content = content
                report.sections = [s.model_dump(mode="json") for s in sections]
                report.figures = [f.model_dump(mode="json") for f in figures]
                report.tables = [t.model_dump(mode="json") for t in tables]
                report.citations = [c.model_dump(mode="json") for c in citations]
                report.status = ReportStatus.COMPLETE.value

            except Exception as exc:
                report.status = ReportStatus.ERROR.value
                report.content = f"Report generation failed: {exc}"

        await db.flush()
        return self._row_to_response(report)

    # ── Generate ────────────────────────────────────────────────────

    async def generate_report(
        self, report_id: uuid.UUID, db: AsyncSession
    ) -> ReportResponse:
        """Trigger AI report generation for an existing draft report."""
        result = await db.execute(
            select(Report).where(Report.id == report_id)
        )
        report = result.scalar_one()

        if not report.workflow_id:
            raise ValueError("Cannot generate a report without an associated workflow")

        report.status = ReportStatus.GENERATING.value
        await db.flush()

        try:
            workflow_data = await self._fetch_workflow_results(report.workflow_id)
            content, sections, figures, tables, citations = await self._generate_report_content(
                workflow_data=workflow_data,
                title=report.title,
                template=ReportTemplate(report.template),
                include_figures=True,
                include_methodology=True,
                custom_sections=[],
                audience="scientific",
            )

            report.content = content
            report.sections = [s.model_dump(mode="json") for s in sections]
            report.figures = [f.model_dump(mode="json") for f in figures]
            report.tables = [t.model_dump(mode="json") for t in tables]
            report.citations = [c.model_dump(mode="json") for c in citations]
            report.status = ReportStatus.COMPLETE.value

        except Exception as exc:
            report.status = ReportStatus.ERROR.value
            report.content = f"Report generation failed: {exc}"

        await db.flush()
        return self._row_to_response(report)

    # ── CRUD ────────────────────────────────────────────────────────

    async def get_report(
        self, report_id: uuid.UUID, db: AsyncSession
    ) -> ReportResponse:
        """Get a single report by ID."""
        result = await db.execute(
            select(Report).where(Report.id == report_id)
        )
        row = result.scalar_one()
        return self._row_to_response(row)

    async def list_reports(
        self,
        project_id: uuid.UUID,
        db: AsyncSession,
        page: int = 1,
        page_size: int = 20,
    ) -> ReportListResponse:
        """List reports for a project with pagination."""
        offset = (page - 1) * page_size

        count_result = await db.execute(
            select(func.count()).select_from(Report).where(
                Report.project_id == project_id
            )
        )
        total = count_result.scalar_one()

        result = await db.execute(
            select(Report)
            .where(Report.project_id == project_id)
            .order_by(Report.created_at.desc())
            .offset(offset)
            .limit(page_size)
        )
        rows = result.scalars().all()

        return ReportListResponse(
            items=[self._row_to_summary(r) for r in rows],
            total=total,
            page=page,
            page_size=page_size,
        )

    async def update_report(
        self, report_id: uuid.UUID, data: ReportUpdateRequest, db: AsyncSession
    ) -> ReportResponse:
        """Update report title, content, or sections."""
        update_values: dict[str, Any] = {}
        if data.title is not None:
            update_values["title"] = data.title
        if data.content is not None:
            update_values["content"] = data.content
        if data.sections is not None:
            update_values["sections"] = [s.model_dump(mode="json") for s in data.sections]

        if update_values:
            await db.execute(
                update(Report)
                .where(Report.id == report_id)
                .values(**update_values)
            )

        return await self.get_report(report_id, db)

    async def update_section(
        self, report_id: uuid.UUID, data: ReportSectionUpdateRequest, db: AsyncSession
    ) -> ReportResponse:
        """Update an individual section in a report by index."""
        result = await db.execute(
            select(Report).where(Report.id == report_id)
        )
        report = result.scalar_one()

        current_sections: list[dict] = report.sections or []
        if data.section_index >= len(current_sections):
            raise ValueError(
                f"Section index {data.section_index} out of range "
                f"(report has {len(current_sections)} sections)"
            )

        section = current_sections[data.section_index]
        if data.title is not None:
            section["title"] = data.title
        if data.content is not None:
            section["content"] = data.content

        await db.execute(
            update(Report)
            .where(Report.id == report_id)
            .values(sections=current_sections)
        )

        return await self.get_report(report_id, db)

    async def delete_report(
        self, report_id: uuid.UUID, db: AsyncSession
    ) -> ReportDeleteResponse:
        """Delete a report and its S3 files."""
        result = await db.execute(
            select(Report).where(Report.id == report_id)
        )
        report = result.scalar_one()

        # Delete S3 object if exists
        if report.s3_key:
            s3 = self._get_s3_client()
            try:
                s3.delete_object(
                    Bucket=self.settings.s3_bucket_reports,
                    Key=report.s3_key,
                )
            except Exception:
                pass

        await db.execute(
            delete(Report).where(Report.id == report_id)
        )

        return ReportDeleteResponse(report_id=report_id)

    # ── Export ──────────────────────────────────────────────────────

    async def export_report(
        self,
        report_id: uuid.UUID,
        export_request: ReportExportRequest,
        db: AsyncSession,
    ) -> ReportExportResponse:
        """Render a report to the requested format and return a download URL."""
        result = await db.execute(
            select(Report).where(Report.id == report_id)
        )
        report = result.scalar_one()

        if not report.content and not report.sections:
            raise ValueError("Report has no content to export")

        # Build markdown from content + sections
        markdown_content = self._build_markdown(report)

        # Render to target format
        if export_request.format == ReportFormat.MARKDOWN:
            file_content = markdown_content
            content_type = "text/markdown"
            extension = "md"
        elif export_request.format == ReportFormat.HTML:
            file_content = self._render_html(report.title, markdown_content, report.sections or [])
            content_type = "text/html"
            extension = "html"
        else:
            # PDF and DOCX: store as markdown; in production use WeasyPrint / python-docx
            file_content = markdown_content
            content_type = "text/markdown"
            extension = "md"

        file_bytes = file_content.encode("utf-8")
        s3_key = f"{self.settings.report_storage_prefix}/{report_id}/report.{extension}"

        s3 = self._get_s3_client()
        s3.put_object(
            Bucket=self.settings.s3_bucket_reports,
            Key=s3_key,
            Body=file_bytes,
            ContentType=content_type,
        )

        # Update the report record with the S3 key
        await db.execute(
            update(Report)
            .where(Report.id == report_id)
            .values(s3_key=s3_key)
        )

        presigned_url = s3.generate_presigned_url(
            "get_object",
            Params={
                "Bucket": self.settings.s3_bucket_reports,
                "Key": s3_key,
            },
            ExpiresIn=self.settings.report_download_expiry_seconds,
        )

        filename = f"{report.title.replace(' ', '_')}.{extension}"

        return ReportExportResponse(
            report_id=report_id,
            download_url=presigned_url,
            filename=filename,
            format=export_request.format,
            size_bytes=len(file_bytes),
            expires_in_seconds=self.settings.report_download_expiry_seconds,
        )

    # ── Internal helpers ────────────────────────────────────────────

    async def _fetch_workflow_results(self, workflow_id: uuid.UUID) -> dict[str, Any]:
        """Fetch workflow results from the agent orchestrator service."""
        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.get(
                f"{self.settings.agent_orchestrator_url}/api/v1/agents/workflows/{workflow_id}"
            )
            resp.raise_for_status()
            return resp.json()

    async def _generate_report_content(
        self,
        workflow_data: dict[str, Any],
        title: str,
        template: ReportTemplate,
        include_figures: bool,
        include_methodology: bool,
        custom_sections: list[str],
        audience: str,
    ) -> tuple[str, list[ReportSection], list[ReportFigure], list[ReportTable], list[ReportCitation]]:
        """Use Claude to synthesize workflow results into a structured report.

        Returns (markdown_content, sections, figures, tables, citations).
        """
        client = self._get_anthropic()

        template_guidance = {
            ReportTemplate.DEFAULT: "Generate a standard scientific report with Abstract, Introduction, Methods, Results, Discussion, and Conclusions.",
            ReportTemplate.STANDARD: "Generate a standard scientific report with Abstract, Introduction, Methods, Results, Discussion, and Conclusions.",
            ReportTemplate.PUBLICATION: "Generate a publication-ready manuscript following Nature journal formatting guidelines.",
            ReportTemplate.EXECUTIVE: "Generate a concise executive summary focused on key findings and actionable insights.",
            ReportTemplate.TECHNICAL: "Generate a detailed technical report with full methodology, parameters, and raw data summaries.",
        }

        prompt = (
            f"Generate a {audience}-audience research report titled '{title}'.\n\n"
            f"Template style: {template_guidance.get(template, template_guidance[ReportTemplate.STANDARD])}\n\n"
            f"Workflow results:\n{json.dumps(workflow_data, indent=2)}\n\n"
            f"{'Include a Methods section detailing the computational approaches used.' if include_methodology else ''}\n"
            f"{'Include figure descriptions and data visualization recommendations.' if include_figures else ''}\n"
            f"{'Additional sections to include: ' + ', '.join(custom_sections) if custom_sections else ''}\n\n"
            "Output the report as a JSON object with this schema:\n"
            '{\n'
            '  "abstract": "...",\n'
            '  "sections": [{"title": "...", "content": "...", "order": 1, "section_type": "text"}],\n'
            '  "figures": [{"caption": "...", "alt_text": "...", "source": "..."}],\n'
            '  "tables": [{"caption": "...", "headers": ["..."], "rows": [["..."]]}],\n'
            '  "citations": [{"key": "ref1", "authors": "...", "title": "...", "journal": "...", "year": 2025}]\n'
            '}\n'
        )

        response = await client.messages.create(
            model=self.settings.anthropic_model,
            max_tokens=self.settings.report_max_tokens,
            system=self.settings.report_system_prompt,
            messages=[{"role": "user", "content": prompt}],
        )

        response_text = response.content[0].text

        # Parse JSON from Claude response
        try:
            json_start = response_text.find("{")
            json_end = response_text.rfind("}") + 1
            if json_start >= 0 and json_end > json_start:
                report_data = json.loads(response_text[json_start:json_end])
            else:
                report_data = {"abstract": response_text, "sections": [], "figures": [], "tables": [], "citations": []}
        except json.JSONDecodeError:
            report_data = {"abstract": response_text, "sections": [], "figures": [], "tables": [], "citations": []}

        # Build sections
        sections = [
            ReportSection(
                title=s.get("title", ""),
                content=s.get("content", ""),
                order=s.get("order", i),
                section_type=s.get("section_type", "text"),
            )
            for i, s in enumerate(report_data.get("sections", []))
        ]

        # Build figures
        figures = [
            ReportFigure(
                caption=f.get("caption", ""),
                image_url=f.get("image_url"),
                alt_text=f.get("alt_text"),
                source=f.get("source"),
            )
            for f in report_data.get("figures", [])
        ]

        # Build tables
        tables = [
            ReportTable(
                caption=t.get("caption", ""),
                headers=t.get("headers", []),
                rows=t.get("rows", []),
                footnotes=t.get("footnotes", []),
            )
            for t in report_data.get("tables", [])
        ]

        # Build citations
        citations = [
            ReportCitation(
                key=c.get("key", f"ref{i}"),
                authors=c.get("authors", ""),
                title=c.get("title", ""),
                journal=c.get("journal"),
                year=c.get("year"),
                doi=c.get("doi"),
                url=c.get("url"),
            )
            for i, c in enumerate(report_data.get("citations", []))
        ]

        # Build full markdown content
        parts: list[str] = [f"# {title}\n"]
        abstract = report_data.get("abstract")
        if abstract:
            parts.append(f"## Abstract\n\n{abstract}\n")
        for section in sorted(sections, key=lambda s: s.order):
            parts.append(f"## {section.title}\n\n{section.content}\n")
        if citations:
            parts.append("## References\n")
            for i, cit in enumerate(citations, 1):
                ref_parts = [cit.authors, f'"{cit.title}"']
                if cit.journal:
                    ref_parts.append(cit.journal)
                if cit.year:
                    ref_parts.append(str(cit.year))
                if cit.doi:
                    ref_parts.append(f"doi:{cit.doi}")
                parts.append(f"{i}. {', '.join(ref_parts)}")
            parts.append("")

        markdown = "\n".join(parts)

        return markdown, sections, figures, tables, citations

    @staticmethod
    def _build_markdown(report: Report) -> str:
        """Build markdown from a report record."""
        parts: list[str] = [f"# {report.title}\n"]

        if report.content:
            parts.append(report.content)

        if report.sections:
            for section_data in sorted(report.sections, key=lambda s: s.get("order", 0)):
                parts.append(f"## {section_data.get('title', '')}\n\n{section_data.get('content', '')}\n")

        if report.citations:
            parts.append("## References\n")
            for i, cit in enumerate(report.citations, 1):
                authors = cit.get("authors", "")
                title_text = cit.get("title", "")
                parts.append(f'{i}. {authors}, "{title_text}"')
            parts.append("")

        return "\n".join(parts)

    @staticmethod
    def _render_html(title: str, markdown_content: str, sections: list[dict]) -> str:
        """Render report content to HTML."""
        sections_html = ""

        for section_data in sorted(sections, key=lambda s: s.get("order", 0)):
            sections_html += (
                f"<section><h2>{section_data.get('title', '')}</h2>"
                f"<div>{section_data.get('content', '')}</div></section>\n"
            )

        return (
            "<!DOCTYPE html>\n<html lang='en'>\n<head>\n"
            f"<meta charset='utf-8'>\n<title>{title}</title>\n"
            "<style>body{font-family:Georgia,serif;max-width:800px;margin:0 auto;padding:2em;}"
            "h1{border-bottom:2px solid #333;}h2{color:#2c5282;margin-top:2em;}"
            "section{margin-bottom:1.5em;}table{border-collapse:collapse;width:100%;}"
            "th,td{border:1px solid #ddd;padding:8px;text-align:left;}"
            "th{background-color:#2c5282;color:white;}</style>\n</head>\n<body>\n"
            f"<h1>{title}</h1>\n{sections_html}</body>\n</html>"
        )
