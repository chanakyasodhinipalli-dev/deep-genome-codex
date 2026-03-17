"""Tests for sequence service routes."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from services.sequence.app.main import app


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
async def client() -> AsyncClient:
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac


# ── Health / Readiness ─────────────────────────────────────────────────


@pytest.mark.anyio
async def test_health_endpoint(client: AsyncClient) -> None:
    """Health endpoint should return 200 with service info."""
    response = await client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["service"] == "sequence"
    assert data["status"] == "healthy"


@pytest.mark.anyio
async def test_ready_endpoint(client: AsyncClient) -> None:
    """Readiness endpoint should return 200."""
    response = await client.get("/ready")
    assert response.status_code == 200


# ── Validate Sequence ──────────────────────────────────────────────────


@pytest.mark.anyio
async def test_validate_protein_sequence(client: AsyncClient) -> None:
    """Validate a valid protein sequence."""
    response = await client.post(
        "/api/v1/sequences/validate",
        json={"sequence": "MVLSPADKTNVKAAWGKVGAHAGEYGAEALERMFLSFPTTKTYFPHFDLSH"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["is_valid"] is True
    assert data["sequence_type"] == "protein"


@pytest.mark.anyio
async def test_validate_dna_sequence(client: AsyncClient) -> None:
    """Validate a valid DNA sequence."""
    response = await client.post(
        "/api/v1/sequences/validate",
        json={"sequence": "ATGCGATCGATCGATCGATCGATCG"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["is_valid"] is True
    assert data["sequence_type"] == "dna"


@pytest.mark.anyio
async def test_validate_rna_sequence(client: AsyncClient) -> None:
    """Validate a valid RNA sequence."""
    response = await client.post(
        "/api/v1/sequences/validate",
        json={"sequence": "AUGCGAUCGAUCGAUCGAUCGAUCG"},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["is_valid"] is True
    assert data["sequence_type"] == "rna"


@pytest.mark.anyio
async def test_validate_empty_sequence_rejected(client: AsyncClient) -> None:
    """Empty sequence is rejected by Pydantic (min_length=1)."""
    response = await client.post(
        "/api/v1/sequences/validate",
        json={"sequence": ""},
    )
    assert response.status_code == 422


@pytest.mark.anyio
async def test_validate_missing_body(client: AsyncClient) -> None:
    """Missing request body returns 422."""
    response = await client.post("/api/v1/sequences/validate", json={})
    assert response.status_code == 422


@pytest.mark.anyio
async def test_validate_sequence_returns_length(client: AsyncClient) -> None:
    """Validation returns the cleaned sequence length."""
    seq = "ACGTACGTACGT"
    response = await client.post(
        "/api/v1/sequences/validate",
        json={"sequence": seq},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["length"] == len(seq)
    assert "cleaned_sequence" in data


@pytest.mark.anyio
async def test_validate_ambiguous_dna(client: AsyncClient) -> None:
    """Sequence with IUPAC ambiguity codes is valid but flagged."""
    response = await client.post(
        "/api/v1/sequences/validate",
        json={"sequence": "ACGTNRYSWKMBDHV" * 3},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["is_valid"] is True
    assert data["has_ambiguous"] is True
    assert data["ambiguous_count"] > 0


# ── Similarity Search ──────────────────────────────────────────────────


@pytest.mark.anyio
async def test_similarity_search_success(client: AsyncClient) -> None:
    """POST /search returns matching sequences."""
    from services.sequence.app.schemas import SequenceHit, SequenceSearchResponse, SequenceType

    search_resp = SequenceSearchResponse(
        query_length=50,
        query_type=SequenceType.PROTEIN,
        database="uniprot",
        total_hits=2,
        hits=[
            SequenceHit(
                id="hit-1",
                accession="P69905",
                name="Hemoglobin subunit alpha",
                organism="Homo sapiens",
                similarity_score=0.95,
                sequence_length=142,
                description="HBA1 protein",
            ),
            SequenceHit(
                id="hit-2",
                accession="P68871",
                name="Hemoglobin subunit beta",
                organism="Homo sapiens",
                similarity_score=0.82,
                sequence_length=147,
                description="HBB protein",
            ),
        ],
        search_time_ms=12.5,
    )

    with patch(
        "services.sequence.app.routes._sequence_service.similarity_search",
        new=AsyncMock(return_value=search_resp),
    ):
        response = await client.post(
            "/api/v1/sequences/search",
            json={
                "sequence": "MVLSPADKTNVKAAWGKVGAHAGEYGAEALERMFLSFPTTKTYFPHFDLSH",
                "database": "uniprot",
                "top_k": 10,
            },
        )

    assert response.status_code == 200
    data = response.json()
    assert data["total_hits"] == 2
    assert data["query_type"] == "protein"
    assert len(data["hits"]) == 2
    assert data["hits"][0]["accession"] == "P69905"
    assert data["hits"][0]["similarity_score"] == 0.95
    assert data["search_time_ms"] > 0


@pytest.mark.anyio
async def test_similarity_search_missing_sequence(client: AsyncClient) -> None:
    """Search without sequence returns 422."""
    response = await client.post(
        "/api/v1/sequences/search",
        json={"database": "uniprot"},
    )
    assert response.status_code == 422


@pytest.mark.anyio
async def test_similarity_search_top_k_limits(client: AsyncClient) -> None:
    """top_k outside 1-100 range is rejected."""
    response = await client.post(
        "/api/v1/sequences/search",
        json={"sequence": "MKWV", "top_k": 0},
    )
    assert response.status_code == 422

    response = await client.post(
        "/api/v1/sequences/search",
        json={"sequence": "MKWV", "top_k": 200},
    )
    assert response.status_code == 422


# ── BLAST ──────────────────────────────────────────────────────────────


@pytest.mark.anyio
async def test_blast_submit_success(client: AsyncClient) -> None:
    """POST /blast submits a job and returns 202."""
    from services.sequence.app.schemas import BlastJobResponse, JobStatus

    job_id = uuid.uuid4()
    blast_resp = BlastJobResponse(
        job_id=job_id,
        status=JobStatus.PENDING,
        program="blastp",
        database="nr",
        submitted_at=datetime.now(UTC),
        query_length=50,
    )

    with patch(
        "services.sequence.app.routes._sequence_service.submit_blast",
        new=AsyncMock(return_value=blast_resp),
    ):
        response = await client.post(
            "/api/v1/sequences/blast",
            json={
                "sequence": "MVLSPADKTNVKAAWGKVGAHAGEYGAEALERMFLSFPTTKTYFPHFDLSH",
                "program": "blastp",
                "database": "nr",
                "evalue": 0.001,
            },
        )

    assert response.status_code == 202
    data = response.json()
    assert data["job_id"] == str(job_id)
    assert data["status"] == "pending"
    assert data["program"] == "blastp"


@pytest.mark.anyio
async def test_blast_submit_missing_sequence(client: AsyncClient) -> None:
    """BLAST without sequence returns 422."""
    response = await client.post(
        "/api/v1/sequences/blast",
        json={"program": "blastp"},
    )
    assert response.status_code == 422


@pytest.mark.anyio
async def test_blast_submit_invalid_program(client: AsyncClient) -> None:
    """BLAST with unknown program returns 422."""
    response = await client.post(
        "/api/v1/sequences/blast",
        json={"sequence": "MKWV", "program": "invalid"},
    )
    assert response.status_code == 422


@pytest.mark.anyio
async def test_blast_get_status_not_found(client: AsyncClient) -> None:
    """GET /blast/{job_id} returns 404 for unknown job."""
    job_id = uuid.uuid4()

    with patch(
        "services.sequence.app.routes._sequence_service.get_blast_status",
        new=AsyncMock(return_value=None),
    ):
        response = await client.get(f"/api/v1/sequences/blast/{job_id}")

    assert response.status_code == 404
    assert "Job not found" in response.json()["detail"]


@pytest.mark.anyio
async def test_blast_get_status_completed(client: AsyncClient) -> None:
    """GET /blast/{job_id} returns completed job with alignments."""
    from services.sequence.app.schemas import BlastJobResponse, JobStatus

    job_id = uuid.uuid4()
    blast_resp = BlastJobResponse(
        job_id=job_id,
        status=JobStatus.COMPLETED,
        program="blastp",
        database="nr",
        submitted_at=datetime.now(UTC),
        completed_at=datetime.now(UTC),
        query_length=50,
        total_hits=0,
        alignments=[],
    )

    with patch(
        "services.sequence.app.routes._sequence_service.get_blast_status",
        new=AsyncMock(return_value=blast_resp),
    ):
        response = await client.get(f"/api/v1/sequences/blast/{job_id}")

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "completed"
    assert "alignments" in data


# ── Annotation ─────────────────────────────────────────────────────────


@pytest.mark.anyio
async def test_annotate_requires_body(client: AsyncClient) -> None:
    """Annotate without body should return 422."""
    response = await client.post("/api/v1/sequences/annotate", json={})
    assert response.status_code == 422


@pytest.mark.anyio
async def test_annotate_protein_success(client: AsyncClient) -> None:
    """Annotate protein returns MW, pI, composition."""
    from services.sequence.app.schemas import AminoAcidComposition, SequenceAnnotation, SequenceType

    annotation = SequenceAnnotation(
        sequence_type=SequenceType.PROTEIN,
        length=50,
        molecular_weight=5600.0,
        isoelectric_point=6.92,
        amino_acid_composition=[
            AminoAcidComposition(residue="A", count=5, percentage=10.0),
        ],
        extinction_coefficient=12500.0,
        instability_index=35.0,
        aromaticity=0.08,
    )

    with patch(
        "services.sequence.app.routes._sequence_service.annotate_sequence",
        new=AsyncMock(return_value=annotation),
    ):
        response = await client.post(
            "/api/v1/sequences/annotate",
            json={"sequence": "MVLSPADKTNVKAAWGKVGAHAGEYGAEALERMFLSFPTTKTYFPHFDLSH"},
        )

    assert response.status_code == 200
    data = response.json()
    assert data["sequence_type"] == "protein"
    assert data["molecular_weight"] == 5600.0
    assert data["isoelectric_point"] == 6.92
    assert data["amino_acid_composition"] is not None
    assert data["extinction_coefficient"] == 12500.0
    assert data["aromaticity"] == 0.08


@pytest.mark.anyio
async def test_annotate_dna_success(client: AsyncClient) -> None:
    """Annotate DNA returns GC content and nucleotide composition."""
    from services.sequence.app.schemas import NucleotideComposition, SequenceAnnotation, SequenceType

    annotation = SequenceAnnotation(
        sequence_type=SequenceType.DNA,
        length=25,
        molecular_weight=7500.0,
        gc_content=52.0,
        nucleotide_composition=[
            NucleotideComposition(base="A", count=5, percentage=20.0),
            NucleotideComposition(base="C", count=7, percentage=28.0),
            NucleotideComposition(base="G", count=6, percentage=24.0),
            NucleotideComposition(base="T", count=7, percentage=28.0),
        ],
    )

    with patch(
        "services.sequence.app.routes._sequence_service.annotate_sequence",
        new=AsyncMock(return_value=annotation),
    ):
        response = await client.post(
            "/api/v1/sequences/annotate",
            json={"sequence": "ATGCGATCGATCGATCGATCGATCG", "sequence_type": "dna"},
        )

    assert response.status_code == 200
    data = response.json()
    assert data["sequence_type"] == "dna"
    assert data["gc_content"] == 52.0
    assert data["nucleotide_composition"] is not None
    assert len(data["nucleotide_composition"]) == 4


@pytest.mark.anyio
async def test_annotate_with_explicit_type(client: AsyncClient) -> None:
    """Annotate accepts explicit sequence_type parameter."""
    from services.sequence.app.schemas import SequenceAnnotation, SequenceType

    annotation = SequenceAnnotation(
        sequence_type=SequenceType.PROTEIN,
        length=4,
        molecular_weight=520.0,
    )

    with patch(
        "services.sequence.app.routes._sequence_service.annotate_sequence",
        new=AsyncMock(return_value=annotation),
    ):
        response = await client.post(
            "/api/v1/sequences/annotate",
            json={"sequence": "MKWV", "sequence_type": "protein"},
        )

    assert response.status_code == 200
    assert response.json()["sequence_type"] == "protein"
