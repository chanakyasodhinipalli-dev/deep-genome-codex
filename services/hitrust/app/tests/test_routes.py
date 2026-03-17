"""Tests for HITRUST CSF compliance service routes."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from services.hitrust.app.main import app
from services.hitrust.app.schemas import (
    AssessmentResponse,
    ComplianceDashboard,
    ControlMappingListResponse,
    ControlMappingResponse,
    ControlsByStatus,
    DomainSummary,
    EvidenceCollectionResponse,
    GapAnalysisEntry,
    GapAnalysisResponse,
    HITRUSTComplianceReport,
    HITRUSTControlStatus,
    MaturityDistribution,
    RemediationPlanEntry,
    RemediationPlanResponse,
    ReportSection,
)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def client() -> AsyncClient:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac


# ── Test Fixtures ─────────────────────────────────────────────────────

_ORG_ID = uuid.uuid4()
_ASSESSMENT_ID = uuid.uuid4()
_MAPPING_ID = uuid.uuid4()
_NOW = datetime.now(UTC)


def _mock_jwt_payload() -> MagicMock:
    """Return a mock JWTPayload with admin role."""
    payload = MagicMock()
    payload.sub = "auth0|testuser"
    payload.email = "test@aimed.ai"
    payload.org_id = str(_ORG_ID)
    payload.permissions = ["admin", "owner"]
    payload.exp = int((_NOW + timedelta(hours=1)).timestamp())
    payload.iat = int(_NOW.timestamp())
    payload.iss = "https://test.auth0.com/"
    payload.aud = "https://api.deepgenome.ai"
    return payload


def _sample_assessment_response() -> AssessmentResponse:
    return AssessmentResponse(
        id=_ASSESSMENT_ID,
        org_id=_ORG_ID,
        assessment_type="r2",
        status="draft",
        csf_version="11.3",
        assessor_org="Test Assessor Inc.",
        assessor_contact_email="assessor@test.com",
        scope_description="Deep Genome Research SaaS platform",
        facility_count=1,
        target_certification_date=_NOW + timedelta(days=180),
        certification_date=None,
        expiry_date=None,
        total_controls=72,
        assessed_controls=0,
        compliant_controls=0,
        created_at=_NOW,
        updated_at=_NOW,
    )


def _sample_control_mapping_response() -> ControlMappingResponse:
    return ControlMappingResponse(
        id=_MAPPING_ID,
        assessment_id=_ASSESSMENT_ID,
        org_id=_ORG_ID,
        domain_id="01",
        domain_name="Information Protection Program",
        control_ref="01.a",
        control_name="Information Security Policy Document",
        control_objective="Establish and publish an information security policy.",
        implementation_group=1,
        status="not_assessed",
        maturity_level=None,
        implementation_notes=None,
        evidence_description=None,
        evidence_artifacts=None,
        remediation_deadline=None,
        assigned_to=None,
        risk_score=None,
        created_at=_NOW,
        updated_at=_NOW,
    )


def _sample_dashboard() -> ComplianceDashboard:
    return ComplianceDashboard(
        org_id=_ORG_ID,
        assessment_id=_ASSESSMENT_ID,
        assessment_type="r2",
        csf_version="11.3",
        overall_score=45.5,
        controls_by_status=ControlsByStatus(
            not_assessed=30,
            in_progress=10,
            compliant=20,
            non_compliant=8,
            partially_compliant=4,
            not_applicable=0,
        ),
        maturity_distribution=MaturityDistribution(
            level_1_policy=5,
            level_2_procedure=8,
            level_3_implemented=10,
            level_4_measured=3,
            level_5_managed=2,
            unassessed=44,
        ),
        gaps_count=12,
        critical_gaps=2,
        total_controls=72,
        assessed_controls=42,
        domains_summary=[
            DomainSummary(
                domain_id="01",
                domain_name="Information Protection Program",
                total_controls=4,
                compliant_controls=2,
                non_compliant_controls=1,
                compliance_percentage=50.0,
            ),
        ],
        last_updated_at=_NOW,
    )


def _sample_remediation_plan() -> RemediationPlanResponse:
    return RemediationPlanResponse(
        org_id=_ORG_ID,
        assessment_id=_ASSESSMENT_ID,
        total_items=2,
        critical_items=1,
        high_items=1,
        medium_items=0,
        low_items=0,
        total_estimated_hours=120,
        entries=[
            RemediationPlanEntry(
                control_mapping_id=_MAPPING_ID,
                domain_id="01",
                domain_name="Information Protection Program",
                control_ref="01.a",
                control_name="Information Security Policy Document",
                current_status="non_compliant",
                current_maturity=None,
                target_maturity="3_implemented",
                gap_severity="high",
                risk_score=75.0,
                remediation_deadline=_NOW + timedelta(days=30),
                assigned_to="security@aimed.ai",
                recommended_actions=[
                    "Draft and publish an information security policy document",
                    "Assign an information security officer with defined responsibilities",
                ],
                estimated_effort_hours=40,
                days_until_deadline=30,
            ),
        ],
        generated_at=_NOW,
    )


def _sample_gap_analysis() -> GapAnalysisResponse:
    return GapAnalysisResponse(
        org_id=_ORG_ID,
        assessment_id=_ASSESSMENT_ID,
        csf_version="11.3",
        total_gaps=3,
        critical_gaps=1,
        high_gaps=1,
        medium_gaps=1,
        low_gaps=0,
        overall_risk_rating="Critical",
        entries=[
            GapAnalysisEntry(
                control_mapping_id=_MAPPING_ID,
                domain_id="01",
                domain_name="Information Protection Program",
                control_ref="01.a",
                control_name="Information Security Policy Document",
                current_status="non_compliant",
                current_maturity=None,
                required_maturity="3_implemented",
                gap_severity="high",
                risk_score=75.0,
                gap_description="Control 01.a is non-compliant.",
                regulatory_references=["NIST CSF ID.GV-1", "HIPAA §164.308(a)(1)"],
                impact_if_unresolved="Increased regulatory risk.",
            ),
        ],
        analyzed_at=_NOW,
    )


def _sample_evidence_response() -> EvidenceCollectionResponse:
    return EvidenceCollectionResponse(
        id=uuid.uuid4(),
        control_mapping_id=_MAPPING_ID,
        evidence_type="policy_document",
        source_system="manual",
        description="Information security policy document v2.1",
        collector_email="security@aimed.ai",
        artifact_url="s3://dgr-hitrust/evidence/policy-v2.1.pdf",
        collection_status="collected",
        validation_status="pending_review",
        collected_at=_NOW,
        auto_collected=False,
    )


def _sample_compliance_report() -> HITRUSTComplianceReport:
    return HITRUSTComplianceReport(
        id=uuid.uuid4(),
        org_id=_ORG_ID,
        assessment_id=_ASSESSMENT_ID,
        report_title="HITRUST CSF v11.3 Compliance Report",
        csf_version="11.3",
        assessment_type="r2",
        overall_score=45.5,
        overall_status="Below Expectations",
        executive_summary="This report presents the findings of the HITRUST assessment.",
        scope_description="Deep Genome Research SaaS platform",
        methodology="Assessment conducted per HITRUST CSF v11.3 methodology.",
        sections=[
            ReportSection(
                section_title="Executive Summary",
                section_content="Summary content.",
                controls_referenced=[],
            ),
        ],
        domains_summary=[
            DomainSummary(
                domain_id="01",
                domain_name="Information Protection Program",
                total_controls=4,
                compliant_controls=2,
                non_compliant_controls=1,
                compliance_percentage=50.0,
            ),
        ],
        total_controls=72,
        compliant_controls=20,
        non_compliant_controls=8,
        partially_compliant_controls=4,
        not_assessed_controls=30,
        critical_findings=["2 controls have critical risk scores (>=80)."],
        recommendations=["Prioritize remediation of critical gaps."],
        generated_at=_NOW,
        generated_by="DGR HITRUST Compliance Service",
    )


# ── Health / Readiness Tests ──────────────────────────────────────────


@pytest.mark.anyio
async def test_health_endpoint(client: AsyncClient) -> None:
    """Health endpoint should return 200 with service info."""
    response = await client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["service"] == "hitrust"
    assert data["status"] == "healthy"


@pytest.mark.anyio
async def test_ready_endpoint(client: AsyncClient) -> None:
    """Readiness endpoint should return 200."""
    response = await client.get("/ready")
    assert response.status_code == 200


# ── Authentication Tests ──────────────────────────────────────────────


@pytest.mark.anyio
async def test_create_assessment_requires_auth(client: AsyncClient) -> None:
    """POST /assessments should require authentication."""
    response = await client.post(
        "/api/v1/hitrust/assessments",
        json={"assessment_type": "r2"},
    )
    assert response.status_code == 403


@pytest.mark.anyio
async def test_get_assessment_requires_auth(client: AsyncClient) -> None:
    """GET /assessments should require authentication."""
    response = await client.get("/api/v1/hitrust/assessments")
    assert response.status_code == 403


@pytest.mark.anyio
async def test_update_assessment_requires_auth(client: AsyncClient) -> None:
    """PUT /assessments should require authentication."""
    response = await client.put(
        "/api/v1/hitrust/assessments",
        json={"status": "in_progress"},
    )
    assert response.status_code == 403


@pytest.mark.anyio
async def test_list_controls_requires_auth(client: AsyncClient) -> None:
    """GET /assessments/{id}/controls should require authentication."""
    response = await client.get(
        f"/api/v1/hitrust/assessments/{_ASSESSMENT_ID}/controls",
    )
    assert response.status_code == 403


@pytest.mark.anyio
async def test_update_control_requires_auth(client: AsyncClient) -> None:
    """PUT /controls/{id} should require authentication."""
    response = await client.put(
        f"/api/v1/hitrust/controls/{_MAPPING_ID}",
        json={"status": "compliant"},
    )
    assert response.status_code == 403


@pytest.mark.anyio
async def test_dashboard_requires_auth(client: AsyncClient) -> None:
    """GET /dashboard should require authentication."""
    response = await client.get("/api/v1/hitrust/dashboard")
    assert response.status_code == 403


@pytest.mark.anyio
async def test_remediation_plan_requires_auth(client: AsyncClient) -> None:
    """GET /remediation-plan should require authentication."""
    response = await client.get("/api/v1/hitrust/remediation-plan")
    assert response.status_code == 403


@pytest.mark.anyio
async def test_generate_report_requires_auth(client: AsyncClient) -> None:
    """POST /reports/generate should require authentication."""
    response = await client.post("/api/v1/hitrust/reports/generate")
    assert response.status_code == 403


@pytest.mark.anyio
async def test_collect_evidence_requires_auth(client: AsyncClient) -> None:
    """POST /controls/{id}/evidence should require authentication."""
    response = await client.post(
        f"/api/v1/hitrust/controls/{_MAPPING_ID}/evidence",
        json={
            "evidence_type": "policy_document",
            "description": "Test evidence",
            "collector_email": "test@test.com",
        },
    )
    assert response.status_code == 403


@pytest.mark.anyio
async def test_gap_analysis_requires_auth(client: AsyncClient) -> None:
    """GET /gap-analysis should require authentication."""
    response = await client.get("/api/v1/hitrust/gap-analysis")
    assert response.status_code == 403


# ── Authenticated Route Tests ─────────────────────────────────────────


@pytest.mark.anyio
async def test_create_assessment_success(client: AsyncClient) -> None:
    """POST /assessments should create an assessment when authenticated."""
    mock_response = _sample_assessment_response()

    with (
        patch(
            "services.hitrust.app.routes.get_current_user",
            return_value=_mock_jwt_payload(),
        ),
        patch(
            "services.hitrust.app.routes._hitrust_service.create_assessment",
            new_callable=AsyncMock,
            return_value=mock_response,
        ) as mock_create,
    ):
        response = await client.post(
            "/api/v1/hitrust/assessments",
            json={
                "assessment_type": "r2",
                "assessor_org": "Test Assessor Inc.",
                "assessor_contact_email": "assessor@test.com",
                "scope_description": "Deep Genome Research SaaS platform",
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["assessment_type"] == "r2"
        assert data["status"] == "draft"
        assert data["csf_version"] == "11.3"
        assert data["total_controls"] == 72
        mock_create.assert_called_once()


@pytest.mark.anyio
async def test_get_assessment_success(client: AsyncClient) -> None:
    """GET /assessments should return the current assessment."""
    mock_response = _sample_assessment_response()

    with (
        patch(
            "services.hitrust.app.routes.get_current_user",
            return_value=_mock_jwt_payload(),
        ),
        patch(
            "services.hitrust.app.routes._hitrust_service.get_assessment",
            new_callable=AsyncMock,
            return_value=mock_response,
        ) as mock_get,
    ):
        response = await client.get("/api/v1/hitrust/assessments")
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == str(_ASSESSMENT_ID)
        assert data["org_id"] == str(_ORG_ID)
        mock_get.assert_called_once()


@pytest.mark.anyio
async def test_update_assessment_success(client: AsyncClient) -> None:
    """PUT /assessments should update the assessment."""
    mock_response = _sample_assessment_response()
    mock_response.status = "in_progress"

    with (
        patch(
            "services.hitrust.app.routes.get_current_user",
            return_value=_mock_jwt_payload(),
        ),
        patch(
            "services.hitrust.app.routes._hitrust_service.update_assessment",
            new_callable=AsyncMock,
            return_value=mock_response,
        ) as mock_update,
    ):
        response = await client.put(
            "/api/v1/hitrust/assessments",
            json={"status": "in_progress"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "in_progress"
        mock_update.assert_called_once()


@pytest.mark.anyio
async def test_list_control_mappings_success(client: AsyncClient) -> None:
    """GET /assessments/{id}/controls should list controls."""
    mock_response = ControlMappingListResponse(
        items=[_sample_control_mapping_response()],
        total=1,
        page=1,
        page_size=50,
    )

    with (
        patch(
            "services.hitrust.app.routes.get_current_user",
            return_value=_mock_jwt_payload(),
        ),
        patch(
            "services.hitrust.app.routes._hitrust_service.list_control_mappings",
            new_callable=AsyncMock,
            return_value=mock_response,
        ) as mock_list,
    ):
        response = await client.get(
            f"/api/v1/hitrust/assessments/{_ASSESSMENT_ID}/controls",
        )
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 1
        assert len(data["items"]) == 1
        assert data["items"][0]["control_ref"] == "01.a"
        mock_list.assert_called_once()


@pytest.mark.anyio
async def test_list_controls_with_filters(client: AsyncClient) -> None:
    """GET /assessments/{id}/controls with filters should pass them through."""
    mock_response = ControlMappingListResponse(
        items=[],
        total=0,
        page=1,
        page_size=50,
    )

    with (
        patch(
            "services.hitrust.app.routes.get_current_user",
            return_value=_mock_jwt_payload(),
        ),
        patch(
            "services.hitrust.app.routes._hitrust_service.list_control_mappings",
            new_callable=AsyncMock,
            return_value=mock_response,
        ) as mock_list,
    ):
        response = await client.get(
            f"/api/v1/hitrust/assessments/{_ASSESSMENT_ID}/controls",
            params={"category": "01", "control_status": "non_compliant", "page": 2, "page_size": 25},
        )
        assert response.status_code == 200
        call_kwargs = mock_list.call_args
        assert call_kwargs.kwargs["category"] == "01"
        assert call_kwargs.kwargs["control_status"] == "non_compliant"
        assert call_kwargs.kwargs["page"] == 2
        assert call_kwargs.kwargs["page_size"] == 25


@pytest.mark.anyio
async def test_update_control_mapping_success(client: AsyncClient) -> None:
    """PUT /controls/{id} should update the control mapping."""
    mock_response = _sample_control_mapping_response()
    mock_response.status = "compliant"
    mock_response.maturity_level = "3_implemented"

    with (
        patch(
            "services.hitrust.app.routes.get_current_user",
            return_value=_mock_jwt_payload(),
        ),
        patch(
            "services.hitrust.app.routes._hitrust_service.update_control_mapping",
            new_callable=AsyncMock,
            return_value=mock_response,
        ) as mock_update,
    ):
        response = await client.put(
            f"/api/v1/hitrust/controls/{_MAPPING_ID}",
            json={
                "status": "compliant",
                "maturity_level": "3_implemented",
                "implementation_notes": "Policy document approved and published.",
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "compliant"
        assert data["maturity_level"] == "3_implemented"
        mock_update.assert_called_once()


@pytest.mark.anyio
async def test_compliance_dashboard_success(client: AsyncClient) -> None:
    """GET /dashboard should return compliance dashboard."""
    mock_response = _sample_dashboard()

    with (
        patch(
            "services.hitrust.app.routes.get_current_user",
            return_value=_mock_jwt_payload(),
        ),
        patch(
            "services.hitrust.app.routes._hitrust_service.get_compliance_dashboard",
            new_callable=AsyncMock,
            return_value=mock_response,
        ) as mock_dashboard,
    ):
        response = await client.get("/api/v1/hitrust/dashboard")
        assert response.status_code == 200
        data = response.json()
        assert data["overall_score"] == 45.5
        assert data["gaps_count"] == 12
        assert data["critical_gaps"] == 2
        assert data["controls_by_status"]["compliant"] == 20
        assert data["controls_by_status"]["non_compliant"] == 8
        assert len(data["domains_summary"]) == 1
        mock_dashboard.assert_called_once()


@pytest.mark.anyio
async def test_remediation_plan_success(client: AsyncClient) -> None:
    """GET /remediation-plan should return the remediation plan."""
    mock_response = _sample_remediation_plan()

    with (
        patch(
            "services.hitrust.app.routes.get_current_user",
            return_value=_mock_jwt_payload(),
        ),
        patch(
            "services.hitrust.app.routes._hitrust_service.get_remediation_plan",
            new_callable=AsyncMock,
            return_value=mock_response,
        ) as mock_plan,
    ):
        response = await client.get("/api/v1/hitrust/remediation-plan")
        assert response.status_code == 200
        data = response.json()
        assert data["total_items"] == 2
        assert data["critical_items"] == 1
        assert data["total_estimated_hours"] == 120
        assert len(data["entries"]) == 1
        assert data["entries"][0]["control_ref"] == "01.a"
        assert data["entries"][0]["gap_severity"] == "high"
        mock_plan.assert_called_once()


@pytest.mark.anyio
async def test_generate_report_success(client: AsyncClient) -> None:
    """POST /reports/generate should generate a compliance report."""
    mock_response = _sample_compliance_report()

    with (
        patch(
            "services.hitrust.app.routes.get_current_user",
            return_value=_mock_jwt_payload(),
        ),
        patch(
            "services.hitrust.app.routes._hitrust_service.generate_compliance_report",
            new_callable=AsyncMock,
            return_value=mock_response,
        ) as mock_report,
    ):
        response = await client.post("/api/v1/hitrust/reports/generate")
        assert response.status_code == 200
        data = response.json()
        assert data["csf_version"] == "11.3"
        assert data["overall_score"] == 45.5
        assert data["overall_status"] == "Below Expectations"
        assert data["total_controls"] == 72
        assert data["compliant_controls"] == 20
        assert data["non_compliant_controls"] == 8
        assert len(data["sections"]) >= 1
        assert len(data["critical_findings"]) >= 1
        assert len(data["recommendations"]) >= 1
        mock_report.assert_called_once()


@pytest.mark.anyio
async def test_collect_evidence_success(client: AsyncClient) -> None:
    """POST /controls/{id}/evidence should collect evidence."""
    mock_response = _sample_evidence_response()

    with (
        patch(
            "services.hitrust.app.routes.get_current_user",
            return_value=_mock_jwt_payload(),
        ),
        patch(
            "services.hitrust.app.routes._hitrust_service.collect_evidence",
            new_callable=AsyncMock,
            return_value=mock_response,
        ) as mock_collect,
    ):
        response = await client.post(
            f"/api/v1/hitrust/controls/{_MAPPING_ID}/evidence",
            json={
                "evidence_type": "policy_document",
                "source_system": "manual",
                "description": "Information security policy document v2.1",
                "collector_email": "security@aimed.ai",
                "artifact_url": "s3://dgr-hitrust/evidence/policy-v2.1.pdf",
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["evidence_type"] == "policy_document"
        assert data["collection_status"] == "collected"
        assert data["validation_status"] == "pending_review"
        assert data["auto_collected"] is False
        mock_collect.assert_called_once()


@pytest.mark.anyio
async def test_gap_analysis_success(client: AsyncClient) -> None:
    """GET /gap-analysis should return gap analysis."""
    mock_response = _sample_gap_analysis()

    with (
        patch(
            "services.hitrust.app.routes.get_current_user",
            return_value=_mock_jwt_payload(),
        ),
        patch(
            "services.hitrust.app.routes._hitrust_service.get_gap_analysis",
            new_callable=AsyncMock,
            return_value=mock_response,
        ) as mock_gaps,
    ):
        response = await client.get("/api/v1/hitrust/gap-analysis")
        assert response.status_code == 200
        data = response.json()
        assert data["total_gaps"] == 3
        assert data["critical_gaps"] == 1
        assert data["overall_risk_rating"] == "Critical"
        assert len(data["entries"]) == 1
        assert data["entries"][0]["gap_severity"] == "high"
        assert len(data["entries"][0]["regulatory_references"]) == 2
        mock_gaps.assert_called_once()


# ── Validation Tests ──────────────────────────────────────────────────


@pytest.mark.anyio
async def test_create_assessment_invalid_type(client: AsyncClient) -> None:
    """POST /assessments with invalid assessment type should return 422."""
    with patch(
        "services.hitrust.app.routes.get_current_user",
        return_value=_mock_jwt_payload(),
    ):
        response = await client.post(
            "/api/v1/hitrust/assessments",
            json={"assessment_type": "invalid_type"},
        )
        assert response.status_code == 422


@pytest.mark.anyio
async def test_update_control_invalid_status(client: AsyncClient) -> None:
    """PUT /controls/{id} with invalid status should return 422."""
    with patch(
        "services.hitrust.app.routes.get_current_user",
        return_value=_mock_jwt_payload(),
    ):
        response = await client.put(
            f"/api/v1/hitrust/controls/{_MAPPING_ID}",
            json={"status": "invalid_status"},
        )
        assert response.status_code == 422


@pytest.mark.anyio
async def test_update_control_invalid_maturity(client: AsyncClient) -> None:
    """PUT /controls/{id} with invalid maturity level should return 422."""
    with patch(
        "services.hitrust.app.routes.get_current_user",
        return_value=_mock_jwt_payload(),
    ):
        response = await client.put(
            f"/api/v1/hitrust/controls/{_MAPPING_ID}",
            json={"maturity_level": "level_99"},
        )
        assert response.status_code == 422


@pytest.mark.anyio
async def test_collect_evidence_invalid_type(client: AsyncClient) -> None:
    """POST /controls/{id}/evidence with invalid evidence type should return 422."""
    with patch(
        "services.hitrust.app.routes.get_current_user",
        return_value=_mock_jwt_payload(),
    ):
        response = await client.post(
            f"/api/v1/hitrust/controls/{_MAPPING_ID}/evidence",
            json={
                "evidence_type": "invalid_type",
                "description": "Test evidence",
                "collector_email": "test@test.com",
            },
        )
        assert response.status_code == 422


@pytest.mark.anyio
async def test_collect_evidence_missing_description(client: AsyncClient) -> None:
    """POST /controls/{id}/evidence without description should return 422."""
    with patch(
        "services.hitrust.app.routes.get_current_user",
        return_value=_mock_jwt_payload(),
    ):
        response = await client.post(
            f"/api/v1/hitrust/controls/{_MAPPING_ID}/evidence",
            json={
                "evidence_type": "policy_document",
                "collector_email": "test@test.com",
            },
        )
        assert response.status_code == 422


@pytest.mark.anyio
async def test_update_control_risk_score_out_of_range(client: AsyncClient) -> None:
    """PUT /controls/{id} with risk_score > 100 should return 422."""
    with patch(
        "services.hitrust.app.routes.get_current_user",
        return_value=_mock_jwt_payload(),
    ):
        response = await client.put(
            f"/api/v1/hitrust/controls/{_MAPPING_ID}",
            json={"risk_score": 150.0},
        )
        assert response.status_code == 422


# ── Error Handling Tests ──────────────────────────────────────────────


@pytest.mark.anyio
async def test_get_assessment_not_found(client: AsyncClient) -> None:
    """GET /assessments should return 404 when no assessment exists."""
    from fastapi import HTTPException

    with (
        patch(
            "services.hitrust.app.routes.get_current_user",
            return_value=_mock_jwt_payload(),
        ),
        patch(
            "services.hitrust.app.routes._hitrust_service.get_assessment",
            new_callable=AsyncMock,
            side_effect=HTTPException(
                status_code=404,
                detail="No HITRUST assessment found for this organization.",
            ),
        ),
    ):
        response = await client.get("/api/v1/hitrust/assessments")
        assert response.status_code == 404
        assert "No HITRUST assessment found" in response.json()["detail"]


@pytest.mark.anyio
async def test_create_assessment_conflict(client: AsyncClient) -> None:
    """POST /assessments should return 409 when active assessment exists."""
    from fastapi import HTTPException

    with (
        patch(
            "services.hitrust.app.routes.get_current_user",
            return_value=_mock_jwt_payload(),
        ),
        patch(
            "services.hitrust.app.routes._hitrust_service.create_assessment",
            new_callable=AsyncMock,
            side_effect=HTTPException(
                status_code=409,
                detail="An active HITRUST assessment already exists.",
            ),
        ),
    ):
        response = await client.post(
            "/api/v1/hitrust/assessments",
            json={"assessment_type": "r2"},
        )
        assert response.status_code == 409


@pytest.mark.anyio
async def test_update_control_not_found(client: AsyncClient) -> None:
    """PUT /controls/{id} should return 404 when mapping not found."""
    from fastapi import HTTPException

    fake_id = uuid.uuid4()
    with (
        patch(
            "services.hitrust.app.routes.get_current_user",
            return_value=_mock_jwt_payload(),
        ),
        patch(
            "services.hitrust.app.routes._hitrust_service.update_control_mapping",
            new_callable=AsyncMock,
            side_effect=HTTPException(
                status_code=404,
                detail=f"Control mapping {fake_id} not found for this organization.",
            ),
        ),
    ):
        response = await client.put(
            f"/api/v1/hitrust/controls/{fake_id}",
            json={"status": "compliant"},
        )
        assert response.status_code == 404


@pytest.mark.anyio
async def test_dashboard_no_assessment(client: AsyncClient) -> None:
    """GET /dashboard should return 404 when no assessment exists."""
    from fastapi import HTTPException

    with (
        patch(
            "services.hitrust.app.routes.get_current_user",
            return_value=_mock_jwt_payload(),
        ),
        patch(
            "services.hitrust.app.routes._hitrust_service.get_compliance_dashboard",
            new_callable=AsyncMock,
            side_effect=HTTPException(
                status_code=404,
                detail="No HITRUST assessment found.",
            ),
        ),
    ):
        response = await client.get("/api/v1/hitrust/dashboard")
        assert response.status_code == 404


@pytest.mark.anyio
async def test_collect_evidence_mapping_not_found(client: AsyncClient) -> None:
    """POST /controls/{id}/evidence should return 404 for unknown mapping."""
    from fastapi import HTTPException

    fake_id = uuid.uuid4()
    with (
        patch(
            "services.hitrust.app.routes.get_current_user",
            return_value=_mock_jwt_payload(),
        ),
        patch(
            "services.hitrust.app.routes._hitrust_service.collect_evidence",
            new_callable=AsyncMock,
            side_effect=HTTPException(
                status_code=404,
                detail=f"Control mapping {fake_id} not found.",
            ),
        ),
    ):
        response = await client.post(
            f"/api/v1/hitrust/controls/{fake_id}/evidence",
            json={
                "evidence_type": "policy_document",
                "description": "Test evidence document",
                "collector_email": "test@aimed.ai",
            },
        )
        assert response.status_code == 404
