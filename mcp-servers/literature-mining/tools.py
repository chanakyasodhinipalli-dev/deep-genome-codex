"""Tool implementation functions for literature mining MCP server."""

from __future__ import annotations

import asyncio
import re
import xml.etree.ElementTree as ET

import httpx

from .schemas import (
    GeneAssociationInput,
    GeneAssociations,
    GeneReference,
    PaperDetail,
    PaperDetailInput,
    PaperResults,
    PaperSummary,
    SearchLiteratureInput,
)

NCBI_EUTILS_BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
BIORXIV_API_BASE = "https://api.biorxiv.org"

_HTTP_TIMEOUT = 30.0
_NCBI_RATE_LIMIT_DELAY = 0.34

# Comprehensive regex for human gene symbols:
# Must be 2-10 uppercase letters/digits, start with letter, may end with digit
# Excludes common English words that look like gene symbols
_GENE_SYMBOL_PATTERN = re.compile(
    r'\b([A-Z][A-Z0-9]{1,9}(?:-[A-Z0-9]{1,5})?)\b'
)

# Words that match gene-symbol pattern but are not genes
_GENE_STOP_WORDS = frozenset({
    "AND", "OR", "NOT", "THE", "FOR", "WITH", "FROM", "INTO", "THAT", "THIS",
    "WERE", "BEEN", "HAVE", "HAS", "HAD", "ARE", "WAS", "BUT", "ALL", "CAN",
    "HER", "THAN", "EACH", "WHICH", "THEIR", "WILL", "OTHER", "ABOUT",
    "OUT", "MANY", "THEN", "THEM", "THESE", "SOME", "WOULD", "MAKE",
    "LIKE", "HIM", "TIME", "VERY", "WHEN", "COME", "COULD", "NOW",
    "AFTER", "USE", "TWO", "HOW", "OUR", "WORK", "FIRST", "ALSO",
    "NEW", "BECAUSE", "WAY", "MAY", "PEOPLE", "DNA", "RNA", "PCR",
    "MRI", "ICU", "BMI", "WHO", "CDC", "FDA", "NIH", "USA", "RESULTS",
    "METHODS", "CONCLUSION", "BACKGROUND", "OBJECTIVE", "STUDY", "DATA",
    "PATIENTS", "CELL", "CELLS", "TYPE", "ROLE", "BOTH", "GENE", "GENES",
    "EXPRESSION", "PROTEIN", "FIGURE", "TABLE", "HUMAN", "MOUSE", "ANALYSIS",
    "TREATMENT", "EFFECT", "SHOWED", "FOUND", "USING", "HIGH", "LOW",
    "TOTAL", "MEAN", "LEVEL", "GROUP", "CASE", "RISK",
})


# ── Literature search ───────────────────────────────────────────────────────

async def search_literature(params: SearchLiteratureInput) -> PaperResults:
    """Search PubMed and/or bioRxiv/medRxiv for papers matching query."""
    all_papers: list[PaperSummary] = []
    total_found = 0

    tasks = []
    if "pubmed" in params.databases:
        tasks.append(("pubmed", _search_pubmed(params.query, params.max_results)))
    if "biorxiv" in params.databases:
        tasks.append(("biorxiv", _search_biorxiv(params.query, params.max_results, "biorxiv")))
    if "medrxiv" in params.databases:
        tasks.append(("medrxiv", _search_biorxiv(params.query, params.max_results, "medrxiv")))

    results = await asyncio.gather(
        *(task for _, task in tasks),
        return_exceptions=True,
    )

    for i, result in enumerate(results):
        if isinstance(result, Exception):
            continue
        papers, count = result
        all_papers.extend(papers)
        total_found += count

    # Sort by year descending, then limit
    all_papers.sort(key=lambda p: p.year, reverse=True)
    all_papers = all_papers[:params.max_results]

    return PaperResults(
        query=params.query,
        total_found=total_found,
        papers=all_papers,
    )


async def _search_pubmed(query: str, max_results: int) -> tuple[list[PaperSummary], int]:
    """Search PubMed via E-utilities esearch + esummary."""
    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        # Step 1: esearch
        search_resp = await client.get(
            f"{NCBI_EUTILS_BASE}/esearch.fcgi",
            params={
                "db": "pubmed",
                "term": query,
                "retmax": max_results,
                "retmode": "json",
                "sort": "relevance",
            },
        )
        search_resp.raise_for_status()
        search_data = search_resp.json()

        result = search_data.get("esearchresult", {})
        id_list = result.get("idlist", [])
        total_count = int(result.get("count", 0))

        if not id_list:
            return [], total_count

        await asyncio.sleep(_NCBI_RATE_LIMIT_DELAY)

        # Step 2: esummary to get paper details
        summary_resp = await client.get(
            f"{NCBI_EUTILS_BASE}/esummary.fcgi",
            params={
                "db": "pubmed",
                "id": ",".join(id_list),
                "retmode": "json",
            },
        )
        summary_resp.raise_for_status()
        summary_data = summary_resp.json()

    result_set = summary_data.get("result", {})
    uid_list = result_set.get("uids", [])

    papers: list[PaperSummary] = []
    for uid in uid_list:
        entry = result_set.get(uid)
        if not entry or isinstance(entry, list):
            continue

        authors = []
        for author in entry.get("authors", []):
            name = author.get("name", "")
            if name:
                authors.append(name)

        # Parse publication date
        pub_date = entry.get("pubdate", "")
        year = 0
        if pub_date:
            try:
                year = int(pub_date[:4])
            except (ValueError, IndexError):
                pass

        # Get DOI from article IDs
        doi = ""
        for aid in entry.get("articleids", []):
            if aid.get("idtype") == "doi":
                doi = aid.get("value", "")
                break

        papers.append(PaperSummary(
            id=uid,
            title=entry.get("title", ""),
            authors=authors[:10],  # Limit to first 10 authors
            journal=entry.get("fulljournalname", entry.get("source", "")),
            year=year,
            abstract_snippet="",  # esummary doesn't include abstract
            source="pubmed",
            doi=doi,
        ))

    return papers, total_count


async def _search_biorxiv(
    query: str, max_results: int, server: str
) -> tuple[list[PaperSummary], int]:
    """Search bioRxiv/medRxiv via their content API.

    The bioRxiv API supports searching by date range and cursor-based pagination.
    For keyword search we use the details endpoint.
    """
    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        resp = await client.get(
            f"{BIORXIV_API_BASE}/details/{server}/2020-01-01/2030-01-01/0/json",
            params={"term": query},
        )

        if resp.status_code != 200:
            # Fallback: try the search-style URL
            resp = await client.get(
                f"https://api.biorxiv.org/covid19/0/json",
            )
            if resp.status_code != 200:
                return [], 0

        data = resp.json()

    messages = data.get("messages", [{}])
    total = int(messages[0].get("total", 0)) if messages else 0

    collection = data.get("collection", [])

    papers: list[PaperSummary] = []
    for item in collection[:max_results]:
        # Parse date
        date_str = item.get("date", "")
        year = 0
        if date_str:
            try:
                year = int(date_str[:4])
            except (ValueError, IndexError):
                pass

        authors_str = item.get("authors", "")
        authors = [a.strip() for a in authors_str.split(";") if a.strip()][:10]

        abstract = item.get("abstract", "")
        snippet = abstract[:300] if abstract else ""

        papers.append(PaperSummary(
            id=item.get("doi", ""),
            title=item.get("title", ""),
            authors=authors,
            journal=server,
            year=year,
            abstract_snippet=snippet,
            source=server,
            doi=item.get("doi", ""),
        ))

    return papers, total


# ── Paper details ───────────────────────────────────────────────────────────

async def get_paper_details(params: PaperDetailInput) -> PaperDetail:
    """Fetch full details for a paper from PubMed or bioRxiv."""
    if params.source == "pubmed":
        return await _get_pubmed_details(params.paper_id)
    else:
        return await _get_biorxiv_details(params.paper_id, params.source)


async def _get_pubmed_details(pmid: str) -> PaperDetail:
    """Fetch full paper details from PubMed via efetch XML."""
    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        resp = await client.get(
            f"{NCBI_EUTILS_BASE}/efetch.fcgi",
            params={
                "db": "pubmed",
                "id": pmid,
                "rettype": "xml",
                "retmode": "xml",
            },
        )
        resp.raise_for_status()

    root = ET.fromstring(resp.text)
    article = root.find(".//PubmedArticle")
    if article is None:
        return PaperDetail(id=pmid, title="", authors=[], source="pubmed")

    # Title
    title_el = article.find(".//ArticleTitle")
    title = _xml_text(title_el) if title_el is not None else ""

    # Authors
    authors: list[str] = []
    for author_el in article.findall(".//Author"):
        last = _xml_text(author_el.find("LastName"))
        initials = _xml_text(author_el.find("Initials"))
        if last:
            authors.append(f"{last} {initials}".strip())

    # Journal
    journal_el = article.find(".//Journal/Title")
    journal = _xml_text(journal_el) if journal_el is not None else ""

    # Year
    year = 0
    year_el = article.find(".//PubDate/Year")
    if year_el is not None and year_el.text:
        try:
            year = int(year_el.text)
        except ValueError:
            pass

    # Abstract
    abstract_parts: list[str] = []
    for abstract_el in article.findall(".//AbstractText"):
        label = abstract_el.get("Label", "")
        text = _xml_all_text(abstract_el)
        if label:
            abstract_parts.append(f"{label}: {text}")
        else:
            abstract_parts.append(text)
    abstract = " ".join(abstract_parts)

    # MeSH terms
    mesh_terms: list[str] = []
    for mesh_el in article.findall(".//MeshHeading/DescriptorName"):
        term = _xml_text(mesh_el)
        if term:
            mesh_terms.append(term)

    # DOI
    doi = ""
    for aid_el in article.findall(".//ArticleId"):
        if aid_el.get("IdType") == "doi":
            doi = _xml_text(aid_el)
            break

    # PMCID
    pmcid = ""
    for aid_el in article.findall(".//ArticleId"):
        if aid_el.get("IdType") == "pmc":
            pmcid = _xml_text(aid_el)
            break

    # References
    references: list[str] = []
    for ref_el in article.findall(".//Reference"):
        for aid_el in ref_el.findall(".//ArticleId"):
            if aid_el.get("IdType") in ("pubmed", "doi"):
                ref_id = _xml_text(aid_el)
                if ref_id:
                    references.append(ref_id)
                    break

    return PaperDetail(
        id=pmid,
        title=title,
        authors=authors,
        journal=journal,
        year=year,
        abstract=abstract,
        mesh_terms=mesh_terms,
        references=references[:50],
        doi=doi,
        pmcid=pmcid,
    )


async def _get_biorxiv_details(doi: str, source: str) -> PaperDetail:
    """Fetch paper details from bioRxiv/medRxiv API."""
    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        resp = await client.get(
            f"{BIORXIV_API_BASE}/details/{source}/{doi}/na/json",
        )
        resp.raise_for_status()

    data = resp.json()
    collection = data.get("collection", [])

    if not collection:
        return PaperDetail(id=doi, title="", authors=[])

    # Use most recent version
    item = collection[-1]

    authors_str = item.get("authors", "")
    authors = [a.strip() for a in authors_str.split(";") if a.strip()]

    date_str = item.get("date", "")
    year = 0
    if date_str:
        try:
            year = int(date_str[:4])
        except (ValueError, IndexError):
            pass

    return PaperDetail(
        id=doi,
        title=item.get("title", ""),
        authors=authors,
        journal=source,
        year=year,
        abstract=item.get("abstract", ""),
        mesh_terms=[],
        references=[],
        doi=doi,
        pmcid="",
    )


def _xml_text(el: ET.Element | None) -> str:
    """Get text content of an XML element."""
    if el is None:
        return ""
    return el.text or ""


def _xml_all_text(el: ET.Element) -> str:
    """Get all text content including tail text from child elements."""
    parts = []
    if el.text:
        parts.append(el.text)
    for child in el:
        if child.text:
            parts.append(child.text)
        if child.tail:
            parts.append(child.tail)
    return "".join(parts)


# ── Gene association extraction ────────────────────────────────────────────

async def extract_gene_associations(params: GeneAssociationInput) -> GeneAssociations:
    """Extract gene/protein mentions from a PubMed paper's abstract.

    Uses regex pattern matching for standard gene symbols (e.g. TP53, BRCA1, EGFR).
    Filters out common English abbreviations and non-gene acronyms.
    """
    # First fetch the paper abstract
    detail = await _get_pubmed_details(params.paper_id)

    if not detail.abstract:
        return GeneAssociations(paper_id=params.paper_id, genes=[])

    abstract = detail.abstract
    sentences = _split_sentences(abstract)

    # Find gene mentions
    gene_mentions: dict[str, list[str]] = {}

    for sentence in sentences:
        matches = _GENE_SYMBOL_PATTERN.findall(sentence)
        for match in matches:
            symbol = match.upper()
            if symbol in _GENE_STOP_WORDS:
                continue
            if len(symbol) < 2:
                continue
            # Must contain at least one letter (not just numbers)
            if not any(c.isalpha() for c in symbol):
                continue

            if symbol not in gene_mentions:
                gene_mentions[symbol] = []
            # Avoid duplicate sentences
            if sentence not in gene_mentions[symbol]:
                gene_mentions[symbol].append(sentence)

    # Build results sorted by mention count
    genes: list[GeneReference] = []
    for symbol, contexts in sorted(
        gene_mentions.items(), key=lambda x: len(x[1]), reverse=True
    ):
        genes.append(GeneReference(
            symbol=symbol,
            mentions_count=len(contexts),
            context_sentences=contexts[:5],  # Limit context sentences
        ))

    return GeneAssociations(paper_id=params.paper_id, genes=genes)


def _split_sentences(text: str) -> list[str]:
    """Split text into sentences using basic rules."""
    # Split on period followed by space and capital letter, or on newline
    raw_sentences = re.split(r'(?<=[.!?])\s+(?=[A-Z])', text)
    sentences = []
    for s in raw_sentences:
        s = s.strip()
        if s:
            sentences.append(s)
    return sentences
