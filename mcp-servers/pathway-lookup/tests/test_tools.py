"""Tests for pathway-lookup MCP server tools with mocked HTTP responses."""

from __future__ import annotations

import pytest
import respx
from httpx import Response

from ..schemas import DrugTargetInput, InteractionInput, PathwayInput
from ..tools import (
    _hypergeometric_pvalue,
    get_drug_targets,
    get_interactions,
    get_pathways,
)

KEGG_BASE = "https://rest.kegg.jp"
STRING_BASE = "https://string-db.org/api"
OPEN_TARGETS_GQL = "https://api.platform.opentargets.org/api/v4/graphql"


@pytest.mark.asyncio
@respx.mock
async def test_get_pathways():
    """Test KEGG pathway enrichment with mocked responses."""
    # Mock gene symbol lookup
    respx.get(f"{KEGG_BASE}/find/hsa/TP53+BRCA1").mock(
        return_value=Response(
            200,
            text="hsa:7157\tTP53, p53; tumor protein p53\nhsa:672\tBRCA1; BRCA1 DNA repair\n",
        )
    )

    # Mock pathway links for TP53
    respx.get(f"{KEGG_BASE}/link/pathway/hsa:7157").mock(
        return_value=Response(200, text="hsa:7157\tpath:hsa04115\nhsa:7157\tpath:hsa05200\n")
    )

    # Mock pathway links for BRCA1
    respx.get(f"{KEGG_BASE}/link/pathway/hsa:672").mock(
        return_value=Response(200, text="hsa:672\tpath:hsa04115\n")
    )

    # Mock pathway sizes
    respx.get(f"{KEGG_BASE}/link/hsa/hsa04115").mock(
        return_value=Response(200, text="\n".join(f"hsa04115\thsa:{i}" for i in range(72)))
    )
    respx.get(f"{KEGG_BASE}/link/hsa/hsa05200").mock(
        return_value=Response(200, text="\n".join(f"hsa05200\thsa:{i}" for i in range(200)))
    )

    # Mock organism gene count
    respx.get(f"{KEGG_BASE}/info/hsa").mock(
        return_value=Response(200, text="hsa             Homo sapiens\n             gene            23456\n")
    )

    # Mock pathway names
    respx.get(f"{KEGG_BASE}/get/hsa04115").mock(
        return_value=Response(200, text="ENTRY       hsa04115\nNAME        p53 signaling pathway - Homo sapiens (human)\n")
    )
    respx.get(f"{KEGG_BASE}/get/hsa05200").mock(
        return_value=Response(200, text="ENTRY       hsa05200\nNAME        Pathways in cancer - Homo sapiens (human)\n")
    )

    params = PathwayInput(gene_list=["TP53", "BRCA1"], organism="hsa")
    result = await get_pathways(params)

    assert result.organism == "hsa"
    assert len(result.pathways) >= 1
    # p53 signaling should have both genes
    p53_pathway = next((p for p in result.pathways if "p53" in p.name.lower()), None)
    assert p53_pathway is not None
    assert len(p53_pathway.genes_found) == 2


@pytest.mark.asyncio
@respx.mock
async def test_get_interactions():
    """Test STRING interaction query with mocked response."""
    string_response = [
        {
            "stringId_A": "9606.ENSP00000269305",
            "stringId_B": "9606.ENSP00000418960",
            "preferredName_A": "TP53",
            "preferredName_B": "MDM2",
            "score": 999,
            "escore": 900,
            "dscore": 900,
            "tscore": 950,
            "ascore": 100,
            "nscore": 0,
            "pscore": 0,
            "annotation_A": "Tumor protein p53",
            "annotation_B": "MDM2 proto-oncogene",
        }
    ]

    respx.get(f"{STRING_BASE}/json/interaction_partners").mock(
        return_value=Response(200, json=string_response)
    )

    params = InteractionInput(protein="TP53", confidence=0.7, organism=9606)
    result = await get_interactions(params)

    assert result.query_protein == "TP53"
    assert len(result.nodes) >= 2
    assert len(result.edges) == 1
    assert result.edges[0].source == "TP53"
    assert result.edges[0].target == "MDM2"
    assert result.edges[0].score == 0.999


@pytest.mark.asyncio
@respx.mock
async def test_get_drug_targets():
    """Test Open Targets drug target query with mocked response."""
    # Mock gene symbol -> Ensembl ID resolution
    search_response = {
        "data": {
            "search": {
                "hits": [
                    {"id": "ENSG00000146648", "entity": "target", "name": "EGFR"}
                ]
            }
        }
    }

    drug_response = {
        "data": {
            "target": {
                "id": "ENSG00000146648",
                "approvedSymbol": "EGFR",
                "knownDrugs": {
                    "rows": [
                        {
                            "drug": {
                                "name": "ERLOTINIB",
                                "drugType": "Small molecule",
                                "maximumClinicalTrialPhase": 4,
                                "mechanismsOfAction": {
                                    "rows": [
                                        {"mechanismOfAction": "EGFR inhibitor"}
                                    ]
                                },
                            },
                            "disease": {"name": "Non-small cell lung carcinoma"},
                        },
                        {
                            "drug": {
                                "name": "CETUXIMAB",
                                "drugType": "Antibody",
                                "maximumClinicalTrialPhase": 4,
                                "mechanismsOfAction": {
                                    "rows": [
                                        {"mechanismOfAction": "EGFR antagonist"}
                                    ]
                                },
                            },
                            "disease": {"name": "Colorectal carcinoma"},
                        },
                    ]
                },
            }
        }
    }

    # The search request is first, then the drug target query
    respx.post(OPEN_TARGETS_GQL).mock(
        side_effect=[
            Response(200, json=search_response),
            Response(200, json=drug_response),
        ]
    )

    params = DrugTargetInput(gene="EGFR")
    result = await get_drug_targets(params)

    assert result.gene == "EGFR"
    assert len(result.drugs) == 2
    assert result.drugs[0].name == "ERLOTINIB"
    assert result.drugs[0].phase == 4
    assert result.drugs[0].mechanism == "EGFR inhibitor"
    assert result.drugs[1].name == "CETUXIMAB"
    assert result.drugs[1].type == "Antibody"


def test_hypergeometric_pvalue():
    """Test the hypergeometric p-value calculation."""
    # k=2 successes in n=10 draws from population with K=50 successes in N=1000
    pval = _hypergeometric_pvalue(k=2, n=10, K=50, N=1000)
    assert 0 < pval < 1

    # Edge case: k=0 should return 1.0
    pval_zero = _hypergeometric_pvalue(k=0, n=10, K=50, N=1000)
    assert pval_zero == 1.0

    # Very enriched: all query genes in a small pathway
    pval_enriched = _hypergeometric_pvalue(k=5, n=5, K=10, N=20000)
    assert pval_enriched < 0.001


@pytest.mark.asyncio
@respx.mock
async def test_get_interactions_filters_low_confidence():
    """Test that low-confidence interactions are filtered out."""
    string_response = [
        {
            "preferredName_A": "TP53",
            "preferredName_B": "LOW_CONF",
            "score": 200,
            "escore": 0, "dscore": 0, "tscore": 0, "ascore": 0, "nscore": 0, "pscore": 0,
        },
        {
            "preferredName_A": "TP53",
            "preferredName_B": "HIGH_CONF",
            "score": 900,
            "escore": 800, "dscore": 0, "tscore": 0, "ascore": 0, "nscore": 0, "pscore": 0,
        },
    ]

    respx.get(f"{STRING_BASE}/json/interaction_partners").mock(
        return_value=Response(200, json=string_response)
    )

    params = InteractionInput(protein="TP53", confidence=0.7)
    result = await get_interactions(params)

    assert len(result.edges) == 1
    assert result.edges[0].target == "HIGH_CONF"
