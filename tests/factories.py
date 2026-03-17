"""Factory-boy model factories for Deep Genome Research tests.

Provides realistic test data factories for the core domain models. Each factory
generates valid random data using Faker so tests can create entities without
manually specifying every field.

Usage::

    from tests.factories import UserFactory, OrganizationFactory

    user = UserFactory()              # random user
    user = UserFactory(role="admin")  # override specific fields
    users = UserFactory.build_batch(5)  # five unsaved instances
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import factory
from faker import Faker

fake = Faker()

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _past_timestamp(max_days: int = 365) -> str:
    delta = timedelta(days=fake.random_int(min=0, max=max_days))
    return (datetime.now(UTC) - delta).isoformat()


def _uuid() -> str:
    return str(uuid.uuid4())


# ---------------------------------------------------------------------------
# Organization Factory
# ---------------------------------------------------------------------------


class OrganizationFactory(factory.Factory):
    """Factory for organization entities.

    Fields:
        id: UUID string
        name: Realistic company name
        slug: URL-safe slug derived from name
        plan: One of starter, professional, enterprise
        created_at: ISO timestamp in the past
        updated_at: ISO timestamp (>= created_at)
    """

    class Meta:
        model = dict

    id = factory.LazyFunction(_uuid)
    name = factory.LazyFunction(lambda: f"{fake.company()} Genomics")
    slug = factory.LazyAttribute(lambda o: o.name.lower().replace(" ", "-").replace(",", "").replace(".", "")[:48])
    plan = factory.LazyFunction(lambda: fake.random_element(elements=["starter", "professional", "enterprise"]))
    created_at = factory.LazyFunction(lambda: _past_timestamp(180))
    updated_at = factory.LazyFunction(_utc_now)


# ---------------------------------------------------------------------------
# User Factory
# ---------------------------------------------------------------------------


class UserFactory(factory.Factory):
    """Factory for user profile entities.

    Fields:
        id: UUID string
        email: Valid email address
        name: Full name
        avatar_url: Optional gravatar-style URL (None ~30% of the time)
        role: One of owner, admin, member, viewer
        org_id: UUID string linking to an organization
        is_active: Boolean (True by default)
        last_login_at: ISO timestamp
        created_at: ISO timestamp in the past
        updated_at: ISO timestamp
    """

    class Meta:
        model = dict

    id = factory.LazyFunction(_uuid)
    email = factory.LazyFunction(fake.email)
    name = factory.LazyFunction(fake.name)
    avatar_url = factory.LazyFunction(
        lambda: f"https://api.dicebear.com/7.x/avataaars/svg?seed={fake.user_name()}"
        if fake.boolean(chance_of_getting_true=70)
        else None
    )
    role = factory.LazyFunction(lambda: fake.random_element(elements=["owner", "admin", "member", "viewer"]))
    org_id = factory.LazyFunction(_uuid)
    is_active = factory.LazyFunction(lambda: fake.boolean(chance_of_getting_true=95))
    last_login_at = factory.LazyFunction(_utc_now)
    created_at = factory.LazyFunction(lambda: _past_timestamp(365))
    updated_at = factory.LazyFunction(_utc_now)


# ---------------------------------------------------------------------------
# Dataset Factory
# ---------------------------------------------------------------------------

_FILE_TYPES = ["fasta", "fastq", "vcf", "bam", "cram", "gff3", "bed", "csv", "tsv", "h5ad"]
_FILE_EXTENSIONS = {
    "fasta": ".fasta",
    "fastq": ".fastq.gz",
    "vcf": ".vcf.gz",
    "bam": ".bam",
    "cram": ".cram",
    "gff3": ".gff3",
    "bed": ".bed",
    "csv": ".csv",
    "tsv": ".tsv",
    "h5ad": ".h5ad",
}


class DatasetFactory(factory.Factory):
    """Factory for dataset entities.

    Fields:
        id: UUID string
        name: Descriptive dataset name (e.g., 'whole_exome_variants.vcf')
        description: Brief description of the dataset contents
        org_id: UUID string linking to an organization
        file_type: One of fasta, fastq, vcf, bam, cram, gff3, bed, csv, tsv, h5ad
        file_size: Realistic file size in bytes
        file_path: S3-style object path
        checksum_sha256: Hex-encoded SHA-256 checksum
        row_count: Number of records (where applicable)
        status: One of uploading, processing, ready, error
        created_at: ISO timestamp
        updated_at: ISO timestamp
    """

    class Meta:
        model = dict

    id = factory.LazyFunction(_uuid)
    name = factory.LazyAttribute(
        lambda o: f"{fake.word()}_{fake.word()}{_FILE_EXTENSIONS.get(o.file_type, '.dat')}"
    )
    description = factory.LazyFunction(
        lambda: fake.sentence(nb_words=10)
    )
    org_id = factory.LazyFunction(_uuid)
    file_type = factory.LazyFunction(lambda: fake.random_element(elements=_FILE_TYPES))
    file_size = factory.LazyFunction(lambda: fake.random_int(min=1024, max=50 * 1024 * 1024 * 1024))
    file_path = factory.LazyAttribute(
        lambda o: f"s3://dgr-datasets/{o.org_id}/{o.id}/{o.name}"
    )
    checksum_sha256 = factory.LazyFunction(lambda: fake.sha256())
    row_count = factory.LazyFunction(lambda: fake.random_int(min=100, max=10_000_000) if fake.boolean(chance_of_getting_true=80) else None)
    status = factory.LazyFunction(lambda: fake.random_element(elements=["uploading", "processing", "ready", "error"]))
    created_at = factory.LazyFunction(lambda: _past_timestamp(90))
    updated_at = factory.LazyFunction(_utc_now)


# ---------------------------------------------------------------------------
# Sequence Factory
# ---------------------------------------------------------------------------

_AMINO_ACIDS = "ACDEFGHIKLMNPQRSTVWY"
_DNA_BASES = "ATGC"
_RNA_BASES = "AUGC"


def _generate_sequence(seq_type: str, min_len: int = 50, max_len: int = 500) -> str:
    """Generate a random biological sequence of the given type."""
    length = fake.random_int(min=min_len, max=max_len)
    if seq_type == "protein":
        return "".join(fake.random_element(elements=list(_AMINO_ACIDS)) for _ in range(length))
    if seq_type == "rna":
        return "".join(fake.random_element(elements=list(_RNA_BASES)) for _ in range(length))
    # Default to DNA
    return "".join(fake.random_element(elements=list(_DNA_BASES)) for _ in range(length))


_SEQ_TYPES = ["dna", "rna", "protein"]

_GENE_NAMES = [
    "BRCA1", "BRCA2", "TP53", "EGFR", "KRAS", "BRAF", "PIK3CA", "PTEN",
    "APC", "CDKN2A", "RB1", "MYC", "ALK", "HER2", "FGFR2", "IDH1",
    "NRAS", "VHL", "CDH1", "MSH2", "MLH1", "ATM", "PALB2", "CHEK2",
]


class SequenceFactory(factory.Factory):
    """Factory for biological sequence entities.

    Fields:
        id: UUID string
        name: Gene or protein name with a descriptor
        description: Short description
        sequence: Valid biological sequence string
        seq_type: One of dna, rna, protein
        org_id: UUID string
        length: Length of the sequence
        organism: Scientific species name
        gene_name: Standard gene symbol
        accession: GenBank/UniProt-style accession number
        created_at: ISO timestamp
        updated_at: ISO timestamp
    """

    class Meta:
        model = dict

    id = factory.LazyFunction(_uuid)
    seq_type = factory.LazyFunction(lambda: fake.random_element(elements=_SEQ_TYPES))
    name = factory.LazyAttribute(
        lambda o: f"{fake.random_element(elements=_GENE_NAMES)}_{o.seq_type}_seq_{fake.random_int(min=1, max=999)}"
    )
    description = factory.LazyFunction(lambda: fake.sentence(nb_words=8))
    sequence = factory.LazyAttribute(lambda o: _generate_sequence(o.seq_type))
    org_id = factory.LazyFunction(_uuid)
    length = factory.LazyAttribute(lambda o: len(o.sequence))
    organism = factory.LazyFunction(
        lambda: fake.random_element(elements=[
            "Homo sapiens", "Mus musculus", "Drosophila melanogaster",
            "Saccharomyces cerevisiae", "Escherichia coli", "Danio rerio",
            "Arabidopsis thaliana", "Caenorhabditis elegans",
        ])
    )
    gene_name = factory.LazyFunction(lambda: fake.random_element(elements=_GENE_NAMES))
    accession = factory.LazyAttribute(
        lambda o: (
            f"NM_{fake.random_int(min=100000, max=999999)}.{fake.random_int(min=1, max=5)}"
            if o.seq_type == "dna"
            else f"P{fake.random_int(min=10000, max=99999)}"
            if o.seq_type == "protein"
            else f"NR_{fake.random_int(min=100000, max=999999)}.{fake.random_int(min=1, max=3)}"
        )
    )
    created_at = factory.LazyFunction(lambda: _past_timestamp(180))
    updated_at = factory.LazyFunction(_utc_now)


# ---------------------------------------------------------------------------
# Structure Prediction Factory
# ---------------------------------------------------------------------------

_PREDICTION_METHODS = ["chai-1", "boltz-2", "esmfold", "alphafold2", "rosettafold"]

_MINIMAL_PDB = """HEADER    PREDICTION                              01-JAN-25
TITLE     PREDICTED STRUCTURE
ATOM      1  N   ALA A   1       1.000   2.000   3.000  1.00 80.00           N
ATOM      2  CA  ALA A   1       2.000   3.000   4.000  1.00 85.00           C
ATOM      3  C   ALA A   1       3.000   4.000   5.000  1.00 82.00           C
ATOM      4  O   ALA A   1       3.500   5.000   5.500  1.00 78.00           O
ATOM      5  CB  ALA A   1       2.500   2.500   3.500  1.00 75.00           C
END
"""


class StructurePredictionFactory(factory.Factory):
    """Factory for protein structure prediction results.

    Fields:
        id: UUID string
        protein_id: UUID of the source protein/sequence
        protein_name: Human-readable protein name
        method: Prediction method used
        pdb_data: Minimal valid PDB format string
        confidence: Global confidence score (pLDDT-like, 0-100)
        residue_scores: Per-residue confidence scores
        rmsd: RMSD to reference structure (if available)
        template_used: PDB ID of template (if applicable)
        org_id: UUID string
        status: One of queued, running, completed, failed
        duration_seconds: Wall-clock time for prediction
        created_at: ISO timestamp
        updated_at: ISO timestamp
    """

    class Meta:
        model = dict

    id = factory.LazyFunction(_uuid)
    protein_id = factory.LazyFunction(_uuid)
    protein_name = factory.LazyFunction(
        lambda: f"{fake.random_element(elements=_GENE_NAMES)} protein"
    )
    method = factory.LazyFunction(lambda: fake.random_element(elements=_PREDICTION_METHODS))
    pdb_data = factory.LazyFunction(lambda: _MINIMAL_PDB)
    confidence = factory.LazyFunction(lambda: round(fake.pyfloat(min_value=40.0, max_value=98.0), 2))
    residue_scores = factory.LazyFunction(
        lambda: [round(fake.pyfloat(min_value=30.0, max_value=99.0), 1) for _ in range(fake.random_int(min=50, max=300))]
    )
    rmsd = factory.LazyFunction(
        lambda: round(fake.pyfloat(min_value=0.5, max_value=8.0), 3) if fake.boolean(chance_of_getting_true=60) else None
    )
    template_used = factory.LazyFunction(
        lambda: f"{fake.random_int(min=1, max=9)}{fake.lexify(text='???').upper()}" if fake.boolean(chance_of_getting_true=40) else None
    )
    org_id = factory.LazyFunction(_uuid)
    status = factory.LazyFunction(lambda: fake.random_element(elements=["queued", "running", "completed", "failed"]))
    duration_seconds = factory.LazyFunction(lambda: round(fake.pyfloat(min_value=5.0, max_value=3600.0), 1))
    created_at = factory.LazyFunction(lambda: _past_timestamp(60))
    updated_at = factory.LazyFunction(_utc_now)


# ---------------------------------------------------------------------------
# Research Workflow Factory
# ---------------------------------------------------------------------------

_AGENT_TYPES = [
    "research_orchestrator",
    "sequence_analysis",
    "structure_prediction",
    "pathway_analysis",
    "literature_mining",
    "variant_effect",
    "report_generation",
]

_WORKFLOW_STATUSES = ["pending", "running", "completed", "failed", "cancelled"]


class ResearchWorkflowFactory(factory.Factory):
    """Factory for research workflow entities.

    Fields:
        id: UUID string
        name: Descriptive workflow name
        description: What this workflow does
        status: Current workflow status
        org_id: UUID string
        user_id: UUID of the user who initiated the workflow
        agent_type: Primary agent type driving this workflow
        input_data: JSON-serializable input parameters
        output_data: JSON-serializable output (populated when complete)
        error_message: Error description (populated on failure)
        steps_total: Total number of steps in the workflow
        steps_completed: Number of steps completed so far
        started_at: ISO timestamp when execution began
        completed_at: ISO timestamp when execution finished
        created_at: ISO timestamp
        updated_at: ISO timestamp
    """

    class Meta:
        model = dict

    id = factory.LazyFunction(_uuid)
    name = factory.LazyFunction(
        lambda: f"{fake.random_element(elements=['BRCA1', 'TP53', 'EGFR', 'KRAS', 'ALK'])} "
        f"{fake.random_element(elements=['variant analysis', 'structure prediction', 'pathway enrichment', 'literature review', 'full characterization'])}"
    )
    description = factory.LazyFunction(lambda: fake.paragraph(nb_sentences=2))
    status = factory.LazyFunction(lambda: fake.random_element(elements=_WORKFLOW_STATUSES))
    org_id = factory.LazyFunction(_uuid)
    user_id = factory.LazyFunction(_uuid)
    agent_type = factory.LazyFunction(lambda: fake.random_element(elements=_AGENT_TYPES))
    input_data = factory.LazyFunction(
        lambda: {
            "query": fake.sentence(),
            "parameters": {
                "database": fake.random_element(elements=["nr", "swissprot", "pdb", "refseq"]),
                "evalue_threshold": fake.random_element(elements=[1e-5, 1e-10, 1e-20]),
                "max_results": fake.random_element(elements=[10, 50, 100, 500]),
            },
        }
    )
    output_data = factory.LazyAttribute(
        lambda o: {
            "summary": fake.paragraph(),
            "result_count": fake.random_int(min=0, max=500),
            "confidence": round(fake.pyfloat(min_value=0.5, max_value=1.0), 3),
        }
        if o.status == "completed"
        else None
    )
    error_message = factory.LazyAttribute(
        lambda o: fake.sentence() if o.status == "failed" else None
    )
    steps_total = factory.LazyFunction(lambda: fake.random_int(min=3, max=12))
    steps_completed = factory.LazyAttribute(
        lambda o: o.steps_total if o.status == "completed" else fake.random_int(min=0, max=o.steps_total - 1)
    )
    started_at = factory.LazyFunction(lambda: _past_timestamp(7))
    completed_at = factory.LazyAttribute(
        lambda o: _utc_now() if o.status in ("completed", "failed") else None
    )
    created_at = factory.LazyFunction(lambda: _past_timestamp(14))
    updated_at = factory.LazyFunction(_utc_now)


# ---------------------------------------------------------------------------
# Report Factory
# ---------------------------------------------------------------------------

_REPORT_FORMATS = ["pdf", "html", "markdown", "docx"]


class ReportFactory(factory.Factory):
    """Factory for analysis report entities.

    Fields:
        id: UUID string
        title: Report title
        description: Brief summary
        content: Report content in the specified format
        format: Output format (pdf, html, markdown, docx)
        org_id: UUID string
        user_id: UUID of the user who generated the report
        workflow_id: UUID of the originating workflow (if any)
        sections: List of section titles
        citation_count: Number of citations included
        word_count: Approximate word count
        file_path: S3 path to the rendered report file
        status: One of generating, ready, error
        created_at: ISO timestamp
        updated_at: ISO timestamp
    """

    class Meta:
        model = dict

    id = factory.LazyFunction(_uuid)
    title = factory.LazyFunction(
        lambda: f"{fake.random_element(elements=['Variant Effect Prediction', 'Structure Analysis', 'Pathway Enrichment', 'Literature Review', 'Multi-Omics Integration'])} Report — {fake.random_element(elements=_GENE_NAMES)}"
    )
    description = factory.LazyFunction(lambda: fake.paragraph(nb_sentences=2))
    content = factory.LazyFunction(
        lambda: "\n\n".join([
            f"# {fake.sentence(nb_words=4)}",
            fake.paragraph(nb_sentences=5),
            f"## {fake.sentence(nb_words=3)}",
            fake.paragraph(nb_sentences=8),
            f"## {fake.sentence(nb_words=3)}",
            fake.paragraph(nb_sentences=6),
            "## References",
            "\n".join(
                f"{i}. {fake.name()} et al. ({fake.year()}). {fake.sentence()} *{fake.company()}*."
                for i in range(1, fake.random_int(min=3, max=12))
            ),
        ])
    )
    format = factory.LazyFunction(lambda: fake.random_element(elements=_REPORT_FORMATS))
    org_id = factory.LazyFunction(_uuid)
    user_id = factory.LazyFunction(_uuid)
    workflow_id = factory.LazyFunction(
        lambda: _uuid() if fake.boolean(chance_of_getting_true=80) else None
    )
    sections = factory.LazyFunction(
        lambda: [
            "Executive Summary",
            "Methods",
            fake.random_element(elements=["Sequence Analysis", "Structure Prediction", "Variant Assessment"]),
            "Results",
            "Discussion",
            "References",
        ]
    )
    citation_count = factory.LazyFunction(lambda: fake.random_int(min=3, max=50))
    word_count = factory.LazyFunction(lambda: fake.random_int(min=500, max=15000))
    file_path = factory.LazyAttribute(
        lambda o: f"s3://dgr-reports/{o.org_id}/{o.id}/report.{o.format}"
    )
    status = factory.LazyFunction(lambda: fake.random_element(elements=["generating", "ready", "error"]))
    created_at = factory.LazyFunction(lambda: _past_timestamp(30))
    updated_at = factory.LazyFunction(_utc_now)
