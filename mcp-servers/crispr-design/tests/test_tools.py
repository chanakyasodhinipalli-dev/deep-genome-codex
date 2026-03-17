"""Tests for CRISPR design MCP server tools with mocked HTTP responses."""

from __future__ import annotations

import json

import pytest
import respx
from httpx import Response

from ..schemas import (
    DesignOligosInput,
    DesignRepairTemplateInput,
    FindPAMSitesInput,
    OffTargetSite,
    PredictOffTargetsInput,
    ScoreGuideEfficiencyInput,
    ScoreSpecificityInput,
    ValidateGuideDesignInput,
)
from ..tools import (
    design_oligos,
    design_repair_template,
    find_pam_sites,
    predict_off_targets,
    score_guide_efficiency,
    score_specificity,
    validate_guide_design,
    _reverse_complement,
    _gc_content,
    _calculate_tm_nearest_neighbor,
    _calculate_self_complementarity,
    _compute_cfd_score,
)

GENOME_URL = "http://localhost:8115"


# ── PAM site detection ──────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_find_pam_sites_spcas9():
    """Test SpCas9 NGG PAM detection on a known sequence."""
    # Construct a sequence with a known NGG PAM
    # Guide (20nt) + NGG PAM
    sequence = "AAAA" + "GCTAGCTAGCTAGCTAGCTA" + "AGG" + "TTTTCCCC"

    params = FindPAMSitesInput(
        sequence=sequence,
        crispr_system="SpCas9",
        strand="sense",
    )
    result = await find_pam_sites(params)

    assert result.crispr_system == "SpCas9"
    assert result.pam_pattern == "NGG"
    assert result.n_sites >= 1

    # Check that we found the expected site
    found = False
    for site in result.pam_sites:
        if site.pam_sequence == "AGG" and site.guide_sequence == "GCTAGCTAGCTAGCTAGCTA":
            found = True
            break
    assert found, f"Expected guide not found. Sites: {result.pam_sites}"


@pytest.mark.asyncio
async def test_find_pam_sites_cas12a():
    """Test Cas12a TTTV PAM detection."""
    # TTTV PAM (5' of guide) + 20nt guide
    sequence = "GGGG" + "TTTC" + "ACGTACGTACGTACGTACGT" + "AAAA"

    params = FindPAMSitesInput(
        sequence=sequence,
        crispr_system="Cas12a",
        strand="sense",
    )
    result = await find_pam_sites(params)

    assert result.crispr_system == "Cas12a"
    assert result.n_sites >= 1

    found = any(
        site.pam_sequence == "TTTC" and site.guide_sequence == "ACGTACGTACGTACGTACGT"
        for site in result.pam_sites
    )
    assert found, f"Expected Cas12a site not found. Sites: {result.pam_sites}"


@pytest.mark.asyncio
async def test_find_pam_sites_no_pam():
    """Test PAM detection returns empty on a PAM-free sequence."""
    # Sequence without any NGG
    sequence = "AAAAAAAACCCCCCCCTTTTTTTTAAAAAAAA"

    params = FindPAMSitesInput(
        sequence=sequence,
        crispr_system="SpCas9",
        strand="both",
    )
    result = await find_pam_sites(params)

    assert result.n_sites == 0
    assert len(result.pam_sites) == 0


# ── Guide efficiency scoring ───────────────────────────────────────────────


@pytest.mark.asyncio
async def test_score_guide_efficiency():
    """Test efficiency scoring for guides with known GC content."""
    params = ScoreGuideEfficiencyInput(
        guides=[
            "GCTAGCTAGCTAGCTAGCTA",  # 50% GC - optimal
            "GGGGGGGGGGGGGGGGGGGG",  # 100% GC - poor
            "AAAAAAAAAAAAAAAAAAAA",  # 0% GC - poor
        ],
        crispr_system="SpCas9",
    )
    result = await score_guide_efficiency(params)

    assert len(result.scores) == 3

    # Optimal GC guide should score higher
    optimal_gc = result.scores[0]
    assert optimal_gc.gc_content == 0.5
    assert optimal_gc.gc_score == 1.0
    assert 0 < optimal_gc.overall_score <= 1

    # Extreme GC guides should score lower
    high_gc = result.scores[1]
    assert high_gc.gc_content == 1.0
    assert high_gc.gc_score < optimal_gc.gc_score

    low_gc = result.scores[2]
    assert low_gc.gc_content == 0.0
    assert low_gc.gc_score < optimal_gc.gc_score


# ── Off-target prediction ──────────────────────────────────────────────────


@pytest.mark.asyncio
@respx.mock
async def test_predict_off_targets():
    """Test off-target prediction with mocked genome service."""
    respx.post(f"{GENOME_URL}/api/v1/offtargets").mock(
        return_value=Response(200, json={
            "off_targets": [
                {
                    "chromosome": "chr1",
                    "position": 12345678,
                    "strand": "+",
                    "sequence": "GCTAGCTAGCTAGCAAGCTA",
                    "n_mismatches": 1,
                    "mismatch_positions": [14],
                    "gene_context": "TP53",
                    "region_type": "exonic",
                },
                {
                    "chromosome": "chr5",
                    "position": 98765432,
                    "strand": "-",
                    "sequence": "GCAAGCTAGCTAGCTAGCTA",
                    "n_mismatches": 2,
                    "mismatch_positions": [2, 3],
                    "gene_context": "",
                    "region_type": "intergenic",
                },
            ],
        })
    )

    params = PredictOffTargetsInput(
        guide_sequence="GCTAGCTAGCTAGCTAGCTA",
        genome="hg38",
        max_mismatches=4,
    )
    result = await predict_off_targets(params)

    assert result.n_off_targets == 2
    assert result.genome == "hg38"

    # Off-targets should be sorted by CFD score descending
    assert result.off_target_sites[0].cfd_score >= result.off_target_sites[1].cfd_score

    # Check first off-target details
    ot1 = result.off_target_sites[0] if result.off_target_sites[0].gene_context == "TP53" else result.off_target_sites[1]
    assert ot1.gene_context == "TP53"
    assert ot1.region_type == "exonic"
    assert ot1.cfd_score > 0


# ── Specificity scoring ────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_score_specificity_no_off_targets():
    """Test specificity scores with no off-targets (perfect guide)."""
    params = ScoreSpecificityInput(
        guide_sequence="GCTAGCTAGCTAGCTAGCTA",
        off_targets=[],
    )
    result = await score_specificity(params)

    assert result.cfd_aggregate_score == 1.0
    assert result.mit_specificity_score == 100.0
    assert result.n_off_targets_considered == 0


@pytest.mark.asyncio
async def test_score_specificity_with_off_targets():
    """Test specificity scores decrease with off-targets."""
    off_targets = [
        OffTargetSite(
            chromosome="chr1", position=100, strand="+",
            sequence="GCTAGCTAGCTAGCAAGCTA",
            n_mismatches=1, mismatch_positions=[14],
            gene_context="BRCA1", region_type="exonic",
            cfd_score=0.8,
        ),
        OffTargetSite(
            chromosome="chr5", position=200, strand="-",
            sequence="GCAAGCTAGCTAGCTAGCTA",
            n_mismatches=3, mismatch_positions=[2, 3, 5],
            gene_context="", region_type="intergenic",
            cfd_score=0.2,
        ),
    ]

    params = ScoreSpecificityInput(
        guide_sequence="GCTAGCTAGCTAGCTAGCTA",
        off_targets=off_targets,
    )
    result = await score_specificity(params)

    assert 0 < result.cfd_aggregate_score < 1.0
    assert 0 < result.mit_specificity_score < 100.0
    assert result.n_off_targets_considered == 2


# ── Repair template design ─────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_design_repair_template_insertion():
    """Test HDR template design for insertion edit."""
    target = "A" * 100 + "T" * 100  # 200 bp target
    params = DesignRepairTemplateInput(
        target_sequence=target,
        edit_type="insertion",
        desired_edit="GCTAGC",
        cut_position=100,
        homology_arm_length=80,
    )
    result = await design_repair_template(params)

    assert result.edit_type == "insertion"
    assert len(result.left_arm) == 80
    assert len(result.right_arm) == 80
    assert result.edit_region == "GCTAGC"
    assert result.template_sequence == result.left_arm + result.edit_region + result.right_arm
    assert result.total_length == 80 + 6 + 80


@pytest.mark.asyncio
async def test_design_repair_template_substitution():
    """Test HDR template design for substitution edit."""
    target = "A" * 90 + "GGGGG" + "T" * 105  # 200 bp target
    params = DesignRepairTemplateInput(
        target_sequence=target,
        edit_type="substitution",
        desired_edit="CCCCC",
        cut_position=90,
        homology_arm_length=80,
    )
    result = await design_repair_template(params)

    assert result.edit_type == "substitution"
    assert result.edit_region == "CCCCC"
    assert result.left_arm == "A" * 80  # last 80 of the A's before cut


# ── Cloning oligo design ───────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_design_oligos_px330():
    """Test oligo design for pX330 vector."""
    params = DesignOligosInput(
        guide_sequence="ACGTACGTACGTACGTACGT",
        vector_backbone="pX330",
        crispr_system="SpCas9",
    )
    result = await design_oligos(params)

    assert result.vector_backbone == "pX330"
    assert result.overhang_enzyme == "BbsI"
    # Guide doesn't start with G, so G should be added
    assert result.sense_oligo == "CACC" + "G" + "ACGTACGTACGTACGTACGT"
    # Antisense is reverse complement of (G + guide) with AAAC overhang
    expected_antisense = "AAAC" + _reverse_complement("G" + "ACGTACGTACGTACGTACGT")
    assert result.antisense_oligo == expected_antisense
    assert "37C" in result.annealing_protocol


@pytest.mark.asyncio
async def test_design_oligos_starts_with_g():
    """Test oligo design when guide already starts with G."""
    params = DesignOligosInput(
        guide_sequence="GCTAGCTAGCTAGCTAGCTA",
        vector_backbone="pLentiCRISPRv2",
    )
    result = await design_oligos(params)

    # No extra G added since guide starts with G
    assert result.sense_oligo == "CACC" + "GCTAGCTAGCTAGCTAGCTA"


# ── Guide validation ────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_validate_guide_good():
    """Test validation of a well-designed guide."""
    params = ValidateGuideDesignInput(
        guide_sequence="GCTAGCTAGCTAGCTAGCTA",  # 50% GC, no poly-T, no restriction sites
        crispr_system="SpCas9",
        target_gene="TP53",
        species="human",
    )
    result = await validate_guide_design(params)

    assert result.is_valid is True
    assert result.gc_content == 0.5
    assert result.gc_content_ok is True
    assert result.poly_t_check is True  # No TTTT
    assert result.restriction_sites_ok is True


@pytest.mark.asyncio
async def test_validate_guide_poly_t():
    """Test validation catches poly-T termination signal."""
    params = ValidateGuideDesignInput(
        guide_sequence="GCTAGTTTTGCTAGCTAGCT",  # Contains TTTT
        crispr_system="SpCas9",
        target_gene="BRCA1",
        species="human",
    )
    result = await validate_guide_design(params)

    assert result.poly_t_check is False
    assert result.is_valid is False
    assert any("TTTT" in msg for msg in result.validation_messages)


@pytest.mark.asyncio
async def test_validate_guide_extreme_gc():
    """Test validation flags extreme GC content."""
    params = ValidateGuideDesignInput(
        guide_sequence="GGGGGGGGGGGGGGGGGGGG",  # 100% GC
        crispr_system="SpCas9",
        target_gene="TP53",
        species="human",
    )
    result = await validate_guide_design(params)

    assert result.gc_content == 1.0
    assert result.gc_content_ok is False
    assert result.is_valid is False


# ── Helper function tests ──────────────────────────────────────────────────


def test_reverse_complement():
    """Test reverse complement computation."""
    assert _reverse_complement("ACGT") == "ACGT"
    assert _reverse_complement("AACG") == "CGTT"
    assert _reverse_complement("GGGG") == "CCCC"
    assert _reverse_complement("A") == "T"


def test_gc_content():
    """Test GC content calculation."""
    assert _gc_content("GCGC") == 1.0
    assert _gc_content("ATAT") == 0.0
    assert _gc_content("ACGT") == 0.5
    assert _gc_content("") == 0.0


def test_tm_calculation():
    """Test melting temperature is in reasonable range for a 20-mer."""
    tm = _calculate_tm_nearest_neighbor("GCTAGCTAGCTAGCTAGCTA")
    assert 40.0 < tm < 80.0


def test_self_complementarity_no_hairpin():
    """Test that a non-self-complementary sequence scores low."""
    score = _calculate_self_complementarity("ACGTACGTACGTACGTACGT")
    assert score < 0.5


def test_self_complementarity_palindrome():
    """Test that a palindromic sequence scores high."""
    # AATTAATT reversed complement is AATTAATT - perfect palindrome
    score = _calculate_self_complementarity("AATTAATTAATTAATTAATT")
    assert score > 0


def test_cfd_score_perfect_match():
    """Test CFD score for perfect match is 1.0."""
    score = _compute_cfd_score("ACGTACGTACGTACGTACGT", "ACGTACGTACGTACGTACGT", [])
    assert score == 1.0


def test_cfd_score_with_mismatches():
    """Test CFD score decreases with mismatches."""
    # Single mismatch in seed region
    score_seed = _compute_cfd_score(
        "ACGTACGTACGTACGTACGT",
        "ACGTACGTACGTACGTACGA",  # mismatch at pos 19 (seed)
        [19],
    )
    # Single mismatch in PAM-distal region
    score_distal = _compute_cfd_score(
        "ACGTACGTACGTACGTACGT",
        "GCGTACGTACGTACGTACGT",  # mismatch at pos 0 (distal)
        [0],
    )

    assert score_seed < 1.0
    assert score_distal < 1.0
    # Seed mismatches should be more penalized than distal
    assert score_seed < score_distal
