"""Tests for literature-mining MCP server tools with mocked HTTP responses."""

from __future__ import annotations

import pytest
import respx
from httpx import Response

from ..schemas import GeneAssociationInput, PaperDetailInput, SearchLiteratureInput
from ..tools import extract_gene_associations, get_paper_details, search_literature

NCBI_EUTILS_BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
BIORXIV_API_BASE = "https://api.biorxiv.org"

SAMPLE_PUBMED_XML = """\
<?xml version="1.0" ?>
<PubmedArticleSet>
  <PubmedArticle>
    <MedlineCitation>
      <PMID>12345678</PMID>
      <Article>
        <Journal>
          <Title>Nature Genetics</Title>
          <JournalIssue>
            <PubDate><Year>2024</Year></PubDate>
          </JournalIssue>
        </Journal>
        <ArticleTitle>TP53 mutations in BRCA1-associated breast cancer</ArticleTitle>
        <Abstract>
          <AbstractText>We investigated the role of TP53 mutations in BRCA1-associated breast cancer.
Our study found that EGFR signaling is modulated by TP53 status.
The interaction between BRCA1 and TP53 determines treatment response.
KRAS mutations were not associated with this phenotype.</AbstractText>
        </Abstract>
        <AuthorList>
          <Author>
            <LastName>Smith</LastName>
            <Initials>JA</Initials>
          </Author>
          <Author>
            <LastName>Jones</LastName>
            <Initials>BK</Initials>
          </Author>
        </AuthorList>
      </Article>
      <MeshHeadingList>
        <MeshHeading>
          <DescriptorName>Tumor Suppressor Protein p53</DescriptorName>
        </MeshHeading>
        <MeshHeading>
          <DescriptorName>Breast Neoplasms</DescriptorName>
        </MeshHeading>
      </MeshHeadingList>
    </MedlineCitation>
    <PubmedData>
      <ArticleIdList>
        <ArticleId IdType="pubmed">12345678</ArticleId>
        <ArticleId IdType="doi">10.1038/s41588-024-00001-1</ArticleId>
        <ArticleId IdType="pmc">PMC1234567</ArticleId>
      </ArticleIdList>
      <ReferenceList>
        <Reference>
          <ArticleIdList>
            <ArticleId IdType="pubmed">11111111</ArticleId>
          </ArticleIdList>
        </Reference>
        <Reference>
          <ArticleIdList>
            <ArticleId IdType="doi">10.1000/ref2</ArticleId>
          </ArticleIdList>
        </Reference>
      </ReferenceList>
    </PubmedData>
  </PubmedArticle>
</PubmedArticleSet>"""


@pytest.mark.asyncio
@respx.mock
async def test_search_literature_pubmed():
    """Test PubMed literature search with mocked E-utilities."""
    respx.get(f"{NCBI_EUTILS_BASE}/esearch.fcgi").mock(
        return_value=Response(200, json={
            "esearchresult": {
                "count": "1",
                "idlist": ["12345678"],
            }
        })
    )

    respx.get(f"{NCBI_EUTILS_BASE}/esummary.fcgi").mock(
        return_value=Response(200, json={
            "result": {
                "uids": ["12345678"],
                "12345678": {
                    "uid": "12345678",
                    "title": "TP53 mutations in breast cancer",
                    "authors": [
                        {"name": "Smith JA"},
                        {"name": "Jones BK"},
                    ],
                    "fulljournalname": "Nature Genetics",
                    "pubdate": "2024 Jan",
                    "articleids": [
                        {"idtype": "doi", "value": "10.1038/test"},
                    ],
                },
            }
        })
    )

    params = SearchLiteratureInput(
        query="TP53 breast cancer", databases=["pubmed"], max_results=10
    )
    result = await search_literature(params)

    assert result.query == "TP53 breast cancer"
    assert result.total_found == 1
    assert len(result.papers) == 1
    assert result.papers[0].id == "12345678"
    assert result.papers[0].source == "pubmed"
    assert result.papers[0].year == 2024
    assert result.papers[0].doi == "10.1038/test"


@pytest.mark.asyncio
@respx.mock
async def test_search_literature_biorxiv():
    """Test bioRxiv literature search with mocked API."""
    respx.get(f"{BIORXIV_API_BASE}/details/biorxiv/2020-01-01/2030-01-01/0/json").mock(
        return_value=Response(200, json={
            "messages": [{"total": 1}],
            "collection": [
                {
                    "doi": "10.1101/2024.01.01.123456",
                    "title": "Novel protein structure prediction",
                    "authors": "Smith, J.; Jones, B.",
                    "date": "2024-01-15",
                    "abstract": "This paper presents a new method for protein structure prediction using deep learning.",
                },
            ],
        })
    )

    params = SearchLiteratureInput(
        query="protein structure", databases=["biorxiv"], max_results=10
    )
    result = await search_literature(params)

    assert len(result.papers) == 1
    assert result.papers[0].source == "biorxiv"
    assert result.papers[0].year == 2024
    assert "structure prediction" in result.papers[0].abstract_snippet


@pytest.mark.asyncio
@respx.mock
async def test_get_paper_details_pubmed():
    """Test fetching full PubMed paper details."""
    respx.get(f"{NCBI_EUTILS_BASE}/efetch.fcgi").mock(
        return_value=Response(200, text=SAMPLE_PUBMED_XML)
    )

    params = PaperDetailInput(paper_id="12345678", source="pubmed")
    result = await get_paper_details(params)

    assert result.id == "12345678"
    assert "TP53" in result.title
    assert len(result.authors) == 2
    assert result.authors[0] == "Smith JA"
    assert result.journal == "Nature Genetics"
    assert result.year == 2024
    assert "TP53" in result.abstract
    assert len(result.mesh_terms) == 2
    assert "Tumor Suppressor Protein p53" in result.mesh_terms
    assert result.doi == "10.1038/s41588-024-00001-1"
    assert result.pmcid == "PMC1234567"
    assert len(result.references) == 2


@pytest.mark.asyncio
@respx.mock
async def test_extract_gene_associations():
    """Test gene symbol extraction from paper abstract."""
    respx.get(f"{NCBI_EUTILS_BASE}/efetch.fcgi").mock(
        return_value=Response(200, text=SAMPLE_PUBMED_XML)
    )

    params = GeneAssociationInput(paper_id="12345678")
    result = await extract_gene_associations(params)

    assert result.paper_id == "12345678"
    assert len(result.genes) > 0

    gene_symbols = {g.symbol for g in result.genes}
    assert "TP53" in gene_symbols
    assert "BRCA1" in gene_symbols
    assert "EGFR" in gene_symbols
    assert "KRAS" in gene_symbols

    # TP53 should have most mentions
    tp53 = next(g for g in result.genes if g.symbol == "TP53")
    assert tp53.mentions_count >= 2
    assert len(tp53.context_sentences) >= 1


@pytest.mark.asyncio
@respx.mock
async def test_extract_gene_associations_empty_abstract():
    """Test gene extraction when paper has no abstract."""
    empty_xml = """\
<?xml version="1.0" ?>
<PubmedArticleSet>
  <PubmedArticle>
    <MedlineCitation>
      <PMID>99999999</PMID>
      <Article>
        <ArticleTitle>A paper without abstract</ArticleTitle>
      </Article>
    </MedlineCitation>
  </PubmedArticle>
</PubmedArticleSet>"""

    respx.get(f"{NCBI_EUTILS_BASE}/efetch.fcgi").mock(
        return_value=Response(200, text=empty_xml)
    )

    params = GeneAssociationInput(paper_id="99999999")
    result = await extract_gene_associations(params)

    assert result.paper_id == "99999999"
    assert len(result.genes) == 0


@pytest.mark.asyncio
@respx.mock
async def test_search_literature_multiple_databases():
    """Test searching across multiple databases simultaneously."""
    respx.get(f"{NCBI_EUTILS_BASE}/esearch.fcgi").mock(
        return_value=Response(200, json={
            "esearchresult": {"count": "0", "idlist": []}
        })
    )
    respx.get(f"{BIORXIV_API_BASE}/details/biorxiv/2020-01-01/2030-01-01/0/json").mock(
        return_value=Response(200, json={
            "messages": [{"total": 0}],
            "collection": [],
        })
    )

    params = SearchLiteratureInput(
        query="test query", databases=["pubmed", "biorxiv"], max_results=5
    )
    result = await search_literature(params)

    assert result.total_found == 0
    assert len(result.papers) == 0
