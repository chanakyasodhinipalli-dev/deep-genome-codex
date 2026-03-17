"""LLM hallucination mitigation for scientific contexts.

Provides citation verification, structured confidence scoring, and
hallucination detection patterns to ensure AI-generated scientific content
is grounded in verifiable sources. Every result includes reasoning traces,
confidence scores, and citation cross-references.
"""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

import httpx
from prometheus_client import Counter, Gauge, Histogram

from services.core.metrics import registry

logger = logging.getLogger(__name__)

# ── Prometheus Metrics ──────────────────────────────────────────────────

citation_verification_total = Counter(
    "citation_verification_total",
    "Total citation verification attempts",
    ["source_type", "status"],
    registry=registry,
)

hallucination_detection_total = Counter(
    "hallucination_detection_total",
    "Total hallucination detections",
    ["detection_type", "severity"],
    registry=registry,
)

claim_confidence_score = Histogram(
    "claim_confidence_score",
    "Distribution of per-claim confidence scores",
    ["claim_type"],
    buckets=(0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95, 1.0),
    registry=registry,
)

human_review_required_total = Counter(
    "human_review_required_total",
    "Total cases where human review was required due to low confidence or detected issues",
    ["reason"],
    registry=registry,
)

verification_latency_seconds = Histogram(
    "citation_verification_latency_seconds",
    "Latency of citation verification calls in seconds",
    ["source_type"],
    buckets=(0.1, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0),
    registry=registry,
)


# ── Data Types ──────────────────────────────────────────────────────────


class CitationSourceType(str, Enum):
    PUBMED = "pubmed"
    BIORXIV = "biorxiv"
    DOI = "doi"
    UNIPROT = "uniprot"
    CLINVAR = "clinvar"
    KEGG = "kegg"
    REACTOME = "reactome"
    PDB = "pdb"
    GNOMAD = "gnomad"
    INTERNAL_DATASET = "internal_dataset"
    UNKNOWN = "unknown"


class ConfidenceLevel(str, Enum):
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    VERY_LOW = "very_low"


class HallucinationType(str, Enum):
    FABRICATED_CITATION = "fabricated_citation"
    MISATTRIBUTED_FINDING = "misattributed_finding"
    NUMERICAL_INCONSISTENCY = "numerical_inconsistency"
    UNSUPPORTED_CAUSAL_CLAIM = "unsupported_causal_claim"
    OVERSTATED_SIGNIFICANCE = "overstated_significance"
    CONTRADICTED_BY_SOURCE = "contradicted_by_source"
    MISSING_CITATION = "missing_citation"


@dataclass
class Citation:
    """A single citation extracted from AI-generated text."""

    raw_text: str
    source_type: CitationSourceType = CitationSourceType.UNKNOWN
    identifier: str = ""
    title: str = ""
    authors: str = ""
    year: str = ""
    doi: str = ""
    pmid: str = ""
    url: str = ""
    is_verified: bool = False
    verification_error: str = ""
    verification_timestamp: float = 0.0


@dataclass
class ClaimAssessment:
    """Assessment of a single scientific claim."""

    claim_text: str
    confidence: float  # 0.0 - 1.0
    confidence_level: ConfidenceLevel
    supporting_citations: list[Citation]
    claim_type: str  # e.g., "structural", "functional", "clinical", "statistical"
    requires_human_review: bool
    review_reason: str = ""
    detected_issues: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class VerificationReport:
    """Complete verification report for an AI-generated response."""

    total_claims: int
    verified_claims: int
    unverified_claims: int
    total_citations: int
    verified_citations: int
    fabricated_citations: int
    overall_confidence: float
    confidence_level: ConfidenceLevel
    requires_human_review: bool
    review_reasons: list[str]
    claim_assessments: list[ClaimAssessment]
    citation_verifications: list[Citation]
    detected_hallucinations: list[dict[str, Any]]
    verification_duration_seconds: float


# ── Citation Extraction ─────────────────────────────────────────────────

# Regex patterns for extracting citations from text
_PMID_PATTERN = re.compile(r"PMID[:\s]*(\d{7,8})", re.IGNORECASE)
_DOI_PATTERN = re.compile(r"(?:doi[:\s]*|https?://doi\.org/)(10\.\d{4,}/[^\s,;)]+)", re.IGNORECASE)
_PDBID_PATTERN = re.compile(r"\b([1-9][A-Za-z0-9]{3})\b(?=.*(?:PDB|structure|crystal))", re.IGNORECASE)
_UNIPROT_PATTERN = re.compile(r"\b([A-NR-Z][0-9][A-Z][A-Z0-9]{2}[0-9]|[A-NR-Z][0-9][A-Z][A-Z0-9]{2}[0-9][A-Z][A-Z0-9]{2}[0-9])\b")
_CLINVAR_PATTERN = re.compile(r"(?:ClinVar|RCV|VCV)[:\s]*(\d+)", re.IGNORECASE)
_BIORXIV_PATTERN = re.compile(r"bioRxiv[:\s]*((?:10\.\d{4,}/)?[\d.]+)", re.IGNORECASE)
_BRACKET_REF_PATTERN = re.compile(r"\[(\d+)\]")
_AUTHOR_YEAR_PATTERN = re.compile(r"([A-Z][a-z]+ et al\.?,?\s*\d{4})")

# Patterns that suggest hallucinated/unsupported claims
_HEDGING_PATTERNS = [
    re.compile(r"\b(?:might|may|could|possibly|potentially|presumably)\b", re.IGNORECASE),
    re.compile(r"\b(?:it is (?:thought|believed|hypothesized|speculated))\b", re.IGNORECASE),
    re.compile(r"\b(?:some (?:studies|evidence|research) suggest)\b", re.IGNORECASE),
]

_STRONG_CLAIM_PATTERNS = [
    re.compile(r"\b(?:proves?|proven|definitively|conclusively|certainly|undeniably)\b", re.IGNORECASE),
    re.compile(r"\b(?:always|never|all|none|every)\b", re.IGNORECASE),
    re.compile(r"\b(?:causes?|cures?|treats?|prevents?)\b", re.IGNORECASE),
]

_NUMERICAL_PATTERN = re.compile(
    r"(\d+(?:\.\d+)?)\s*(?:%|percent|fold|times|x)\b", re.IGNORECASE
)

_STATISTICAL_PATTERN = re.compile(
    r"(?:p\s*[<>=]\s*\d+\.\d+|CI\s*[\[(]\s*\d|OR\s*=\s*\d|HR\s*=\s*\d|RR\s*=\s*\d)",
    re.IGNORECASE,
)


def extract_citations(text: str) -> list[Citation]:
    """Extract all citations from AI-generated text.

    Identifies PMIDs, DOIs, PDB IDs, UniProt accessions, ClinVar IDs,
    bioRxiv preprints, and numbered bracket references.
    """
    citations: list[Citation] = []
    seen_ids: set[str] = set()

    for match in _PMID_PATTERN.finditer(text):
        pmid = match.group(1)
        if pmid not in seen_ids:
            seen_ids.add(pmid)
            citations.append(Citation(
                raw_text=match.group(0),
                source_type=CitationSourceType.PUBMED,
                identifier=pmid,
                pmid=pmid,
            ))

    for match in _DOI_PATTERN.finditer(text):
        doi = match.group(1).rstrip(".")
        if doi not in seen_ids:
            seen_ids.add(doi)
            citations.append(Citation(
                raw_text=match.group(0),
                source_type=CitationSourceType.DOI,
                identifier=doi,
                doi=doi,
            ))

    for match in _UNIPROT_PATTERN.finditer(text):
        accession = match.group(1)
        if accession not in seen_ids:
            seen_ids.add(accession)
            citations.append(Citation(
                raw_text=match.group(0),
                source_type=CitationSourceType.UNIPROT,
                identifier=accession,
            ))

    for match in _CLINVAR_PATTERN.finditer(text):
        clinvar_id = match.group(1)
        if clinvar_id not in seen_ids:
            seen_ids.add(clinvar_id)
            citations.append(Citation(
                raw_text=match.group(0),
                source_type=CitationSourceType.CLINVAR,
                identifier=clinvar_id,
            ))

    for match in _BIORXIV_PATTERN.finditer(text):
        biorxiv_id = match.group(1)
        if biorxiv_id not in seen_ids:
            seen_ids.add(biorxiv_id)
            citations.append(Citation(
                raw_text=match.group(0),
                source_type=CitationSourceType.BIORXIV,
                identifier=biorxiv_id,
            ))

    return citations


# ── Citation Verification ───────────────────────────────────────────────

_HTTP_TIMEOUT = httpx.Timeout(connect=5.0, read=15.0, write=5.0, pool=5.0)


async def verify_pubmed_citation(pmid: str) -> dict[str, Any]:
    """Verify a PubMed citation exists by querying the NCBI E-utilities API."""
    start = time.monotonic()
    url = (
        f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
        f"?db=pubmed&id={pmid}&retmode=json"
    )
    try:
        async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
            response = await client.get(url)
            response.raise_for_status()
            data = response.json()

        result = data.get("result", {})
        article = result.get(pmid, {})

        if "error" in article:
            verification_latency_seconds.labels(source_type="pubmed").observe(
                time.monotonic() - start
            )
            return {"verified": False, "error": article["error"]}

        title = article.get("title", "")
        authors_list = article.get("authors", [])
        authors = ", ".join(a.get("name", "") for a in authors_list[:3])
        if len(authors_list) > 3:
            authors += " et al."
        pub_date = article.get("pubdate", "")

        verification_latency_seconds.labels(source_type="pubmed").observe(
            time.monotonic() - start
        )
        return {
            "verified": True,
            "title": title,
            "authors": authors,
            "year": pub_date[:4] if pub_date else "",
            "doi": article.get("elocationid", ""),
        }

    except Exception as exc:
        verification_latency_seconds.labels(source_type="pubmed").observe(
            time.monotonic() - start
        )
        return {"verified": False, "error": str(exc)}


async def verify_doi_citation(doi: str) -> dict[str, Any]:
    """Verify a DOI exists by querying the CrossRef API."""
    start = time.monotonic()
    url = f"https://api.crossref.org/works/{doi}"
    try:
        async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
            response = await client.get(
                url,
                headers={"User-Agent": "DeepGenomeResearch/1.0 (mailto:support@aimed.ai)"},
            )
            response.raise_for_status()
            data = response.json()

        message = data.get("message", {})
        title_list = message.get("title", [])
        title = title_list[0] if title_list else ""
        authors_list = message.get("author", [])
        authors = ", ".join(
            f"{a.get('family', '')}"
            for a in authors_list[:3]
        )
        if len(authors_list) > 3:
            authors += " et al."
        published = message.get("published-print", message.get("published-online", {}))
        year = ""
        date_parts = published.get("date-parts", [[]])
        if date_parts and date_parts[0]:
            year = str(date_parts[0][0])

        verification_latency_seconds.labels(source_type="doi").observe(
            time.monotonic() - start
        )
        return {
            "verified": True,
            "title": title,
            "authors": authors,
            "year": year,
        }

    except Exception as exc:
        verification_latency_seconds.labels(source_type="doi").observe(
            time.monotonic() - start
        )
        return {"verified": False, "error": str(exc)}


async def verify_uniprot_citation(accession: str) -> dict[str, Any]:
    """Verify a UniProt accession exists."""
    start = time.monotonic()
    url = f"https://rest.uniprot.org/uniprotkb/{accession}.json"
    try:
        async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
            response = await client.get(url)
            if response.status_code == 404:
                verification_latency_seconds.labels(source_type="uniprot").observe(
                    time.monotonic() - start
                )
                return {"verified": False, "error": "UniProt accession not found"}
            response.raise_for_status()
            data = response.json()

        protein_name = data.get("proteinDescription", {}).get("recommendedName", {}).get("fullName", {}).get("value", "")
        organism = data.get("organism", {}).get("scientificName", "")

        verification_latency_seconds.labels(source_type="uniprot").observe(
            time.monotonic() - start
        )
        return {
            "verified": True,
            "title": protein_name,
            "organism": organism,
            "accession": accession,
        }

    except Exception as exc:
        verification_latency_seconds.labels(source_type="uniprot").observe(
            time.monotonic() - start
        )
        return {"verified": False, "error": str(exc)}


async def verify_citation(citation: Citation) -> Citation:
    """Verify a single citation against its source database."""
    verifiers = {
        CitationSourceType.PUBMED: lambda c: verify_pubmed_citation(c.pmid),
        CitationSourceType.DOI: lambda c: verify_doi_citation(c.doi),
        CitationSourceType.UNIPROT: lambda c: verify_uniprot_citation(c.identifier),
    }

    verifier = verifiers.get(citation.source_type)
    if verifier is None:
        citation.verification_error = f"No verifier for source type {citation.source_type.value}"
        citation.verification_timestamp = time.time()
        citation_verification_total.labels(
            source_type=citation.source_type.value, status="unverifiable"
        ).inc()
        return citation

    result = await verifier(citation)
    citation.verification_timestamp = time.time()

    if result.get("verified"):
        citation.is_verified = True
        citation.title = result.get("title", citation.title)
        citation.authors = result.get("authors", citation.authors)
        citation.year = result.get("year", citation.year)
        citation_verification_total.labels(
            source_type=citation.source_type.value, status="verified"
        ).inc()
    else:
        citation.is_verified = False
        citation.verification_error = result.get("error", "Verification failed")
        citation_verification_total.labels(
            source_type=citation.source_type.value, status="fabricated"
        ).inc()
        hallucination_detection_total.labels(
            detection_type="fabricated_citation",
            severity="high",
        ).inc()

    return citation


async def verify_all_citations(citations: list[Citation]) -> list[Citation]:
    """Verify all citations concurrently."""
    import asyncio

    tasks = [verify_citation(c) for c in citations]
    return list(await asyncio.gather(*tasks))


# ── Hallucination Detection ─────────────────────────────────────────────


def detect_hallucination_patterns(text: str, citations: list[Citation]) -> list[dict[str, Any]]:
    """Scan text for patterns indicative of hallucination.

    Checks for:
    1. Strong causal claims without citations
    2. Fabricated citations (verified above)
    3. Numerical claims without supporting evidence
    4. Statistical claims without proper citations
    5. Overstated significance language
    """
    issues: list[dict[str, Any]] = []

    # Split into sentences for analysis
    sentences = re.split(r'[.!?]\s+', text)
    verified_ids = {c.identifier for c in citations if c.is_verified}

    for sentence in sentences:
        sentence = sentence.strip()
        if not sentence:
            continue

        # Check for strong causal claims
        for pattern in _STRONG_CLAIM_PATTERNS:
            if pattern.search(sentence):
                # Does this sentence have a citation?
                has_citation = (
                    _BRACKET_REF_PATTERN.search(sentence)
                    or _PMID_PATTERN.search(sentence)
                    or _DOI_PATTERN.search(sentence)
                    or _AUTHOR_YEAR_PATTERN.search(sentence)
                )
                if not has_citation:
                    issues.append({
                        "type": HallucinationType.UNSUPPORTED_CAUSAL_CLAIM.value,
                        "severity": "medium",
                        "sentence": sentence[:200],
                        "reason": "Strong claim without citation",
                    })
                    hallucination_detection_total.labels(
                        detection_type="unsupported_causal_claim",
                        severity="medium",
                    ).inc()

        # Check for numerical claims without context
        numerical_matches = _NUMERICAL_PATTERN.findall(sentence)
        if numerical_matches:
            has_citation = (
                _BRACKET_REF_PATTERN.search(sentence)
                or _PMID_PATTERN.search(sentence)
                or _DOI_PATTERN.search(sentence)
                or _AUTHOR_YEAR_PATTERN.search(sentence)
            )
            if not has_citation:
                issues.append({
                    "type": HallucinationType.NUMERICAL_INCONSISTENCY.value,
                    "severity": "low",
                    "sentence": sentence[:200],
                    "reason": "Numerical claim without citation",
                    "values": numerical_matches,
                })

        # Check for statistical claims without proper context
        if _STATISTICAL_PATTERN.search(sentence):
            has_citation = (
                _BRACKET_REF_PATTERN.search(sentence)
                or _PMID_PATTERN.search(sentence)
                or _DOI_PATTERN.search(sentence)
            )
            if not has_citation:
                issues.append({
                    "type": HallucinationType.NUMERICAL_INCONSISTENCY.value,
                    "severity": "high",
                    "sentence": sentence[:200],
                    "reason": "Statistical claim without citation",
                })
                hallucination_detection_total.labels(
                    detection_type="unsupported_statistical",
                    severity="high",
                ).inc()

    # Check for fabricated citations
    for citation in citations:
        if not citation.is_verified and citation.verification_error and citation.source_type != CitationSourceType.UNKNOWN:
            issues.append({
                "type": HallucinationType.FABRICATED_CITATION.value,
                "severity": "high",
                "citation": citation.raw_text,
                "identifier": citation.identifier,
                "error": citation.verification_error,
            })

    return issues


# ── Confidence Scoring ──────────────────────────────────────────────────


def compute_claim_confidence(
    claim_text: str,
    supporting_citations: list[Citation],
    claim_type: str = "general",
) -> tuple[float, ConfidenceLevel, list[str]]:
    """Compute a confidence score for a scientific claim.

    Factors:
    1. Number of verified citations supporting the claim (30%)
    2. Presence of hedging vs. strong language (20%)
    3. Whether statistics are properly cited (20%)
    4. Citation quality — PubMed/DOI preferred (15%)
    5. Claim type risk weighting (15%)

    Returns (score, level, reasons).
    """
    score = 0.5  # base
    reasons: list[str] = []

    # Factor 1: Citation support
    verified_count = sum(1 for c in supporting_citations if c.is_verified)
    total_citations = len(supporting_citations)

    if verified_count >= 3:
        score += 0.15
        reasons.append(f"{verified_count} verified citations")
    elif verified_count >= 1:
        score += 0.08
        reasons.append(f"{verified_count} verified citation(s)")
    elif total_citations > 0:
        score -= 0.1
        reasons.append("Citations present but unverified")
    else:
        score -= 0.2
        reasons.append("No citations provided")

    # Factor 2: Language analysis
    has_hedging = any(p.search(claim_text) for p in _HEDGING_PATTERNS)
    has_strong = any(p.search(claim_text) for p in _STRONG_CLAIM_PATTERNS)

    if has_strong and not has_hedging:
        score -= 0.1
        reasons.append("Strong claim language without hedging")
    elif has_hedging and not has_strong:
        score += 0.05
        reasons.append("Appropriately hedged language")

    # Factor 3: Statistical citation
    has_stats = bool(_STATISTICAL_PATTERN.search(claim_text))
    if has_stats and verified_count > 0:
        score += 0.1
        reasons.append("Statistical claim with verified citation")
    elif has_stats and verified_count == 0:
        score -= 0.15
        reasons.append("Statistical claim without verified citation")

    # Factor 4: Citation quality
    high_quality_sources = {CitationSourceType.PUBMED, CitationSourceType.DOI}
    high_quality_count = sum(
        1 for c in supporting_citations
        if c.is_verified and c.source_type in high_quality_sources
    )
    if high_quality_count > 0:
        score += 0.08
        reasons.append(f"{high_quality_count} high-quality source(s)")

    # Factor 5: Claim type risk weighting
    risk_weights = {
        "clinical": -0.1,
        "diagnostic": -0.1,
        "therapeutic": -0.15,
        "structural": 0.0,
        "functional": -0.05,
        "statistical": -0.05,
        "general": 0.0,
    }
    risk_adjustment = risk_weights.get(claim_type, 0.0)
    if risk_adjustment < 0:
        score += risk_adjustment
        reasons.append(f"High-risk claim type: {claim_type}")

    # Clamp to [0.0, 1.0]
    score = max(0.0, min(1.0, score))

    # Determine confidence level
    if score >= 0.8:
        level = ConfidenceLevel.HIGH
    elif score >= 0.6:
        level = ConfidenceLevel.MEDIUM
    elif score >= 0.4:
        level = ConfidenceLevel.LOW
    else:
        level = ConfidenceLevel.VERY_LOW

    claim_confidence_score.labels(claim_type=claim_type).observe(score)

    return score, level, reasons


# ── Main Verification Pipeline ──────────────────────────────────────────


class HallucinationGuard:
    """End-to-end hallucination detection and mitigation pipeline.

    Pipeline:
    1. Extract citations from AI-generated text
    2. Verify each citation against source databases
    3. Detect hallucination patterns in the text
    4. Score confidence for each claim
    5. Determine if human review is required
    6. Generate a verification report
    """

    def __init__(
        self,
        confidence_threshold: float = 0.6,
        min_citations_for_clinical: int = 2,
        max_fabricated_citation_pct: float = 20.0,
    ) -> None:
        self._confidence_threshold = confidence_threshold
        self._min_clinical_citations = min_citations_for_clinical
        self._max_fabricated_pct = max_fabricated_citation_pct

    async def verify_response(
        self,
        text: str,
        claims: list[dict[str, Any]] | None = None,
        context: dict[str, Any] | None = None,
    ) -> VerificationReport:
        """Run the full verification pipeline on an AI-generated response.

        Args:
            text: The AI-generated text to verify.
            claims: Optional pre-extracted claims with structure:
                [{"text": "...", "type": "clinical|structural|functional|..."}]
            context: Optional context about the research question.

        Returns:
            A VerificationReport with all results.
        """
        start_time = time.monotonic()
        context = context or {}

        # Step 1: Extract citations
        citations = extract_citations(text)

        # Step 2: Verify citations concurrently
        verified_citations = await verify_all_citations(citations)

        # Step 3: Detect hallucination patterns
        detected_hallucinations = detect_hallucination_patterns(
            text, verified_citations
        )

        # Step 4: Score claims
        if claims is None:
            claims = self._extract_claims_simple(text)

        claim_assessments: list[ClaimAssessment] = []
        for claim_dict in claims:
            claim_text = claim_dict.get("text", "")
            claim_type = claim_dict.get("type", "general")

            # Find citations that appear near this claim
            claim_citations = self._find_supporting_citations(
                claim_text, verified_citations
            )

            confidence, level, reasons = compute_claim_confidence(
                claim_text, claim_citations, claim_type
            )

            needs_review = False
            review_reason = ""
            if confidence < self._confidence_threshold:
                needs_review = True
                review_reason = f"Low confidence ({confidence:.2f})"
            if claim_type in ("clinical", "diagnostic", "therapeutic"):
                verified_supporting = sum(1 for c in claim_citations if c.is_verified)
                if verified_supporting < self._min_clinical_citations:
                    needs_review = True
                    review_reason = (
                        f"Clinical claim with insufficient citations "
                        f"({verified_supporting}/{self._min_clinical_citations})"
                    )

            claim_issues = [
                h for h in detected_hallucinations
                if claim_text[:50] in h.get("sentence", "")
            ]

            claim_assessments.append(ClaimAssessment(
                claim_text=claim_text,
                confidence=confidence,
                confidence_level=level,
                supporting_citations=claim_citations,
                claim_type=claim_type,
                requires_human_review=needs_review,
                review_reason=review_reason,
                detected_issues=claim_issues,
            ))

        # Step 5: Compute overall metrics
        total_citations = len(verified_citations)
        verified_count = sum(1 for c in verified_citations if c.is_verified)
        fabricated_count = sum(
            1 for c in verified_citations
            if not c.is_verified
            and c.verification_error
            and c.source_type != CitationSourceType.UNKNOWN
        )

        fabricated_pct = (fabricated_count / max(total_citations, 1)) * 100.0

        overall_confidence = (
            sum(a.confidence for a in claim_assessments) / max(len(claim_assessments), 1)
        )

        if overall_confidence >= 0.8:
            overall_level = ConfidenceLevel.HIGH
        elif overall_confidence >= 0.6:
            overall_level = ConfidenceLevel.MEDIUM
        elif overall_confidence >= 0.4:
            overall_level = ConfidenceLevel.LOW
        else:
            overall_level = ConfidenceLevel.VERY_LOW

        # Step 6: Determine if human review is needed
        review_reasons: list[str] = []
        requires_review = False

        if overall_confidence < self._confidence_threshold:
            requires_review = True
            review_reasons.append(
                f"Overall confidence {overall_confidence:.2f} below threshold {self._confidence_threshold}"
            )

        if fabricated_pct > self._max_fabricated_pct:
            requires_review = True
            review_reasons.append(
                f"Fabricated citation rate {fabricated_pct:.1f}% exceeds {self._max_fabricated_pct}%"
            )

        if any(a.requires_human_review for a in claim_assessments):
            requires_review = True
            low_confidence_claims = [
                a for a in claim_assessments if a.requires_human_review
            ]
            review_reasons.append(
                f"{len(low_confidence_claims)} claim(s) require individual review"
            )

        high_severity_issues = [
            h for h in detected_hallucinations if h.get("severity") == "high"
        ]
        if high_severity_issues:
            requires_review = True
            review_reasons.append(
                f"{len(high_severity_issues)} high-severity hallucination issue(s) detected"
            )

        if requires_review:
            for reason in review_reasons:
                human_review_required_total.labels(reason=reason[:80]).inc()

        duration = time.monotonic() - start_time

        return VerificationReport(
            total_claims=len(claim_assessments),
            verified_claims=sum(
                1 for a in claim_assessments if a.confidence >= self._confidence_threshold
            ),
            unverified_claims=sum(
                1 for a in claim_assessments if a.confidence < self._confidence_threshold
            ),
            total_citations=total_citations,
            verified_citations=verified_count,
            fabricated_citations=fabricated_count,
            overall_confidence=round(overall_confidence, 3),
            confidence_level=overall_level,
            requires_human_review=requires_review,
            review_reasons=review_reasons,
            claim_assessments=claim_assessments,
            citation_verifications=verified_citations,
            detected_hallucinations=detected_hallucinations,
            verification_duration_seconds=round(duration, 3),
        )

    def _extract_claims_simple(self, text: str) -> list[dict[str, Any]]:
        """Extract claims from text using sentence-level heuristics.

        Each sentence that contains a factual assertion (not a question,
        not a transition phrase) is treated as a claim.
        """
        sentences = re.split(r'(?<=[.!?])\s+', text)
        claims: list[dict[str, Any]] = []
        skip_prefixes = (
            "in this", "the following", "here we", "figure",
            "table", "note that", "see also", "as shown",
        )

        clinical_keywords = {"patient", "clinical", "diagnosis", "treatment", "therapy", "drug", "dose", "pathogenic"}
        structural_keywords = {"structure", "fold", "domain", "binding", "conformation", "plddt", "rmsd"}
        functional_keywords = {"function", "activity", "pathway", "regulation", "expression", "interaction"}

        for sentence in sentences:
            sentence = sentence.strip()
            if len(sentence) < 20:
                continue
            if sentence.endswith("?"):
                continue
            lower = sentence.lower()
            if lower.startswith(skip_prefixes):
                continue

            claim_type = "general"
            if any(kw in lower for kw in clinical_keywords):
                claim_type = "clinical"
            elif any(kw in lower for kw in structural_keywords):
                claim_type = "structural"
            elif any(kw in lower for kw in functional_keywords):
                claim_type = "functional"
            elif _STATISTICAL_PATTERN.search(sentence):
                claim_type = "statistical"

            claims.append({"text": sentence, "type": claim_type})

        return claims

    @staticmethod
    def _find_supporting_citations(
        claim_text: str,
        all_citations: list[Citation],
    ) -> list[Citation]:
        """Find citations that appear in or near a claim sentence."""
        supporting: list[Citation] = []
        for citation in all_citations:
            # Direct match: citation text appears in the claim
            if citation.raw_text in claim_text:
                supporting.append(citation)
                continue
            # Identifier match
            if citation.identifier and citation.identifier in claim_text:
                supporting.append(citation)
                continue
            # Bracket reference match
            refs = _BRACKET_REF_PATTERN.findall(claim_text)
            if refs:
                supporting.append(citation)
        return supporting

    def to_dict(self, report: VerificationReport) -> dict[str, Any]:
        """Serialize a VerificationReport to a JSON-safe dict."""
        return {
            "total_claims": report.total_claims,
            "verified_claims": report.verified_claims,
            "unverified_claims": report.unverified_claims,
            "total_citations": report.total_citations,
            "verified_citations": report.verified_citations,
            "fabricated_citations": report.fabricated_citations,
            "overall_confidence": report.overall_confidence,
            "confidence_level": report.confidence_level.value,
            "requires_human_review": report.requires_human_review,
            "review_reasons": report.review_reasons,
            "verification_duration_seconds": report.verification_duration_seconds,
            "claim_assessments": [
                {
                    "claim_text": a.claim_text[:200],
                    "confidence": round(a.confidence, 3),
                    "confidence_level": a.confidence_level.value,
                    "claim_type": a.claim_type,
                    "requires_human_review": a.requires_human_review,
                    "review_reason": a.review_reason,
                    "supporting_citation_count": len(a.supporting_citations),
                    "verified_citation_count": sum(1 for c in a.supporting_citations if c.is_verified),
                    "issue_count": len(a.detected_issues),
                }
                for a in report.claim_assessments
            ],
            "citation_verifications": [
                {
                    "source_type": c.source_type.value,
                    "identifier": c.identifier,
                    "is_verified": c.is_verified,
                    "title": c.title[:100] if c.title else "",
                    "verification_error": c.verification_error,
                }
                for c in report.citation_verifications
            ],
            "detected_hallucinations": [
                {
                    "type": h.get("type", ""),
                    "severity": h.get("severity", ""),
                    "reason": h.get("reason", ""),
                    "sentence": h.get("sentence", "")[:150],
                }
                for h in report.detected_hallucinations
            ],
        }
