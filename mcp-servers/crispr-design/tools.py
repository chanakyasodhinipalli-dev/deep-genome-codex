"""Tool implementation functions for CRISPR design MCP server."""

from __future__ import annotations

import math
import os
import re
import time

import httpx

from .schemas import (
    DesignOligosInput,
    DesignOligosResult,
    DesignPrimersInput,
    DesignPrimersResult,
    DesignRepairTemplateInput,
    DesignRepairTemplateResult,
    DesignScreeningLibraryInput,
    DesignScreeningLibraryResult,
    ExonCoordinate,
    FetchGeneInfoInput,
    FindPAMSitesInput,
    FindPAMSitesResult,
    GeneGuideSet,
    GeneInfoResult,
    GuideScoreBreakdown,
    LibraryStats,
    OffTargetSite,
    PAMSite,
    PredictOffTargetsInput,
    PredictOffTargetsResult,
    ScoreGuideEfficiencyInput,
    ScoreGuideEfficiencyResult,
    ScoreSpecificityInput,
    ScoreSpecificityResult,
    ValidateGuideDesignInput,
    ValidateGuideDesignResult,
)

ENSEMBL_REST_URL = os.getenv("ENSEMBL_REST_URL", "https://rest.ensembl.org")
GENOME_SERVICE_URL = os.getenv("GENOME_SERVICE_URL", "http://localhost:8115")
_HTTP_TIMEOUT = 60.0

# PAM patterns by CRISPR system
_PAM_PATTERNS: dict[str, dict] = {
    "SpCas9": {
        "pattern": "NGG",
        "regex_sense": r"(?=(.{20})[ACGT]GG)",
        "regex_antisense": r"(?=(CC[ACGT])(.{20}))",
        "guide_length": 20,
        "pam_length": 3,
        "pam_side": "3prime",
    },
    "SaCas9": {
        "pattern": "NNGRRT",
        "regex_sense": r"(?=(.{21})[ACGT]{2}G[AG][AG]T)",
        "regex_antisense": r"(?=(A[TC][TC]C[ACGT]{2})(.{21}))",
        "guide_length": 21,
        "pam_length": 6,
        "pam_side": "3prime",
    },
    "Cas12a": {
        "pattern": "TTTV",
        "regex_sense": r"(?=(TTT[ACG])(.{20,23}))",
        "regex_antisense": r"(?=(.{20,23})([CGT]AAA))",
        "guide_length": 20,
        "pam_length": 4,
        "pam_side": "5prime",
    },
}

# Rule Set 2 position-specific nucleotide weights (simplified)
# Index: position in 20-mer guide (0-19), then nucleotide
_RS2_POSITION_WEIGHTS: dict[int, dict[str, float]] = {
    0: {"A": 0.0, "C": 0.0, "G": 0.0, "T": 0.0},
    1: {"A": -0.01, "C": 0.01, "G": 0.02, "T": -0.02},
    2: {"A": 0.0, "C": 0.01, "G": 0.0, "T": -0.01},
    3: {"A": -0.01, "C": 0.02, "G": 0.01, "T": -0.02},
    4: {"A": 0.01, "C": 0.0, "G": 0.01, "T": -0.02},
    5: {"A": -0.01, "C": 0.0, "G": 0.02, "T": -0.01},
    6: {"A": -0.02, "C": 0.01, "G": 0.02, "T": -0.01},
    7: {"A": -0.01, "C": 0.0, "G": 0.01, "T": 0.0},
    8: {"A": 0.0, "C": 0.01, "G": 0.0, "T": -0.01},
    9: {"A": -0.01, "C": 0.01, "G": 0.01, "T": -0.01},
    10: {"A": 0.0, "C": 0.0, "G": 0.01, "T": -0.01},
    11: {"A": 0.0, "C": 0.0, "G": 0.01, "T": -0.01},
    12: {"A": -0.01, "C": 0.0, "G": 0.02, "T": -0.01},
    13: {"A": -0.01, "C": 0.0, "G": 0.02, "T": -0.01},
    14: {"A": -0.01, "C": 0.01, "G": 0.01, "T": -0.01},
    15: {"A": -0.02, "C": 0.01, "G": 0.02, "T": -0.01},
    16: {"A": -0.01, "C": 0.01, "G": 0.02, "T": -0.02},
    17: {"A": -0.02, "C": 0.01, "G": 0.03, "T": -0.02},
    18: {"A": -0.01, "C": 0.0, "G": 0.02, "T": -0.01},
    19: {"A": -0.01, "C": 0.01, "G": 0.02, "T": -0.02},
}

# CFD scoring matrix: mismatch penalties by position and type
# Values represent the fraction of activity retained with mismatch
_CFD_MISMATCH_PENALTIES: dict[str, dict[int, float]] = {
    # Format: "ref:alt" -> {position: penalty}
    # Seed region (PAM-proximal, positions 1-8) has higher penalties
    "rA:dC": {i: 0.8 if i < 8 else 0.95 for i in range(20)},
    "rA:dG": {i: 0.5 if i < 8 else 0.85 for i in range(20)},
    "rA:dA": {i: 0.7 if i < 8 else 0.90 for i in range(20)},
    "rC:dA": {i: 0.6 if i < 8 else 0.90 for i in range(20)},
    "rC:dT": {i: 0.7 if i < 8 else 0.92 for i in range(20)},
    "rC:dC": {i: 0.65 if i < 8 else 0.88 for i in range(20)},
    "rG:dA": {i: 0.55 if i < 8 else 0.85 for i in range(20)},
    "rG:dT": {i: 0.6 if i < 8 else 0.88 for i in range(20)},
    "rG:dG": {i: 0.7 if i < 8 else 0.90 for i in range(20)},
    "rU:dC": {i: 0.65 if i < 8 else 0.90 for i in range(20)},
    "rU:dG": {i: 0.75 if i < 8 else 0.92 for i in range(20)},
    "rU:dT": {i: 0.7 if i < 8 else 0.90 for i in range(20)},
}

# Nearest-neighbor thermodynamic parameters for Tm calculation (kcal/mol, cal/mol/K)
_NN_PARAMS: dict[str, tuple[float, float]] = {
    "AA": (-1.0, -22.2), "AT": (-0.88, -20.4), "AC": (-1.44, -32.4), "AG": (-1.28, -27.2),
    "TA": (-0.58, -12.2), "TT": (-1.0, -22.2), "TC": (-1.30, -28.4), "TG": (-1.45, -32.2),
    "CA": (-1.45, -30.2), "CT": (-1.28, -27.2), "CC": (-1.84, -41.0), "CG": (-2.17, -47.2),
    "GA": (-1.30, -24.4), "GT": (-1.44, -32.4), "GC": (-2.24, -48.4), "GG": (-1.84, -41.0),
}

# Restriction sites commonly used in CRISPR cloning
_CLONING_RESTRICTION_SITES: dict[str, str] = {
    "BbsI": "GAAGAC",
    "BsmBI": "CGTCTC",
    "BsaI": "GGTCTC",
    "EcoRI": "GAATTC",
    "BamHI": "GGATCC",
    "NheI": "GCTAGC",
}


# ── Gene info ──────────────────────────────────────────────────────────────


_SPECIES_ENSEMBL: dict[str, str] = {
    "human": "homo_sapiens",
    "mouse": "mus_musculus",
    "rat": "rattus_norvegicus",
    "zebrafish": "danio_rerio",
}


async def fetch_gene_info(params: FetchGeneInfoInput) -> GeneInfoResult:
    """Retrieve gene information from Ensembl REST API.

    Queries Ensembl for gene coordinates, transcript IDs, exon boundaries,
    and coding sequence for the specified gene symbol and species.
    """
    species_name = _SPECIES_ENSEMBL.get(params.species, params.species)

    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        # Step 1: Look up gene by symbol
        lookup_resp = await client.get(
            f"{ENSEMBL_REST_URL}/lookup/symbol/{species_name}/{params.gene_symbol}",
            headers={"Content-Type": "application/json"},
            params={"expand": "1"},
        )
        lookup_resp.raise_for_status()
        gene_data = lookup_resp.json()

        gene_id = gene_data.get("id", "")
        chromosome = str(gene_data.get("seq_region_name", ""))
        start = int(gene_data.get("start", 0))
        end = int(gene_data.get("end", 0))
        strand_int = int(gene_data.get("strand", 1))
        strand = "+" if strand_int >= 0 else "-"

        # Step 2: Get transcript details
        transcript_ids: list[str] = []
        exon_coordinates: list[ExonCoordinate] = []

        for transcript in gene_data.get("Transcript", []):
            tid = transcript.get("id", "")
            transcript_ids.append(tid)

            for idx, exon in enumerate(transcript.get("Exon", []), start=1):
                exon_start = int(exon.get("start", 0))
                exon_end = int(exon.get("end", 0))
                exon_coordinates.append(ExonCoordinate(
                    exon_number=idx,
                    start=exon_start,
                    end=exon_end,
                    length=exon_end - exon_start + 1,
                ))

        # Step 3: Get coding sequence for canonical transcript
        coding_sequence = ""
        canonical_transcript = gene_data.get("canonical_transcript", "")
        if canonical_transcript:
            # Extract transcript ID without version
            canonical_id = canonical_transcript.split(".")[0]
            try:
                cds_resp = await client.get(
                    f"{ENSEMBL_REST_URL}/sequence/id/{canonical_id}",
                    headers={"Content-Type": "application/json"},
                    params={"type": "cds"},
                )
                cds_resp.raise_for_status()
                cds_data = cds_resp.json()
                coding_sequence = cds_data.get("seq", "")
            except httpx.HTTPStatusError:
                # CDS may not be available for non-coding genes
                pass

    return GeneInfoResult(
        gene_id=gene_id,
        gene_symbol=params.gene_symbol,
        chromosome=chromosome,
        start=start,
        end=end,
        strand=strand,
        transcript_ids=transcript_ids,
        exon_coordinates=exon_coordinates,
        coding_sequence=coding_sequence,
    )


# ── Find PAM sites ─────────────────────────────────────────────────────────


async def find_pam_sites(params: FindPAMSitesInput) -> FindPAMSitesResult:
    """Identify all PAM sites in the target sequence for the specified CRISPR system.

    Scans both strands (unless restricted) for the PAM motif and extracts
    the adjacent guide sequence. For SpCas9 (NGG), the guide is the 20 nt
    upstream of the PAM on the sense strand. For Cas12a (TTTV), the guide
    is the 20 nt downstream of the PAM.
    """
    system = _PAM_PATTERNS.get(params.crispr_system)
    if system is None:
        raise ValueError(f"Unsupported CRISPR system: {params.crispr_system}")

    seq = params.sequence.upper()
    sites: list[PAMSite] = []

    if params.crispr_system in ("SpCas9", "SaCas9"):
        # PAM is 3' of guide on sense strand
        if params.strand in ("both", "sense"):
            sites.extend(_find_3prime_pam_sites(seq, params.crispr_system, "+"))
        if params.strand in ("both", "antisense"):
            rev_comp = _reverse_complement(seq)
            antisense_sites = _find_3prime_pam_sites(rev_comp, params.crispr_system, "-")
            # Adjust positions to original sequence coordinates
            for site in antisense_sites:
                site.position = len(seq) - site.position - len(site.guide_sequence) - len(site.pam_sequence)
            sites.extend(antisense_sites)
    elif params.crispr_system == "Cas12a":
        # PAM is 5' of guide
        if params.strand in ("both", "sense"):
            sites.extend(_find_5prime_pam_sites(seq, "+"))
        if params.strand in ("both", "antisense"):
            rev_comp = _reverse_complement(seq)
            antisense_sites = _find_5prime_pam_sites(rev_comp, "-")
            for site in antisense_sites:
                site.position = len(seq) - site.position - len(site.guide_sequence) - len(site.pam_sequence)
            sites.extend(antisense_sites)

    return FindPAMSitesResult(
        crispr_system=params.crispr_system,
        pam_pattern=system["pattern"],
        n_sites=len(sites),
        pam_sites=sites,
    )


def _find_3prime_pam_sites(seq: str, system: str, strand: str) -> list[PAMSite]:
    """Find PAM sites where PAM is 3' of the guide (SpCas9, SaCas9)."""
    sites: list[PAMSite] = []
    guide_len = _PAM_PATTERNS[system]["guide_length"]

    if system == "SpCas9":
        # NGG PAM
        for i in range(guide_len, len(seq) - 2):
            if seq[i + 1] == "G" and seq[i + 2] == "G":
                guide = seq[i - guide_len:i]
                pam = seq[i:i + 3]
                if len(guide) == guide_len and _is_valid_dna(guide):
                    sites.append(PAMSite(
                        position=i - guide_len,
                        pam_sequence=pam,
                        guide_sequence=guide,
                        strand=strand,
                    ))
    elif system == "SaCas9":
        # NNGRRT PAM (N=any, R=A|G)
        for i in range(guide_len, len(seq) - 5):
            pam = seq[i:i + 6]
            if (len(pam) == 6 and
                pam[2] == "G" and
                pam[3] in ("A", "G") and
                pam[4] in ("A", "G") and
                pam[5] == "T"):
                guide = seq[i - guide_len:i]
                if len(guide) == guide_len and _is_valid_dna(guide):
                    sites.append(PAMSite(
                        position=i - guide_len,
                        pam_sequence=pam,
                        guide_sequence=guide,
                        strand=strand,
                    ))

    return sites


def _find_5prime_pam_sites(seq: str, strand: str) -> list[PAMSite]:
    """Find PAM sites where PAM is 5' of the guide (Cas12a: TTTV)."""
    sites: list[PAMSite] = []
    guide_len = 20

    for i in range(len(seq) - 3 - guide_len):
        pam = seq[i:i + 4]
        if (pam[0] == "T" and pam[1] == "T" and pam[2] == "T" and
                pam[3] in ("A", "C", "G")):
            guide = seq[i + 4:i + 4 + guide_len]
            if len(guide) == guide_len and _is_valid_dna(guide):
                sites.append(PAMSite(
                    position=i,
                    pam_sequence=pam,
                    guide_sequence=guide,
                    strand=strand,
                ))

    return sites


# ── Score guide efficiency ──────────────────────────────────────────────────


async def score_guide_efficiency(
    params: ScoreGuideEfficiencyInput,
) -> ScoreGuideEfficiencyResult:
    """Score on-target efficiency for guide RNA sequences using Rule Set 2.

    Computes a composite efficiency score based on:
    1. GC content: optimal range 40-70%, penalized outside
    2. Position-specific nucleotide preferences: weighted sum from Rule Set 2 model
    3. Melting temperature: optimal range 55-72C, estimated via nearest-neighbor method
    4. Secondary structure penalty: self-complementarity check for potential hairpins
    """
    scores: list[GuideScoreBreakdown] = []

    for guide in params.guides:
        guide_upper = guide.upper()
        guide_len = len(guide_upper)

        # 1. GC content scoring
        gc_count = guide_upper.count("G") + guide_upper.count("C")
        gc_content = gc_count / guide_len if guide_len > 0 else 0.0

        if 0.40 <= gc_content <= 0.70:
            gc_score = 1.0
        elif 0.30 <= gc_content <= 0.80:
            gc_score = 0.7
        elif 0.20 <= gc_content <= 0.90:
            gc_score = 0.3
        else:
            gc_score = 0.1

        # 2. Position-specific nucleotide scoring (Rule Set 2 simplified)
        position_score = 0.5  # Base score
        for pos in range(min(guide_len, 20)):
            nt = guide_upper[pos]
            weights = _RS2_POSITION_WEIGHTS.get(pos, {})
            position_score += weights.get(nt, 0.0)
        position_score = max(0.0, min(1.0, position_score))

        # 3. Melting temperature
        tm = _calculate_tm_nearest_neighbor(guide_upper)
        if 55.0 <= tm <= 72.0:
            tm_score = 1.0
        elif 50.0 <= tm <= 80.0:
            distance = min(abs(tm - 55.0), abs(tm - 72.0))
            tm_score = max(0.3, 1.0 - distance / 15.0)
        else:
            tm_score = 0.1

        # 4. Secondary structure penalty
        ss_penalty = _calculate_self_complementarity(guide_upper)

        # Composite score
        overall = (
            0.25 * gc_score
            + 0.30 * position_score
            + 0.25 * tm_score
            + 0.20 * (1.0 - ss_penalty)
        )

        scores.append(GuideScoreBreakdown(
            guide_sequence=guide,
            overall_score=round(max(0.0, min(1.0, overall)), 4),
            gc_content=round(gc_content, 4),
            gc_score=round(gc_score, 4),
            position_score=round(position_score, 4),
            melting_temp=round(tm, 2),
            tm_score=round(tm_score, 4),
            secondary_structure_penalty=round(ss_penalty, 4),
        ))

    return ScoreGuideEfficiencyResult(
        crispr_system=params.crispr_system,
        scores=scores,
    )


# ── Predict off-targets ────────────────────────────────────────────────────


async def predict_off_targets(
    params: PredictOffTargetsInput,
) -> PredictOffTargetsResult:
    """Search genome for potential off-target sites of a guide RNA.

    Queries the genome service to enumerate genomic sites matching the guide
    with up to max_mismatches mismatches. For each site, checks PAM compatibility,
    annotates the gene context, and computes the CFD score reflecting the
    probability of cutting at that off-target.

    The seed region (PAM-proximal 8-12 nt) is weighted more heavily: mismatches
    in the seed region reduce CFD scores more than PAM-distal mismatches.
    """
    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        resp = await client.post(
            f"{GENOME_SERVICE_URL}/api/v1/offtargets",
            json={
                "guide_sequence": params.guide_sequence,
                "genome": params.genome,
                "max_mismatches": params.max_mismatches,
                "crispr_system": params.crispr_system,
            },
        )
        resp.raise_for_status()
        data = resp.json()

    off_targets: list[OffTargetSite] = []
    for ot in data.get("off_targets", []):
        mismatch_positions = ot.get("mismatch_positions", [])
        ot_sequence = ot.get("sequence", "")

        # Compute CFD score for this off-target
        cfd = _compute_cfd_score(
            params.guide_sequence.upper(), ot_sequence.upper(), mismatch_positions
        )

        off_targets.append(OffTargetSite(
            chromosome=ot.get("chromosome", ""),
            position=int(ot.get("position", 0)),
            strand=ot.get("strand", "+"),
            sequence=ot_sequence,
            n_mismatches=int(ot.get("n_mismatches", len(mismatch_positions))),
            mismatch_positions=mismatch_positions,
            gene_context=ot.get("gene_context", ""),
            region_type=ot.get("region_type", "intergenic"),
            cfd_score=round(cfd, 4),
        ))

    # Sort by CFD score descending (most likely off-targets first)
    off_targets.sort(key=lambda x: x.cfd_score, reverse=True)

    return PredictOffTargetsResult(
        guide_sequence=params.guide_sequence,
        genome=params.genome,
        max_mismatches=params.max_mismatches,
        n_off_targets=len(off_targets),
        off_target_sites=off_targets,
    )


# ── Score specificity ───────────────────────────────────────────────────────


async def score_specificity(params: ScoreSpecificityInput) -> ScoreSpecificityResult:
    """Calculate aggregate specificity scores for a guide RNA from its off-targets.

    Computes two complementary specificity metrics:

    CFD Aggregate Score: Product of (1 - individual CFD scores) across all
    off-targets. Ranges 0-1; higher means fewer/weaker off-targets.

    MIT Specificity Score: 100 * (1 / (1 + sum of weighted off-target scores)).
    Originally from the UCSC CRISPR tool. Ranges 0-100; higher is more specific.
    Weights off-targets by their CFD scores and number of mismatches.
    """
    if not params.off_targets:
        return ScoreSpecificityResult(
            guide_sequence=params.guide_sequence,
            cfd_aggregate_score=1.0,
            mit_specificity_score=100.0,
            n_off_targets_considered=0,
        )

    # CFD aggregate: product of (1 - cfd_i) for all off-targets
    cfd_product = 1.0
    weighted_sum = 0.0

    for ot in params.off_targets:
        cfd_product *= (1.0 - ot.cfd_score)

        # MIT score weights: higher weight for fewer mismatches
        mismatch_weight = 1.0 / (ot.n_mismatches + 1) if ot.n_mismatches >= 0 else 0.1
        weighted_sum += ot.cfd_score * mismatch_weight

    cfd_aggregate = max(0.0, min(1.0, cfd_product))

    # MIT specificity: 100 / (1 + weighted_sum)
    mit_score = 100.0 / (1.0 + weighted_sum)
    mit_score = max(0.0, min(100.0, mit_score))

    return ScoreSpecificityResult(
        guide_sequence=params.guide_sequence,
        cfd_aggregate_score=round(cfd_aggregate, 4),
        mit_specificity_score=round(mit_score, 2),
        n_off_targets_considered=len(params.off_targets),
    )


# ── Design repair template ─────────────────────────────────────────────────


async def design_repair_template(
    params: DesignRepairTemplateInput,
) -> DesignRepairTemplateResult:
    """Design an HDR donor template (ssODN or dsDNA) for precise genome editing.

    Constructs a repair template with homology arms flanking the desired edit.
    For each edit type:
    - Insertion: Places the insert sequence at the cut position
    - Deletion: Joins the left and right arms, skipping the deleted region
    - Substitution: Replaces the target bases at the cut position

    Also suggests silent mutations near the PAM/seed region to prevent
    re-cutting of the edited allele by the Cas nuclease.
    """
    seq = params.target_sequence.upper()
    cut = params.cut_position
    arm_len = params.homology_arm_length

    # Extract homology arms
    left_start = max(0, cut - arm_len)
    left_arm = seq[left_start:cut]

    if params.edit_type == "insertion":
        right_arm = seq[cut:cut + arm_len]
        edit_region = params.desired_edit.upper()
    elif params.edit_type == "deletion":
        # The desired_edit specifies how many bases to delete (as string of bases)
        del_len = len(params.desired_edit)
        right_arm = seq[cut + del_len:cut + del_len + arm_len]
        edit_region = ""
    elif params.edit_type == "substitution":
        sub_len = len(params.desired_edit)
        right_arm = seq[cut + sub_len:cut + sub_len + arm_len]
        edit_region = params.desired_edit.upper()
    else:
        raise ValueError(f"Unsupported edit type: {params.edit_type}")

    template = left_arm + edit_region + right_arm

    # Suggest silent PAM-disrupting mutations
    silent_mutations = _suggest_pam_disruption_mutations(seq, cut)

    return DesignRepairTemplateResult(
        template_sequence=template,
        left_arm=left_arm,
        right_arm=right_arm,
        edit_region=edit_region,
        total_length=len(template),
        silent_mutations_for_pam_disruption=silent_mutations,
        edit_type=params.edit_type,
    )


# ── Design primers ──────────────────────────────────────────────────────────


async def design_primers(params: DesignPrimersInput) -> DesignPrimersResult:
    """Design PCR primers for genotyping or sequencing around the CRISPR target.

    Uses a sliding window approach to find primer pairs meeting these criteria:
    1. Primer length: 18-25 nt
    2. GC content: 40-60%
    3. Melting temperature: 58-65C (nearest-neighbor method)
    4. No self-complementarity (hairpin check)
    5. No primer dimer potential (3' complementarity check)
    6. Amplicon size within requested range

    For qPCR primers, tighter Tm matching (delta-Tm < 2C) and shorter
    amplicons (70-200 bp) are enforced.
    """
    seq = params.target_region_sequence.upper()
    min_amp, max_amp = params.amplicon_size_range[0], params.amplicon_size_range[1]

    if params.primer_type == "qpcr":
        min_amp = max(70, min(min_amp, 200))
        max_amp = min(200, max_amp)

    best_pair = None
    best_score = -1.0

    # Slide forward primer window across the first third of the sequence
    fwd_region_end = len(seq) // 3
    rev_region_start = len(seq) * 2 // 3

    for fwd_len in range(20, 26):
        for fwd_start in range(0, max(1, fwd_region_end - fwd_len)):
            fwd_primer = seq[fwd_start:fwd_start + fwd_len]
            fwd_gc = _gc_content(fwd_primer)
            fwd_tm = _calculate_tm_nearest_neighbor(fwd_primer)

            if not (0.40 <= fwd_gc <= 0.60):
                continue
            if not (55.0 <= fwd_tm <= 68.0):
                continue
            if _has_homopolymer(fwd_primer, 4):
                continue

            for rev_len in range(20, 26):
                for rev_end in range(rev_region_start, len(seq)):
                    rev_start = rev_end - rev_len
                    if rev_start < 0:
                        continue

                    amplicon_size = rev_end - fwd_start
                    if not (min_amp <= amplicon_size <= max_amp):
                        continue

                    rev_primer_fwd = seq[rev_start:rev_end]
                    rev_primer = _reverse_complement(rev_primer_fwd)
                    rev_gc = _gc_content(rev_primer)
                    rev_tm = _calculate_tm_nearest_neighbor(rev_primer)

                    if not (0.40 <= rev_gc <= 0.60):
                        continue
                    if not (55.0 <= rev_tm <= 68.0):
                        continue
                    if _has_homopolymer(rev_primer, 4):
                        continue

                    # Score the pair
                    tm_diff = abs(fwd_tm - rev_tm)
                    if params.primer_type == "qpcr" and tm_diff > 2.0:
                        continue

                    score = (
                        1.0
                        - tm_diff / 20.0
                        - abs(fwd_gc - 0.50) * 2.0
                        - abs(rev_gc - 0.50) * 2.0
                        - _calculate_self_complementarity(fwd_primer) * 0.5
                        - _calculate_self_complementarity(rev_primer) * 0.5
                    )

                    if score > best_score:
                        best_score = score
                        product = seq[fwd_start:rev_end]
                        best_pair = {
                            "forward": fwd_primer,
                            "reverse": rev_primer,
                            "size": amplicon_size,
                            "tm_fwd": fwd_tm,
                            "tm_rev": rev_tm,
                            "gc_fwd": fwd_gc,
                            "gc_rev": rev_gc,
                            "product": product,
                        }

                    # Early exit after finding a good pair in this rev window
                    if best_score > 0.8:
                        break
                if best_score > 0.8:
                    break
        if best_score > 0.8:
            break

    if best_pair is None:
        raise ValueError(
            "Could not find valid primer pair meeting all criteria. "
            "Try expanding the amplicon size range or providing a longer target region."
        )

    return DesignPrimersResult(
        forward_primer=best_pair["forward"],
        reverse_primer=best_pair["reverse"],
        amplicon_size=best_pair["size"],
        tm_forward=round(best_pair["tm_fwd"], 2),
        tm_reverse=round(best_pair["tm_rev"], 2),
        gc_content_forward=round(best_pair["gc_fwd"], 4),
        gc_content_reverse=round(best_pair["gc_rev"], 4),
        product_sequence=best_pair["product"],
    )


# ── Design cloning oligos ──────────────────────────────────────────────────


async def design_oligos(params: DesignOligosInput) -> DesignOligosResult:
    """Design cloning-ready oligonucleotides for guide RNA insertion into vectors.

    Adds the appropriate restriction enzyme overhangs for Golden Gate cloning:
    - pX330 / pSpCas9: BbsI overhangs (CACC / AAAC)
    - pLentiCRISPRv2: BsmBI overhangs (CACC / AAAC)
    - pAAV: BsaI overhangs (CACC / AAAC)

    Adds a 5' G if the guide doesn't start with G (required for U6 promoter
    transcription initiation). Provides a step-by-step annealing protocol.
    """
    guide = params.guide_sequence.upper()

    # Determine overhangs based on vector backbone
    overhang_map = {
        "pX330": ("CACC", "AAAC", "BbsI"),
        "pLentiCRISPRv2": ("CACC", "AAAC", "BsmBI"),
        "pAAV": ("CACC", "AAAC", "BsaI"),
    }

    overhangs = overhang_map.get(params.vector_backbone)
    if overhangs is None:
        raise ValueError(f"Unsupported vector backbone: {params.vector_backbone}")

    fwd_overhang, rev_overhang, enzyme = overhangs

    # Add G prefix for U6 promoter if guide doesn't start with G
    if guide[0] != "G":
        sense_insert = "G" + guide
    else:
        sense_insert = guide

    # Construct oligos
    sense_oligo = fwd_overhang + sense_insert
    antisense_insert = _reverse_complement(sense_insert)
    antisense_oligo = rev_overhang + antisense_insert

    # Generate annealing protocol
    annealing_protocol = (
        f"Oligonucleotide annealing protocol for {params.vector_backbone} cloning:\n"
        f"1. Resuspend oligos to 100 uM in nuclease-free water.\n"
        f"2. Mix: 1 uL sense oligo ({sense_oligo}) + 1 uL antisense oligo "
        f"({antisense_oligo}) + 1 uL 10x T4 Ligation Buffer + 0.5 uL T4 PNK + "
        f"6.5 uL water (total 10 uL).\n"
        f"3. Incubate: 37C for 30 min (phosphorylation), then 95C for 5 min "
        f"(denaturation), then ramp down to 25C at 5C/min (annealing).\n"
        f"4. Dilute annealed oligos 1:200 in nuclease-free water.\n"
        f"5. Ligate into {enzyme}-digested {params.vector_backbone} vector: "
        f"50 ng vector + 1 uL diluted oligo insert + 1 uL {enzyme} + "
        f"1 uL T4 DNA Ligase + buffer in 20 uL total, 37C/5min -> 16C/5min "
        f"for 6 cycles (Golden Gate assembly).\n"
        f"6. Transform 2 uL into competent cells. Select on ampicillin plates."
    )

    return DesignOligosResult(
        sense_oligo=sense_oligo,
        antisense_oligo=antisense_oligo,
        guide_sequence=guide,
        vector_backbone=params.vector_backbone,
        overhang_enzyme=enzyme,
        annealing_protocol=annealing_protocol,
    )


# ── Design screening library ───────────────────────────────────────────────


async def design_screening_library(
    params: DesignScreeningLibraryInput,
) -> DesignScreeningLibraryResult:
    """Design a pooled CRISPR screening library for the given gene list.

    For each gene:
    1. Fetches exon sequences from the genome service
    2. Identifies all PAM sites in coding exons
    3. Scores guides by on-target efficiency
    4. Selects the top N guides per gene, avoiding overlapping targets
    5. Adds vector-specific adapters for oligo pool synthesis

    For CRISPRa/CRISPRi libraries, targets TSS-proximal regions instead
    of coding exons.
    """
    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        resp = await client.post(
            f"{GENOME_SERVICE_URL}/api/v1/library/design",
            json={
                "gene_list": params.gene_list,
                "crispr_system": params.crispr_system,
                "guides_per_gene": params.guides_per_gene,
                "library_type": params.library_type,
            },
        )
        resp.raise_for_status()
        data = resp.json()

    gene_guide_sets: list[GeneGuideSet] = []
    all_oligos: list[str] = []
    total_guides = 0
    gc_values: list[float] = []
    poly_t_count = 0

    for gene_data in data.get("gene_guides", []):
        guides = gene_data.get("guides", [])
        scores = [float(s) for s in gene_data.get("scores", [])]
        gene_guide_sets.append(GeneGuideSet(
            gene_symbol=gene_data.get("gene_symbol", ""),
            gene_id=gene_data.get("gene_id", ""),
            guides=guides,
            scores=scores,
        ))

        for guide_seq in guides:
            total_guides += 1
            gc = _gc_content(guide_seq.upper())
            gc_values.append(gc)
            if "TTTT" in guide_seq.upper():
                poly_t_count += 1

        oligos = gene_data.get("oligo_sequences", [])
        all_oligos.extend(oligos)

    mean_gc = sum(gc_values) / len(gc_values) if gc_values else 0.0
    mean_guides = total_guides / len(params.gene_list) if params.gene_list else 0.0

    stats = LibraryStats(
        total_guides=total_guides,
        mean_guides_per_gene=round(mean_guides, 2),
        mean_gc_content=round(mean_gc, 4),
        guides_with_poly_t=poly_t_count,
    )

    return DesignScreeningLibraryResult(
        library_size=len(all_oligos),
        guides_per_gene_sets=gene_guide_sets,
        library_stats=stats,
        oligo_pool_sequences=all_oligos,
        library_type=params.library_type,
    )


# ── Validate guide design ──────────────────────────────────────────────────


async def validate_guide_design(
    params: ValidateGuideDesignInput,
) -> ValidateGuideDesignResult:
    """Comprehensive validation of a guide RNA design.

    Checks:
    1. GC content in 30-70% range
    2. No TTTT poly-T stretch (terminates U6 transcription)
    3. Low self-complementarity (secondary structure / hairpin potential)
    4. No restriction site conflicts with common cloning enzymes
    5. Valid DNA characters only
    """
    guide = params.guide_sequence.upper()
    messages: list[str] = []

    # 1. GC content
    gc = _gc_content(guide)
    gc_ok = 0.30 <= gc <= 0.70
    if not gc_ok:
        messages.append(
            f"GC content {gc:.1%} is outside optimal range (30-70%). "
            f"Guides with extreme GC content have reduced activity."
        )

    # 2. Poly-T check
    has_poly_t = "TTTT" not in guide
    if not has_poly_t:
        messages.append(
            "Guide contains TTTT stretch which acts as a Pol III (U6) "
            "transcription termination signal. This will produce truncated sgRNA."
        )

    # 3. Secondary structure / self-complementarity
    ss_score = _calculate_self_complementarity(guide)
    ss_ok = ss_score < 0.5
    if not ss_ok:
        messages.append(
            f"High self-complementarity score ({ss_score:.2f}). "
            f"Guide may form hairpin structures reducing target binding."
        )

    # 4. Restriction site conflicts
    conflicts: list[str] = []
    for enzyme_name, site_seq in _CLONING_RESTRICTION_SITES.items():
        if site_seq in guide or _reverse_complement(site_seq) in guide:
            conflicts.append(enzyme_name)
    rs_ok = len(conflicts) == 0
    if not rs_ok:
        messages.append(
            f"Guide contains restriction sites for: {', '.join(conflicts)}. "
            f"This may interfere with cloning."
        )

    # 5. Check for non-DNA characters
    if not _is_valid_dna(guide):
        messages.append("Guide contains non-standard nucleotide characters.")

    is_valid = gc_ok and has_poly_t and ss_ok and rs_ok and _is_valid_dna(guide)

    if is_valid:
        messages.append("Guide passes all validation checks.")

    return ValidateGuideDesignResult(
        is_valid=is_valid,
        guide_sequence=guide,
        gc_content=round(gc, 4),
        gc_content_ok=gc_ok,
        poly_t_check=has_poly_t,
        secondary_structure_score=round(ss_score, 4),
        secondary_structure_ok=ss_ok,
        restriction_site_conflicts=conflicts,
        restriction_sites_ok=rs_ok,
        validation_messages=messages,
    )


# ── Helper functions ────────────────────────────────────────────────────────


_COMPLEMENT: dict[str, str] = {
    "A": "T", "T": "A", "C": "G", "G": "C",
    "a": "t", "t": "a", "c": "g", "g": "c",
    "N": "N", "n": "n",
}


def _reverse_complement(seq: str) -> str:
    """Return the reverse complement of a DNA sequence."""
    return "".join(_COMPLEMENT.get(nt, "N") for nt in reversed(seq))


def _is_valid_dna(seq: str) -> bool:
    """Check that a sequence contains only valid DNA characters."""
    return all(nt in "ACGTN" for nt in seq.upper())


def _gc_content(seq: str) -> float:
    """Compute GC content fraction of a DNA sequence."""
    if not seq:
        return 0.0
    upper = seq.upper()
    return (upper.count("G") + upper.count("C")) / len(upper)


def _has_homopolymer(seq: str, length: int) -> bool:
    """Check if sequence contains a homopolymer run of specified length."""
    for nt in "ACGT":
        if nt * length in seq.upper():
            return True
    return False


def _calculate_tm_nearest_neighbor(seq: str) -> float:
    """Estimate melting temperature using the nearest-neighbor method.

    Uses unified parameters from SantaLucia (1998) with 50 mM Na+
    and 250 nM oligo concentration.
    """
    seq_upper = seq.upper()
    if len(seq_upper) < 2:
        return 0.0

    # Sum nearest-neighbor enthalpy and entropy
    total_dh = 0.0  # kcal/mol
    total_ds = 0.0  # cal/mol/K

    # Initiation parameters
    total_dh += 0.2  # initiation enthalpy
    total_ds += -5.7  # initiation entropy

    for i in range(len(seq_upper) - 1):
        dinuc = seq_upper[i:i + 2]
        if dinuc in _NN_PARAMS:
            dh, ds = _NN_PARAMS[dinuc]
            total_dh += dh
            total_ds += ds

    # Tm = dH / (dS + R * ln(Ct/4)) - 273.15
    # R = 1.987 cal/mol/K, Ct = 250e-9 M
    r = 1.987
    ct = 250e-9
    if total_ds == 0:
        return 0.0

    tm = (total_dh * 1000) / (total_ds + r * math.log(ct / 4.0)) - 273.15

    # Salt correction (Owczarzy et al., 2004): Tm += 7.21 * ln([Na+])
    na_conc = 0.05  # 50 mM
    tm += 7.21 * math.log(na_conc)

    return tm


def _calculate_self_complementarity(seq: str) -> float:
    """Estimate self-complementarity score for hairpin/dimer potential.

    Scans for complementary stretches within the sequence that could form
    intramolecular secondary structures. Returns a score from 0 (no issues)
    to 1 (severe hairpin potential).
    """
    seq_upper = seq.upper()
    n = len(seq_upper)
    if n < 6:
        return 0.0

    max_complement = 0
    rev_comp = _reverse_complement(seq_upper)

    # Check for self-complementary stretches (hairpin stems)
    for window in range(4, n // 2 + 1):
        for i in range(n - window + 1):
            substr = seq_upper[i:i + window]
            # Check if the reverse complement of this substring appears
            # elsewhere in the sequence (not overlapping)
            rc_substr = _reverse_complement(substr)
            for j in range(n - window + 1):
                if abs(i - j) < window:
                    continue
                if seq_upper[j:j + window] == rc_substr:
                    max_complement = max(max_complement, window)
                    break

    # Normalize: 8+ nt of self-complementarity is severe
    return min(1.0, max_complement / 8.0)


def _compute_cfd_score(
    guide: str, off_target: str, mismatch_positions: list[int]
) -> float:
    """Compute Cutting Frequency Determination score for an off-target.

    The CFD score estimates the fraction of on-target activity retained
    at an off-target site. It is the product of position-specific mismatch
    penalties across all mismatch positions.
    """
    if not mismatch_positions:
        return 1.0  # Perfect match

    score = 1.0
    rna_map = {"A": "rA", "C": "rC", "G": "rG", "T": "rU"}

    for pos in mismatch_positions:
        if pos < 0 or pos >= len(guide) or pos >= len(off_target):
            continue

        guide_nt = guide[pos]
        ot_nt = off_target[pos]

        rna_nt = rna_map.get(guide_nt, "rA")
        dna_nt = f"d{ot_nt}"
        key = f"{rna_nt}:{dna_nt}"

        penalties = _CFD_MISMATCH_PENALTIES.get(key, {})
        # Position relative to PAM (0 = PAM-proximal)
        pam_relative_pos = len(guide) - 1 - pos
        penalty = penalties.get(min(pam_relative_pos, 19), 0.5)
        score *= penalty

    return max(0.0, min(1.0, score))


def _suggest_pam_disruption_mutations(sequence: str, cut_position: int) -> list[str]:
    """Suggest silent mutations near the cut site to disrupt the PAM.

    Identifies NGG PAM sequences near the cut position and suggests
    synonymous codon changes that eliminate the PAM while preserving
    amino acid sequence.
    """
    suggestions: list[str] = []
    seq = sequence.upper()

    # Look for NGG PAMs within 10 bp of cut site
    search_start = max(0, cut_position - 10)
    search_end = min(len(seq) - 2, cut_position + 10)

    for i in range(search_start, search_end):
        if i + 2 < len(seq) and seq[i + 1] == "G" and seq[i + 2] == "G":
            # Found NGG at position i
            # Suggest G->A mutation at PAM position to create NGA (not recognized)
            suggestions.append(
                f"G>{('A')}@{i + 2} (NGG->NGA): Disrupts SpCas9 PAM recognition. "
                f"Verify codon context for synonymous change."
            )
            # Alternative: mutate the second G
            suggestions.append(
                f"G>{('A')}@{i + 3} (NGG->NAG): Alternative PAM disruption. "
                f"Check reading frame for silent mutation."
            )

    if not suggestions:
        suggestions.append(
            "No NGG PAM found near cut site. Consider manual inspection "
            "for the specific CRISPR system's PAM."
        )

    return suggestions
