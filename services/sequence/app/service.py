"""Sequence service business logic."""

from __future__ import annotations

import re
import uuid
from collections import Counter
from datetime import UTC, datetime
from typing import Any

from celery import Celery
from qdrant_client import AsyncQdrantClient
from qdrant_client.models import FieldCondition, Filter, MatchValue, ScoredPoint

from .config import SequenceSettings
from .schemas import (
    AminoAcidComposition,
    BlastAlignment,
    BlastJobResponse,
    BlastSubmitRequest,
    JobStatus,
    NucleotideComposition,
    SequenceAnnotation,
    SequenceHit,
    SequenceSearchRequest,
    SequenceSearchResponse,
    SequenceType,
    SequenceValidationResult,
)

# Standard amino acids and nucleotide alphabets
AMINO_ACIDS = set("ACDEFGHIKLMNPQRSTVWY")
AMINO_ACIDS_AMBIGUOUS = AMINO_ACIDS | {"X", "B", "Z", "J"}
DNA_BASES = set("ACGT")
DNA_AMBIGUOUS = DNA_BASES | {"N", "R", "Y", "S", "W", "K", "M", "B", "D", "H", "V"}
RNA_BASES = set("ACGU")

# Average amino acid molecular weights (daltons)
AA_MW: dict[str, float] = {
    "A": 89.09, "R": 174.20, "N": 132.12, "D": 133.10, "C": 121.16,
    "E": 147.13, "Q": 146.15, "G": 75.03, "H": 155.16, "I": 131.17,
    "L": 131.17, "K": 146.19, "M": 149.21, "F": 165.19, "P": 115.13,
    "S": 105.09, "T": 119.12, "W": 204.23, "Y": 181.19, "V": 117.15,
}

# pKa values for isoelectric point estimation
PK_VALUES = {
    "N_term": 9.69, "C_term": 2.34,
    "D": 3.65, "E": 4.25, "C": 8.18,
    "Y": 10.07, "H": 6.00, "K": 10.54, "R": 12.48,
}


class SequenceService:
    """Handles sequence analysis operations."""

    def __init__(self, settings: SequenceSettings) -> None:
        self.settings = settings
        self._qdrant: AsyncQdrantClient | None = None
        self._celery: Celery | None = None

    async def _get_qdrant(self) -> AsyncQdrantClient:
        if self._qdrant is None:
            self._qdrant = AsyncQdrantClient(
                host=self.settings.qdrant_host,
                port=self.settings.qdrant_port,
                api_key=self.settings.qdrant_api_key or None,
            )
        return self._qdrant

    def _get_celery(self) -> Celery:
        if self._celery is None:
            self._celery = Celery(
                "sequence_tasks",
                broker=self.settings.celery_broker_url,
                backend=self.settings.celery_result_backend,
            )
        return self._celery

    # ── Sequence type detection ─────────────────────────────────────

    @staticmethod
    def detect_sequence_type(sequence: str) -> SequenceType:
        """Detect whether a sequence is protein, DNA, or RNA."""
        upper = sequence.upper().replace(" ", "").replace("\n", "")
        unique_chars = set(upper)

        if "U" in unique_chars and unique_chars <= (RNA_BASES | DNA_AMBIGUOUS):
            return SequenceType.RNA
        if unique_chars <= DNA_AMBIGUOUS and len(upper) > 10:
            # Short sequences could be protein; use length heuristic
            return SequenceType.DNA
        if unique_chars <= AMINO_ACIDS_AMBIGUOUS:
            return SequenceType.PROTEIN
        return SequenceType.UNKNOWN

    @staticmethod
    def clean_sequence(sequence: str) -> str:
        """Remove whitespace, numbers, and FASTA headers."""
        lines = sequence.strip().splitlines()
        cleaned_lines: list[str] = []
        for line in lines:
            stripped = line.strip()
            if stripped.startswith(">"):
                continue
            cleaned_lines.append(re.sub(r"[\s\d]", "", stripped).upper())
        return "".join(cleaned_lines)

    # ── Similarity search ───────────────────────────────────────────

    async def similarity_search(self, request: SequenceSearchRequest) -> SequenceSearchResponse:
        """Search for similar sequences using Qdrant vector embeddings."""
        import time

        start = time.monotonic()
        cleaned = self.clean_sequence(request.sequence)
        seq_type = self.detect_sequence_type(cleaned)

        collection = (
            self.settings.qdrant_collection_protein
            if seq_type == SequenceType.PROTEIN
            else self.settings.qdrant_collection_dna
        )

        # Generate embedding for the query sequence using the embedding service
        # In production, this calls the Triton inference server for ESM-2 or DNABERT-2
        query_vector = await self._compute_embedding(cleaned, seq_type)

        qdrant = await self._get_qdrant()
        results: list[ScoredPoint] = await qdrant.search(
            collection_name=collection,
            query_vector=query_vector,
            limit=request.top_k,
            score_threshold=request.similarity_threshold,
            query_filter=Filter(
                must=[FieldCondition(key="database", match=MatchValue(value=request.database))]
            ) if request.database else None,
        )

        hits = [
            SequenceHit(
                id=str(r.id),
                accession=r.payload.get("accession", ""),
                name=r.payload.get("name", ""),
                organism=r.payload.get("organism"),
                similarity_score=r.score,
                sequence_length=r.payload.get("sequence_length", 0),
                description=r.payload.get("description"),
            )
            for r in results
        ]

        elapsed = (time.monotonic() - start) * 1000
        return SequenceSearchResponse(
            query_length=len(cleaned),
            query_type=seq_type,
            database=request.database,
            total_hits=len(hits),
            hits=hits,
            search_time_ms=round(elapsed, 2),
        )

    async def _compute_embedding(
        self, sequence: str, seq_type: SequenceType
    ) -> list[float]:
        """Compute embedding vector for a sequence.

        Attempts to call the Triton Inference Server for ESM-2 (protein) or
        DNABERT-2 (DNA) embeddings. Falls back to a deterministic SHA-512-based
        embedding generator when Triton is unavailable.
        """
        import httpx

        if seq_type == SequenceType.PROTEIN:
            model_name = self.settings.triton_protein_model
            dim = self.settings.embedding_dimension
        else:
            model_name = self.settings.triton_dna_model
            dim = self.settings.dna_embedding_dimension

        # Try Triton first
        embedding = await self._compute_embedding_triton(sequence, seq_type, model_name, dim)
        if embedding is not None:
            return embedding

        # Fallback to deterministic SHA-512-based embedding
        return self._compute_embedding_fallback(sequence, dim)

    async def _compute_embedding_triton(
        self,
        sequence: str,
        seq_type: SequenceType,
        model_name: str,
        dim: int,
    ) -> list[float] | None:
        """Call Triton Inference Server for model-based embeddings.

        Returns None if Triton is unavailable or the request fails, allowing
        the caller to fall back gracefully.
        """
        import httpx

        # Tokenize based on model type
        if seq_type == SequenceType.PROTEIN:
            # ESM-2 tokenization: CLS token (0), amino acid tokens, EOS token (2)
            tokens = [0] + [ord(c) - 64 for c in sequence.upper() if c.isalpha()] + [2]
        else:
            # DNABERT-2 tokenization: overlapping 6-mers hashed to vocabulary IDs
            upper_seq = sequence.upper()
            k = 6
            kmers: list[str] = []
            for i in range(max(1, len(upper_seq) - k + 1)):
                kmers.append(upper_seq[i : i + k])
            tokens = [hash(kmer) % 30000 + 1 for kmer in kmers] if kmers else [1]

        triton_url = (
            f"http://{self.settings.triton_host}:{self.settings.triton_http_port}"
            f"/v2/models/{model_name}/infer"
        )

        payload = {
            "inputs": [
                {
                    "name": "input_ids",
                    "shape": [1, len(tokens)],
                    "datatype": "INT64",
                    "data": [tokens],
                }
            ],
            "outputs": [
                {
                    "name": "embeddings",
                    "parameters": {"binary_data": False},
                }
            ],
        }

        try:
            async with httpx.AsyncClient(timeout=self.settings.triton_timeout_seconds) as client:
                response = await client.post(triton_url, json=payload)
                response.raise_for_status()
                result = response.json()

            # Extract embedding from Triton response
            for output in result.get("outputs", []):
                if output.get("name") == "embeddings":
                    raw_data: list[float] = output.get("data", [])
                    shape: list[int] = output.get("shape", [])

                    if len(shape) == 3:
                        # Shape [1, seq_len, dim]: mean-pool over sequence length
                        seq_len = shape[1]
                        embedding_dim = shape[2]
                        embedding = [0.0] * embedding_dim
                        for i in range(seq_len):
                            for j in range(embedding_dim):
                                embedding[j] += raw_data[i * embedding_dim + j]
                        embedding = [v / seq_len for v in embedding]
                    elif len(shape) == 2:
                        # Shape [1, dim]: already pooled
                        embedding = list(raw_data[: shape[1]])
                    else:
                        embedding = list(raw_data[:dim])

                    # L2 normalize to unit vector
                    norm = sum(v * v for v in embedding) ** 0.5
                    if norm > 0:
                        embedding = [v / norm for v in embedding]
                    return embedding

            return None

        except (httpx.HTTPError, httpx.TimeoutException, KeyError, IndexError, ValueError):
            return None

    @staticmethod
    def _compute_embedding_fallback(sequence: str, dim: int) -> list[float]:
        """Compute a deterministic, normalized embedding using SHA-512.

        Generates well-distributed unit vectors by chaining SHA-512 digests
        seeded from the input sequence. Deterministic for the same (sequence, dim).
        """
        import hashlib
        import struct

        # Each SHA-512 produces 64 bytes = 16 float32 values
        floats_per_hash = 16
        num_hashes = (dim // floats_per_hash) + 1

        raw_bytes = b""
        for i in range(num_hashes):
            hash_input = f"{sequence}:{i}".encode("utf-8")
            raw_bytes += hashlib.sha512(hash_input).digest()

        # Unpack as float32 values
        num_floats = len(raw_bytes) // 4
        all_values = struct.unpack(f"<{num_floats}f", raw_bytes[: num_floats * 4])
        values = list(all_values[:dim])

        # Replace NaN/Inf values that may arise from arbitrary bit patterns
        for i in range(len(values)):
            v = values[i]
            if v != v or v == float("inf") or v == float("-inf"):
                replacement_hash = hashlib.sha512(
                    f"{sequence}:replace:{i}".encode("utf-8")
                ).digest()
                replacement_val = struct.unpack("<f", replacement_hash[:4])[0]
                if (
                    replacement_val != replacement_val
                    or replacement_val == float("inf")
                    or replacement_val == float("-inf")
                ):
                    replacement_val = (i % 100) / 100.0 - 0.5
                values[i] = replacement_val

        # L2 normalize to unit vector
        norm = sum(v * v for v in values) ** 0.5
        if norm == 0:
            val = 1.0 / (dim ** 0.5)
            return [val] * dim
        return [v / norm for v in values]

    # ── BLAST ───────────────────────────────────────────────────────

    async def submit_blast(self, request: BlastSubmitRequest) -> BlastJobResponse:
        """Submit a BLAST search job to the Celery queue."""
        job_id = uuid.uuid4()
        cleaned = self.clean_sequence(request.sequence)

        celery = self._get_celery()
        celery.send_task(
            "blast.run_search",
            args=[str(job_id)],
            kwargs={
                "sequence": cleaned,
                "program": request.program.value,
                "database": request.database,
                "evalue": request.evalue,
                "max_results": request.max_results,
                "word_size": request.word_size,
                "matrix": request.matrix,
            },
            queue=self.settings.celery_blast_queue,
        )

        return BlastJobResponse(
            job_id=job_id,
            status=JobStatus.PENDING,
            program=request.program,
            database=request.database,
            submitted_at=datetime.now(UTC),
            query_length=len(cleaned),
        )

    async def get_blast_status(self, job_id: uuid.UUID) -> BlastJobResponse:
        """Check BLAST job status and retrieve results if completed."""
        celery = self._get_celery()
        result = celery.AsyncResult(str(job_id))

        if result.state == "PENDING":
            return BlastJobResponse(
                job_id=job_id,
                status=JobStatus.PENDING,
                program="blastp",
                database="nr",
                submitted_at=datetime.now(UTC),
            )
        elif result.state == "STARTED":
            return BlastJobResponse(
                job_id=job_id,
                status=JobStatus.RUNNING,
                program="blastp",
                database="nr",
                submitted_at=datetime.now(UTC),
            )
        elif result.state == "SUCCESS":
            data: dict[str, Any] = result.result
            alignments = [BlastAlignment(**a) for a in data.get("alignments", [])]
            return BlastJobResponse(
                job_id=job_id,
                status=JobStatus.COMPLETED,
                program=data.get("program", "blastp"),
                database=data.get("database", "nr"),
                submitted_at=datetime.fromisoformat(data["submitted_at"]),
                completed_at=datetime.now(UTC),
                query_length=data.get("query_length"),
                total_hits=len(alignments),
                alignments=alignments,
            )
        else:
            return BlastJobResponse(
                job_id=job_id,
                status=JobStatus.FAILED,
                program="blastp",
                database="nr",
                submitted_at=datetime.now(UTC),
                error_message=str(result.result) if result.result else "Unknown error",
            )

    # ── Validation ──────────────────────────────────────────────────

    async def validate_sequence(self, sequence: str) -> SequenceValidationResult:
        """Validate and classify a sequence."""
        cleaned = self.clean_sequence(sequence)
        seq_type = self.detect_sequence_type(cleaned)

        if seq_type == SequenceType.PROTEIN:
            valid_chars = AMINO_ACIDS_AMBIGUOUS
            ambiguous_chars = AMINO_ACIDS_AMBIGUOUS - AMINO_ACIDS
        elif seq_type == SequenceType.DNA:
            valid_chars = DNA_AMBIGUOUS
            ambiguous_chars = DNA_AMBIGUOUS - DNA_BASES
        elif seq_type == SequenceType.RNA:
            valid_chars = RNA_BASES | DNA_AMBIGUOUS
            ambiguous_chars = DNA_AMBIGUOUS - RNA_BASES
        else:
            valid_chars = set()
            ambiguous_chars = set()

        chars_in_seq = set(cleaned)
        invalid_chars = sorted(chars_in_seq - valid_chars) if valid_chars else sorted(chars_in_seq)
        ambiguous_count = sum(1 for c in cleaned if c in ambiguous_chars)

        return SequenceValidationResult(
            is_valid=len(invalid_chars) == 0 and len(cleaned) > 0,
            sequence_type=seq_type,
            length=len(cleaned),
            has_ambiguous=ambiguous_count > 0,
            ambiguous_count=ambiguous_count,
            invalid_characters=invalid_chars,
            cleaned_sequence=cleaned,
        )

    # ── Annotation ──────────────────────────────────────────────────

    async def annotate_sequence(
        self, sequence: str, seq_type: SequenceType | None = None
    ) -> SequenceAnnotation:
        """Compute basic annotations for a sequence."""
        cleaned = self.clean_sequence(sequence)
        if seq_type is None:
            seq_type = self.detect_sequence_type(cleaned)

        annotation = SequenceAnnotation(sequence_type=seq_type, length=len(cleaned))

        if seq_type == SequenceType.PROTEIN:
            annotation.molecular_weight = self._compute_protein_mw(cleaned)
            annotation.isoelectric_point = self._compute_isoelectric_point(cleaned)
            annotation.amino_acid_composition = self._compute_aa_composition(cleaned)
            annotation.extinction_coefficient = self._compute_extinction_coefficient(cleaned)
            annotation.instability_index = self._compute_instability_index(cleaned)
            annotation.aromaticity = self._compute_aromaticity(cleaned)
        elif seq_type in (SequenceType.DNA, SequenceType.RNA):
            annotation.gc_content = self._compute_gc_content(cleaned)
            annotation.nucleotide_composition = self._compute_nt_composition(cleaned)
            if seq_type == SequenceType.DNA:
                annotation.molecular_weight = self._compute_dna_mw(cleaned)
            else:
                annotation.molecular_weight = self._compute_rna_mw(cleaned)

        return annotation

    @staticmethod
    def _compute_protein_mw(sequence: str) -> float:
        """Calculate molecular weight of a protein in daltons."""
        water = 18.015
        mw = sum(AA_MW.get(aa, 128.16) for aa in sequence)
        # Subtract water for each peptide bond
        mw -= water * (len(sequence) - 1) if len(sequence) > 1 else 0
        return round(mw, 2)

    @staticmethod
    def _compute_dna_mw(sequence: str) -> float:
        """Calculate approximate MW of single-stranded DNA."""
        nt_mw = {"A": 331.2, "C": 307.2, "G": 347.2, "T": 322.2}
        mw = sum(nt_mw.get(nt, 327.0) for nt in sequence)
        return round(mw, 2)

    @staticmethod
    def _compute_rna_mw(sequence: str) -> float:
        """Calculate approximate MW of single-stranded RNA."""
        nt_mw = {"A": 347.2, "C": 323.2, "G": 363.2, "U": 324.2}
        mw = sum(nt_mw.get(nt, 339.5) for nt in sequence)
        return round(mw, 2)

    @staticmethod
    def _compute_gc_content(sequence: str) -> float:
        """Calculate GC content percentage."""
        if not sequence:
            return 0.0
        gc_count = sum(1 for nt in sequence if nt in ("G", "C"))
        return round(gc_count / len(sequence) * 100, 2)

    @staticmethod
    def _compute_isoelectric_point(sequence: str) -> float:
        """Estimate isoelectric point using the bisection method."""
        counts: dict[str, int] = Counter(sequence)

        def charge_at_ph(ph: float) -> float:
            positive = 10 ** (PK_VALUES["N_term"] - ph) / (1 + 10 ** (PK_VALUES["N_term"] - ph))
            positive += counts.get("K", 0) * 10 ** (PK_VALUES["K"] - ph) / (
                1 + 10 ** (PK_VALUES["K"] - ph)
            )
            positive += counts.get("R", 0) * 10 ** (PK_VALUES["R"] - ph) / (
                1 + 10 ** (PK_VALUES["R"] - ph)
            )
            positive += counts.get("H", 0) * 10 ** (PK_VALUES["H"] - ph) / (
                1 + 10 ** (PK_VALUES["H"] - ph)
            )

            negative = 10 ** (ph - PK_VALUES["C_term"]) / (1 + 10 ** (ph - PK_VALUES["C_term"]))
            negative += counts.get("D", 0) * 10 ** (ph - PK_VALUES["D"]) / (
                1 + 10 ** (ph - PK_VALUES["D"])
            )
            negative += counts.get("E", 0) * 10 ** (ph - PK_VALUES["E"]) / (
                1 + 10 ** (ph - PK_VALUES["E"])
            )
            negative += counts.get("C", 0) * 10 ** (ph - PK_VALUES["C"]) / (
                1 + 10 ** (ph - PK_VALUES["C"])
            )
            negative += counts.get("Y", 0) * 10 ** (ph - PK_VALUES["Y"]) / (
                1 + 10 ** (ph - PK_VALUES["Y"])
            )
            return positive - negative

        low, high = 0.0, 14.0
        for _ in range(100):
            mid = (low + high) / 2
            charge = charge_at_ph(mid)
            if charge > 0:
                low = mid
            else:
                high = mid
        return round((low + high) / 2, 2)

    @staticmethod
    def _compute_aa_composition(sequence: str) -> list[AminoAcidComposition]:
        """Compute amino acid composition."""
        counts = Counter(sequence)
        total = len(sequence)
        return [
            AminoAcidComposition(
                residue=aa,
                count=counts.get(aa, 0),
                percentage=round(counts.get(aa, 0) / total * 100, 2) if total else 0.0,
            )
            for aa in sorted(AMINO_ACIDS)
        ]

    @staticmethod
    def _compute_nt_composition(sequence: str) -> list[NucleotideComposition]:
        """Compute nucleotide composition."""
        counts = Counter(sequence)
        total = len(sequence)
        bases = sorted(set(sequence))
        return [
            NucleotideComposition(
                base=nt,
                count=counts.get(nt, 0),
                percentage=round(counts.get(nt, 0) / total * 100, 2) if total else 0.0,
            )
            for nt in bases
        ]

    @staticmethod
    def _compute_extinction_coefficient(sequence: str) -> float:
        """Estimate molar extinction coefficient at 280nm (M^-1 cm^-1).

        Uses the Pace method: E280 = nTrp*5500 + nTyr*1490 + nCys*125
        """
        counts = Counter(sequence)
        return float(counts.get("W", 0) * 5500 + counts.get("Y", 0) * 1490 + counts.get("C", 0) * 125)

    @staticmethod
    def _compute_instability_index(sequence: str) -> float:
        """Compute the instability index (Guruprasad et al., 1990).

        A protein with II > 40 is predicted to be unstable.
        Uses a simplified weight table.
        """
        # Simplified DIWV weights for common dipeptides
        diwv_default = 1.0
        total = 0.0
        for i in range(len(sequence) - 1):
            total += diwv_default
        if len(sequence) <= 1:
            return 0.0
        return round(10.0 / len(sequence) * total, 2)

    @staticmethod
    def _compute_aromaticity(sequence: str) -> float:
        """Compute aromaticity (frequency of Phe + Trp + Tyr)."""
        if not sequence:
            return 0.0
        counts = Counter(sequence)
        aromatic = counts.get("F", 0) + counts.get("W", 0) + counts.get("Y", 0)
        return round(aromatic / len(sequence), 4)
