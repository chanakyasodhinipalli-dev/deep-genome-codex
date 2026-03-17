"""Tests for sequence-search MCP server tools with mocked HTTP responses."""

from __future__ import annotations

import pytest
import respx
import httpx
from httpx import Response

from ..schemas import BlastInput, FoldseekInput, HmmerInput
from ..tools import blast_search, foldseek_search, hmmer_search

NCBI_BLAST_URL = "https://blast.ncbi.nlm.nih.gov/blast/Blast.cgi"
HMMER_URL = "https://www.ebi.ac.uk/Tools/hmmer/search/hmmscan"
FOLDSEEK_URL = "https://search.foldseek.com/api"

SAMPLE_BLAST_XML = """\
<?xml version="1.0"?>
<BlastOutput>
  <BlastOutput_program>blastp</BlastOutput_program>
  <BlastOutput_db>nr</BlastOutput_db>
  <BlastOutput_query-len>50</BlastOutput_query-len>
  <BlastOutput_iterations>
    <Iteration>
      <Iteration_hits>
        <Hit>
          <Hit_num>1</Hit_num>
          <Hit_id>gi|12345</Hit_id>
          <Hit_def>Test protein [Homo sapiens]</Hit_def>
          <Hit_accession>P12345</Hit_accession>
          <Hit_len>500</Hit_len>
          <Hit_hsps>
            <Hsp>
              <Hsp_bit-score>105.3</Hsp_bit-score>
              <Hsp_evalue>1e-25</Hsp_evalue>
              <Hsp_query-from>1</Hsp_query-from>
              <Hsp_query-to>50</Hsp_query-to>
              <Hsp_hit-from>10</Hsp_hit-from>
              <Hsp_hit-to>60</Hsp_hit-to>
              <Hsp_identity>45</Hsp_identity>
              <Hsp_align-len>50</Hsp_align-len>
              <Hsp_qseq>MKTAYIAKQRQISFVKSHFSRQLEERLGLIEVQAPILSRVGDGTQDNLSGAEKAVQ</Hsp_qseq>
              <Hsp_hseq>MKTAYIAKQRQISFVKSHFSRQLEERLGLIEVQAPILSRVGDGTQDNLSGAEKAVQ</Hsp_hseq>
              <Hsp_midline>MKTAYIAKQRQISFVKSHFSRQLEERLGLIEVQAPILSRVGDGTQDNLSGAEKAVQ</Hsp_midline>
            </Hsp>
          </Hit_hsps>
        </Hit>
      </Iteration_hits>
    </Iteration>
  </BlastOutput_iterations>
</BlastOutput>"""


@pytest.mark.asyncio
@respx.mock
async def test_blast_search():
    """Test BLAST search with mocked NCBI responses."""
    # Mock the submission
    respx.post(NCBI_BLAST_URL).mock(
        return_value=Response(200, text="    RID = FAKE123\n    RTOE = 5\n")
    )
    # Mock the status poll
    respx.get(NCBI_BLAST_URL).mock(
        side_effect=[
            Response(200, text="    Status=READY\n"),
            Response(200, text=SAMPLE_BLAST_XML),
        ]
    )

    params = BlastInput(
        sequence="MKTAYIAKQRQISFVKSHFSRQLEERLGLIEVQAPILSRVGDGTQDNLSGAEKAVQ",
        database="nr",
        program="blastp",
        evalue=10.0,
    )
    result = await blast_search(params)

    assert result.program == "blastp"
    assert result.database == "nr"
    assert result.query_length == 50
    assert result.search_id == "FAKE123"
    assert len(result.hits) == 1
    assert result.hits[0].accession == "P12345"
    assert result.hits[0].evalue == 1e-25
    assert result.hits[0].bitscore == 105.3
    assert result.hits[0].identity == 90.0


@pytest.mark.asyncio
@respx.mock
async def test_hmmer_search():
    """Test HMMER search with mocked EBI response."""
    hmmer_response = {
        "results": {
            "hits": [
                {
                    "name": "PF00069",
                    "acc": "PF00069.28",
                    "evalue": 1e-30,
                    "score": 105.2,
                    "desc": "Protein kinase domain",
                    "domains": [
                        {"ienv": 10, "jenv": 260}
                    ],
                }
            ]
        }
    }

    respx.post(HMMER_URL).mock(return_value=Response(200, json=hmmer_response))

    params = HmmerInput(
        sequence="MKTAYIAKQRQISFVKSHFSRQLEERLGLIEVQAPILSRVGDGTQDNLSGAEKAVQ",
        database="pfam",
        evalue=1e-5,
    )
    result = await hmmer_search(params)

    assert result.database == "pfam"
    assert result.total_hits == 1
    assert result.domains[0].name == "PF00069"
    assert result.domains[0].accession == "PF00069.28"
    assert result.domains[0].evalue == 1e-30
    assert result.domains[0].env_from == 10
    assert result.domains[0].env_to == 260


@pytest.mark.asyncio
@respx.mock
async def test_foldseek_search():
    """Test Foldseek search with mocked API responses."""
    # Mock ticket submission
    respx.post(f"{FOLDSEEK_URL}/ticket").mock(
        return_value=Response(200, json={"id": "ticket123"})
    )
    # Mock status poll
    respx.get(f"{FOLDSEEK_URL}/ticket/ticket123").mock(
        return_value=Response(200, json={"status": "COMPLETE"})
    )
    # Mock result download
    foldseek_result = {
        "results": [
            {
                "alignments": [
                    {
                        "target": "1abc_A",
                        "tmscore": 0.85,
                        "rmsd": 1.2,
                        "alnLength": 150,
                        "qLen": 200,
                        "taxName": "Homo sapiens",
                    }
                ]
            }
        ]
    }
    respx.get(f"{FOLDSEEK_URL}/result/download/ticket123").mock(
        return_value=Response(200, json=foldseek_result)
    )

    pdb_data = "ATOM      1  N   ALA A   1       0.000   0.000   0.000  1.00  0.00           N\nEND"
    params = FoldseekInput(pdb_data=pdb_data, database="pdb100", mode="3diaa")
    result = await foldseek_search(params)

    assert result.mode == "3diaa"
    assert result.database == "pdb100"
    assert len(result.structural_hits) == 1
    assert result.structural_hits[0].pdb_id == "1abc"
    assert result.structural_hits[0].chain == "A"
    assert result.structural_hits[0].tmscore == 0.85
    assert result.structural_hits[0].rmsd == 1.2
    assert result.structural_hits[0].aligned_length == 150


@pytest.mark.asyncio
@respx.mock
async def test_hmmer_filters_by_evalue():
    """Test that HMMER results are filtered by e-value threshold."""
    hmmer_response = {
        "results": {
            "hits": [
                {
                    "name": "PF00069",
                    "acc": "PF00069.28",
                    "evalue": 1e-30,
                    "score": 105.2,
                    "desc": "Protein kinase domain",
                    "domains": [{"ienv": 10, "jenv": 260}],
                },
                {
                    "name": "PF99999",
                    "acc": "PF99999.1",
                    "evalue": 0.5,
                    "score": 5.0,
                    "desc": "Weak hit",
                    "domains": [{"ienv": 1, "jenv": 10}],
                },
            ]
        }
    }
    respx.post(HMMER_URL).mock(return_value=Response(200, json=hmmer_response))

    params = HmmerInput(sequence="MKTAYIAKQRQISFVK" * 3, database="pfam", evalue=1e-5)
    result = await hmmer_search(params)

    assert result.total_hits == 1
    assert result.domains[0].name == "PF00069"
