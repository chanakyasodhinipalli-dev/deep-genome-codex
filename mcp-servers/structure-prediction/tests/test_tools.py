"""Tests for structure-prediction MCP server tools with mocked HTTP responses."""

from __future__ import annotations

import json

import pytest
import respx
from httpx import Response

from ..schemas import ChaiInput, ESMFoldInput, QualityInput
from ..tools import assess_quality, predict_structure_chai, predict_structure_esmfold

ESMFOLD_URL = "https://api.esmatlas.com/foldSequence/v1/pdb/"


def _make_pdb_lines(plddt_scores: list[float]) -> str:
    """Generate minimal PDB ATOM records with B-factor column set to pLDDT values."""
    lines = []
    for i, score in enumerate(plddt_scores, start=1):
        #        ATOM serial name resn c resseq   x       y       z     occ   bfactor
        line = (
            f"ATOM  {i:5d}  CA  ALA A{i:4d}    "
            f"   0.000   0.000   0.000  1.00{score:6.2f}           C"
        )
        lines.append(line)
    lines.append("END")
    return "\n".join(lines)


SAMPLE_PDB = _make_pdb_lines([92.5, 88.3, 95.1, 45.0, 30.2, 25.8, 40.1, 85.6, 90.0, 78.4])


@pytest.mark.asyncio
@respx.mock
async def test_predict_structure_esmfold():
    """Test ESMFold prediction with mocked API."""
    respx.post(ESMFOLD_URL).mock(
        return_value=Response(200, text=SAMPLE_PDB)
    )

    params = ESMFoldInput(sequence="MKFLILLFNILCLFPVLAADNHGVS")
    result = await predict_structure_esmfold(params)

    assert result.model_name == "ESMFold v1"
    assert result.pdb_data == SAMPLE_PDB
    assert len(result.plddt_scores) == 10
    assert result.plddt_scores[0] == 92.5
    assert 0 < result.mean_plddt <= 100
    assert result.prediction_time_seconds >= 0


@pytest.mark.asyncio
@respx.mock
async def test_predict_structure_chai():
    """Test Chai-1 prediction with mocked Triton HTTP endpoint."""
    triton_response = {
        "outputs": [
            {
                "name": "PDB_OUTPUT",
                "data": [SAMPLE_PDB],
            },
            {
                "name": "PLDDT_SCORES",
                "data": [92.5, 88.3, 95.1, 45.0, 30.2, 25.8, 40.1, 85.6, 90.0, 78.4],
            },
        ]
    }

    respx.post("http://localhost:8000/v2/models/chai1/infer").mock(
        return_value=Response(200, json=triton_response)
    )

    params = ChaiInput(
        sequences=["MKFLILLFNILCLFPVLAADNHGVS", "MKTAYIAKQRQISFVKSHFS"],
        ligands=None,
    )
    result = await predict_structure_chai(params)

    assert result.model_name == "Chai-1"
    assert result.pdb_data == SAMPLE_PDB
    assert len(result.plddt_scores) == 10
    assert result.prediction_time_seconds >= 0


@pytest.mark.asyncio
async def test_assess_quality():
    """Test quality assessment on PDB data with known pLDDT scores."""
    params = QualityInput(pdb_data=SAMPLE_PDB)
    result = await assess_quality(params)

    assert 0 < result.mean_plddt < 100
    # We have scores: [92.5, 88.3, 95.1, 45.0, 30.2, 25.8, 40.1, 85.6, 90.0, 78.4]
    # High confidence (>70): 92.5, 88.3, 95.1, 85.6, 90.0, 78.4 = 6/10 = 60%
    assert result.pct_high_confidence == 60.0
    # Very high (>90): 92.5, 95.1, 90.0 — wait, 90.0 is not >90 — so 92.5, 95.1 = 2/10 = 20%
    assert result.pct_very_high_confidence == 20.0
    # Low confidence regions (<50): residues 4,5,6,7 (45.0, 30.2, 25.8, 40.1)
    assert len(result.low_confidence_regions) == 1
    assert result.low_confidence_regions[0].start == 4
    assert result.low_confidence_regions[0].end == 7


@pytest.mark.asyncio
async def test_assess_quality_no_atoms():
    """Test that assess_quality raises on empty PDB data."""
    params = QualityInput(pdb_data="REMARK This file has no atoms\nEND\n")
    with pytest.raises(ValueError, match="No ATOM records found"):
        await assess_quality(params)


@pytest.mark.asyncio
async def test_assess_quality_all_high_confidence():
    """Test quality assessment when all residues have high pLDDT."""
    pdb = _make_pdb_lines([95.0, 92.0, 88.0, 91.5, 97.3])
    params = QualityInput(pdb_data=pdb)
    result = await assess_quality(params)

    assert result.pct_high_confidence == 100.0
    assert len(result.low_confidence_regions) == 0
