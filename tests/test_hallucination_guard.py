"""Tests for hallucination guard — citation verification, confidence scoring, detection."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest

from services.core.hallucination_guard import (
    Citation,
    CitationSourceType,
    ConfidenceLevel,
    HallucinationGuard,
    HallucinationType,
    compute_claim_confidence,
    detect_hallucination_patterns,
    extract_citations,
    verify_pubmed_citation,
)


# ── Citation Extraction ─────────────────────────────────────────────────


class TestCitationExtraction:
    def test_extract_pmid(self) -> None:
        text = "This finding was reported in PMID: 12345678."
        citations = extract_citations(text)
        assert len(citations) == 1
        assert citations[0].source_type == CitationSourceType.PUBMED
        assert citations[0].pmid == "12345678"

    def test_extract_doi(self) -> None:
        text = "See doi:10.1038/s41586-021-03819-2 for details."
        citations = extract_citations(text)
        assert len(citations) == 1
        assert citations[0].source_type == CitationSourceType.DOI
        assert "10.1038" in citations[0].doi

    def test_extract_uniprot(self) -> None:
        text = "The protein P12345 is involved in this pathway."
        citations = extract_citations(text)
        uniprot = [c for c in citations if c.source_type == CitationSourceType.UNIPROT]
        assert len(uniprot) == 1
        assert uniprot[0].identifier == "P12345"

    def test_extract_clinvar(self) -> None:
        text = "Variant classified in ClinVar: 12345 as pathogenic."
        citations = extract_citations(text)
        clinvar = [c for c in citations if c.source_type == CitationSourceType.CLINVAR]
        assert len(clinvar) == 1
        assert clinvar[0].identifier == "12345"

    def test_extract_biorxiv(self) -> None:
        text = "Pre-print available at bioRxiv: 2023.01.01.123456."
        citations = extract_citations(text)
        biorxiv = [c for c in citations if c.source_type == CitationSourceType.BIORXIV]
        assert len(biorxiv) == 1

    def test_extract_multiple(self) -> None:
        text = (
            "PMID: 12345678 reports similar findings. "
            "Also see doi:10.1038/nature12345 and ClinVar: 99999."
        )
        citations = extract_citations(text)
        assert len(citations) == 3

    def test_no_duplicates(self) -> None:
        text = "PMID: 12345678 was cited. Again, PMID: 12345678 confirms."
        citations = extract_citations(text)
        pmids = [c for c in citations if c.source_type == CitationSourceType.PUBMED]
        assert len(pmids) == 1

    def test_no_citations(self) -> None:
        text = "This is a general statement with no references."
        citations = extract_citations(text)
        assert len(citations) == 0


# ── Citation Verification ───────────────────────────────────────────────


class TestCitationVerification:
    @pytest.mark.asyncio
    async def test_verify_pubmed_success(self) -> None:
        mock_response = AsyncMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "result": {
                "12345678": {
                    "title": "Test Article Title",
                    "authors": [
                        {"name": "Smith J"},
                        {"name": "Jones K"},
                    ],
                    "pubdate": "2023 Jan",
                    "elocationid": "doi: 10.1234/test",
                }
            }
        }
        mock_response.raise_for_status = AsyncMock()

        mock_client = AsyncMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock()
        mock_client.get = AsyncMock(return_value=mock_response)

        with patch("services.core.hallucination_guard.httpx.AsyncClient", return_value=mock_client):
            result = await verify_pubmed_citation("12345678")

        assert result["verified"] is True
        assert result["title"] == "Test Article Title"
        assert "Smith" in result["authors"]
        assert result["year"] == "2023"

    @pytest.mark.asyncio
    async def test_verify_pubmed_not_found(self) -> None:
        mock_response = AsyncMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "result": {
                "99999999": {"error": "cannot get document summary"}
            }
        }
        mock_response.raise_for_status = AsyncMock()

        mock_client = AsyncMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock()
        mock_client.get = AsyncMock(return_value=mock_response)

        with patch("services.core.hallucination_guard.httpx.AsyncClient", return_value=mock_client):
            result = await verify_pubmed_citation("99999999")

        assert result["verified"] is False


# ── Hallucination Detection ─────────────────────────────────────────────


class TestHallucinationDetection:
    def test_detect_unsupported_causal_claim(self) -> None:
        text = "This mutation always causes disease in all carriers."
        issues = detect_hallucination_patterns(text, [])
        causal = [i for i in issues if i["type"] == HallucinationType.UNSUPPORTED_CAUSAL_CLAIM.value]
        assert len(causal) >= 1

    def test_no_issue_when_cited(self) -> None:
        text = "This mutation causes disease (PMID: 12345678)."
        citations = extract_citations(text)
        issues = detect_hallucination_patterns(text, citations)
        causal = [i for i in issues if i["type"] == HallucinationType.UNSUPPORTED_CAUSAL_CLAIM.value]
        assert len(causal) == 0

    def test_detect_fabricated_citation(self) -> None:
        citation = Citation(
            raw_text="PMID: 99999999",
            source_type=CitationSourceType.PUBMED,
            identifier="99999999",
            pmid="99999999",
            is_verified=False,
            verification_error="Not found",
        )
        issues = detect_hallucination_patterns("Some text", [citation])
        fabricated = [i for i in issues if i["type"] == HallucinationType.FABRICATED_CITATION.value]
        assert len(fabricated) == 1

    def test_detect_numerical_without_citation(self) -> None:
        text = "Expression increased by 500% in treated cells."
        issues = detect_hallucination_patterns(text, [])
        numerical = [i for i in issues if i["type"] == HallucinationType.NUMERICAL_INCONSISTENCY.value]
        assert len(numerical) >= 1

    def test_no_issue_for_hedged_language(self) -> None:
        text = "This protein may play a role in cell signaling."
        issues = detect_hallucination_patterns(text, [])
        causal = [i for i in issues if i["type"] == HallucinationType.UNSUPPORTED_CAUSAL_CLAIM.value]
        assert len(causal) == 0


# ── Confidence Scoring ──────────────────────────────────────────────────


class TestConfidenceScoring:
    def test_high_confidence_with_verified_citations(self) -> None:
        citations = [
            Citation(
                raw_text="PMID: 12345678",
                source_type=CitationSourceType.PUBMED,
                identifier="12345678",
                is_verified=True,
            ),
            Citation(
                raw_text="PMID: 87654321",
                source_type=CitationSourceType.PUBMED,
                identifier="87654321",
                is_verified=True,
            ),
            Citation(
                raw_text="doi:10.1234/test",
                source_type=CitationSourceType.DOI,
                identifier="10.1234/test",
                is_verified=True,
            ),
        ]
        score, level, reasons = compute_claim_confidence(
            "The protein has a specific function.",
            citations,
        )
        assert score > 0.7
        assert level in (ConfidenceLevel.HIGH, ConfidenceLevel.MEDIUM)

    def test_low_confidence_without_citations(self) -> None:
        score, level, reasons = compute_claim_confidence(
            "This mutation definitely causes cancer in all patients.",
            [],
            claim_type="clinical",
        )
        assert score < 0.5
        assert level in (ConfidenceLevel.LOW, ConfidenceLevel.VERY_LOW)

    def test_clinical_claims_penalized(self) -> None:
        citations = [
            Citation(
                raw_text="ref",
                source_type=CitationSourceType.PUBMED,
                identifier="123",
                is_verified=True,
            )
        ]
        score_general, _, _ = compute_claim_confidence(
            "The protein has a function.", citations, claim_type="general"
        )
        score_clinical, _, _ = compute_claim_confidence(
            "The protein has a function.", citations, claim_type="clinical"
        )
        assert score_clinical < score_general

    def test_hedged_language_bonus(self) -> None:
        score_hedged, _, _ = compute_claim_confidence(
            "This protein may play a role in signaling.", []
        )
        score_strong, _, _ = compute_claim_confidence(
            "This protein definitively causes cell death.", []
        )
        assert score_hedged > score_strong


# ── HallucinationGuard Pipeline ─────────────────────────────────────────


class TestHallucinationGuard:
    @pytest.mark.asyncio
    async def test_verify_clean_text(self) -> None:
        guard = HallucinationGuard()
        report = await guard.verify_response(
            text="The protein structure was determined.",
            claims=[{"text": "The protein structure was determined.", "type": "structural"}],
        )
        assert report.total_claims == 1
        assert report.verification_duration_seconds > 0

    @pytest.mark.asyncio
    async def test_verify_text_with_citations(self) -> None:
        guard = HallucinationGuard()
        text = "The BRCA1 protein (P38398) is involved in DNA repair (PMID: 12345678)."

        mock_response = AsyncMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "result": {
                "12345678": {
                    "title": "BRCA1 in DNA repair",
                    "authors": [{"name": "Smith J"}],
                    "pubdate": "2020",
                    "elocationid": "",
                }
            }
        }
        mock_response.raise_for_status = AsyncMock()

        mock_client = AsyncMock()
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock()
        mock_client.get = AsyncMock(return_value=mock_response)

        with patch("services.core.hallucination_guard.httpx.AsyncClient", return_value=mock_client):
            report = await guard.verify_response(text=text)

        assert report.total_citations >= 1

    @pytest.mark.asyncio
    async def test_requires_review_for_low_confidence(self) -> None:
        guard = HallucinationGuard(confidence_threshold=0.9)
        report = await guard.verify_response(
            text="This treatment cures cancer definitely.",
            claims=[{"text": "This treatment cures cancer definitely.", "type": "therapeutic"}],
        )
        assert report.requires_human_review is True
        assert len(report.review_reasons) > 0

    @pytest.mark.asyncio
    async def test_auto_extract_claims(self) -> None:
        guard = HallucinationGuard()
        text = (
            "The protein binds to DNA with high affinity. "
            "This interaction is essential for cell survival. "
            "Mutations in this gene cause hereditary disorders."
        )
        report = await guard.verify_response(text=text)
        assert report.total_claims >= 2

    def test_to_dict(self) -> None:
        guard = HallucinationGuard()
        from services.core.hallucination_guard import VerificationReport, ClaimAssessment
        report = VerificationReport(
            total_claims=1,
            verified_claims=1,
            unverified_claims=0,
            total_citations=1,
            verified_citations=1,
            fabricated_citations=0,
            overall_confidence=0.85,
            confidence_level=ConfidenceLevel.HIGH,
            requires_human_review=False,
            review_reasons=[],
            claim_assessments=[
                ClaimAssessment(
                    claim_text="Test claim.",
                    confidence=0.85,
                    confidence_level=ConfidenceLevel.HIGH,
                    supporting_citations=[],
                    claim_type="general",
                    requires_human_review=False,
                )
            ],
            citation_verifications=[],
            detected_hallucinations=[],
            verification_duration_seconds=0.1,
        )
        d = guard.to_dict(report)
        assert d["overall_confidence"] == 0.85
        assert d["confidence_level"] == "high"
        assert len(d["claim_assessments"]) == 1
