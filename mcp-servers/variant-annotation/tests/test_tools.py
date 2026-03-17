"""Tests for variant-annotation MCP server tools with mocked HTTP responses."""

from __future__ import annotations

import pytest
import respx
from httpx import Response

from ..schemas import (
    AnnotateVariantsInput,
    PopulationFrequencyInput,
    PredictPathogenicityInput,
    VariantPosition,
)
from ..tools import (
    _classify_pathogenicity,
    annotate_variants,
    get_population_frequency,
    predict_pathogenicity,
)

NCBI_EUTILS_BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
GNOMAD_API = "https://gnomad.broadinstitute.org/api"


@pytest.mark.asyncio
@respx.mock
async def test_annotate_variants():
    """Test ClinVar variant annotation with mocked NCBI E-utilities."""
    # Mock esearch
    respx.get(f"{NCBI_EUTILS_BASE}/esearch.fcgi").mock(
        return_value=Response(200, json={
            "esearchresult": {
                "idlist": ["12345"],
                "count": "1",
            }
        })
    )

    # Mock esummary
    respx.get(f"{NCBI_EUTILS_BASE}/esummary.fcgi").mock(
        return_value=Response(200, json={
            "result": {
                "uids": ["12345"],
                "12345": {
                    "uid": "12345",
                    "clinical_significance": {
                        "description": "Pathogenic",
                        "review_status": "criteria provided, multiple submitters, no conflicts",
                    },
                    "trait_set": [
                        {
                            "trait_name": [
                                {"value": "Hereditary breast and ovarian cancer syndrome"}
                            ]
                        }
                    ],
                    "variation_set": [
                        {
                            "variation_loc": [
                                {
                                    "assembly_name": "GRCh38",
                                    "start": 43092919,
                                }
                            ]
                        }
                    ],
                },
            }
        })
    )

    params = AnnotateVariantsInput(
        variants=[
            VariantPosition(chrom="17", pos=43092919, ref="A", alt="G"),
        ],
        genome="GRCh38",
    )
    result = await annotate_variants(params)

    assert result.genome == "GRCh38"
    assert len(result.variants) == 1
    assert result.variants[0].clinical_significance == "Pathogenic"
    assert result.variants[0].clinvar_id == "12345"
    assert "Hereditary breast" in result.variants[0].conditions[0]


@pytest.mark.asyncio
@respx.mock
async def test_annotate_variants_no_results():
    """Test ClinVar annotation when variant is not found."""
    respx.get(f"{NCBI_EUTILS_BASE}/esearch.fcgi").mock(
        return_value=Response(200, json={
            "esearchresult": {"idlist": [], "count": "0"}
        })
    )

    params = AnnotateVariantsInput(
        variants=[VariantPosition(chrom="1", pos=999999999, ref="A", alt="T")],
        genome="GRCh38",
    )
    result = await annotate_variants(params)

    assert len(result.variants) == 1
    assert result.variants[0].clinical_significance == ""
    assert result.variants[0].clinvar_id == ""


@pytest.mark.asyncio
@respx.mock
async def test_predict_pathogenicity():
    """Test AlphaMissense pathogenicity prediction with mocked service."""
    respx.post("http://localhost:8090/api/v1/predict").mock(
        return_value=Response(200, json={
            "pathogenicity_score": 0.85,
            "protein_change": "p.Val600Glu",
        })
    )

    params = PredictPathogenicityInput(
        variants=[VariantPosition(chrom="7", pos=140753336, ref="A", alt="T")]
    )
    result = await predict_pathogenicity(params)

    assert result.model == "AlphaMissense"
    assert len(result.variants) == 1
    assert result.variants[0].pathogenicity_score == 0.85
    assert result.variants[0].pathogenicity_class == "pathogenic"
    assert result.variants[0].protein_change == "p.Val600Glu"


@pytest.mark.asyncio
@respx.mock
async def test_predict_pathogenicity_service_down():
    """Test graceful fallback when AlphaMissense service is unreachable."""
    respx.post("http://localhost:8090/api/v1/predict").mock(
        side_effect=Exception("Connection refused")
    )

    params = PredictPathogenicityInput(
        variants=[VariantPosition(chrom="7", pos=140753336, ref="A", alt="T")]
    )
    result = await predict_pathogenicity(params)

    assert len(result.variants) == 1
    assert result.variants[0].pathogenicity_class == "ambiguous"
    assert result.variants[0].pathogenicity_score == 0.5


@pytest.mark.asyncio
@respx.mock
async def test_get_population_frequency():
    """Test gnomAD population frequency query with mocked response."""
    gnomad_response = {
        "data": {
            "variant": {
                "variant_id": "7-140753336-A-T",
                "genome": {
                    "ac": 50,
                    "an": 152000,
                    "ac_hom": 2,
                    "populations": [
                        {"id": "afr", "ac": 5, "an": 20000},
                        {"id": "eas", "ac": 2, "an": 15000},
                        {"id": "nfe", "ac": 30, "an": 80000},
                    ],
                },
                "exome": {
                    "ac": 100,
                    "an": 250000,
                    "ac_hom": 3,
                    "populations": [
                        {"id": "afr", "ac": 10, "an": 40000},
                        {"id": "eas", "ac": 5, "an": 30000},
                        {"id": "nfe", "ac": 60, "an": 120000},
                    ],
                },
            }
        }
    }

    respx.post(GNOMAD_API).mock(return_value=Response(200, json=gnomad_response))

    params = PopulationFrequencyInput(
        variant=VariantPosition(chrom="7", pos=140753336, ref="A", alt="T"),
        genome="GRCh38",
    )
    result = await get_population_frequency(params)

    assert result.chrom == "7"
    assert result.pos == 140753336
    assert result.total_af is not None
    assert result.total_af > 0
    # Total: (50+100) / (152000+250000) = 150/402000
    expected_af = round(150 / 402000, 8)
    assert result.total_af == expected_af
    assert result.homozygote_count == 5  # 2 + 3
    assert "afr" in result.population_frequencies
    assert "nfe" in result.population_frequencies
    # AFR: (5+10) / (20000+40000) = 15/60000
    assert result.population_frequencies["afr"] == round(15 / 60000, 8)


@pytest.mark.asyncio
@respx.mock
async def test_get_population_frequency_not_found():
    """Test gnomAD query for a variant not in the database."""
    gnomad_response = {"data": {"variant": None}}

    respx.post(GNOMAD_API).mock(return_value=Response(200, json=gnomad_response))

    params = PopulationFrequencyInput(
        variant=VariantPosition(chrom="1", pos=1, ref="A", alt="T"),
    )
    result = await get_population_frequency(params)

    assert result.total_af is None
    assert result.population_frequencies == {}
    assert result.homozygote_count == 0


def test_classify_pathogenicity():
    """Test AlphaMissense score classification thresholds."""
    assert _classify_pathogenicity(0.1) == "benign"
    assert _classify_pathogenicity(0.33) == "benign"
    assert _classify_pathogenicity(0.34) == "ambiguous"
    assert _classify_pathogenicity(0.5) == "ambiguous"
    assert _classify_pathogenicity(0.563) == "ambiguous"
    assert _classify_pathogenicity(0.564) == "pathogenic"
    assert _classify_pathogenicity(0.9) == "pathogenic"
