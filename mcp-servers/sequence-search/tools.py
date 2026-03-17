"""Tool implementation functions for sequence search MCP server."""

from __future__ import annotations

import asyncio
import xml.etree.ElementTree as ET

import httpx

from .schemas import (
    BlastAlignment,
    BlastHit,
    BlastInput,
    BlastResults,
    FoldseekHit,
    FoldseekInput,
    FoldseekResults,
    HmmerDomain,
    HmmerInput,
    HmmerResults,
)

NCBI_BLAST_URL = "https://blast.ncbi.nlm.nih.gov/blast/Blast.cgi"
HMMER_URL = "https://www.ebi.ac.uk/Tools/hmmer/search/hmmscan"
FOLDSEEK_URL = "https://search.foldseek.com/api"

# NCBI asks for <=3 requests/sec — we space polling at 10s minimum
_BLAST_POLL_INTERVAL = 10.0
_BLAST_MAX_WAIT = 600.0
_HTTP_TIMEOUT = 30.0


async def blast_search(params: BlastInput) -> BlastResults:
    """Submit a BLAST search to NCBI and poll for results."""
    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        # 1. Submit the search
        submit_params = {
            "CMD": "Put",
            "PROGRAM": params.program,
            "DATABASE": params.database,
            "QUERY": params.sequence,
            "EXPECT": str(params.evalue),
            "FORMAT_TYPE": "XML",
        }
        resp = await client.post(NCBI_BLAST_URL, data=submit_params)
        resp.raise_for_status()

        body = resp.text
        rid = _extract_field(body, "RID")
        if not rid:
            raise RuntimeError("NCBI BLAST did not return an RID.")

        # 2. Poll until ready
        elapsed = 0.0
        while elapsed < _BLAST_MAX_WAIT:
            await asyncio.sleep(_BLAST_POLL_INTERVAL)
            elapsed += _BLAST_POLL_INTERVAL

            poll_resp = await client.get(
                NCBI_BLAST_URL,
                params={"CMD": "Get", "RID": rid, "FORMAT_OBJECT": "SearchInfo"},
            )
            poll_resp.raise_for_status()
            status = _extract_field(poll_resp.text, "Status")

            if status == "READY":
                break
            if status == "FAILED":
                raise RuntimeError(f"BLAST search {rid} failed on server side.")
            if status == "UNKNOWN":
                raise RuntimeError(f"BLAST search {rid} expired or is unknown.")
        else:
            raise TimeoutError(f"BLAST search {rid} did not complete within {_BLAST_MAX_WAIT}s.")

        # 3. Retrieve XML results
        result_resp = await client.get(
            NCBI_BLAST_URL,
            params={"CMD": "Get", "RID": rid, "FORMAT_TYPE": "XML"},
        )
        result_resp.raise_for_status()

    return _parse_blast_xml(result_resp.text, params, rid)


def _extract_field(html: str, field: str) -> str | None:
    """Extract a QBlastInfo field from NCBI response HTML."""
    marker = f"{field} = "
    for line in html.splitlines():
        line = line.strip()
        if line.startswith(marker):
            return line[len(marker):].strip()
    return None


def _parse_blast_xml(xml_text: str, params: BlastInput, rid: str) -> BlastResults:
    """Parse NCBI BLAST XML output into BlastResults."""
    root = ET.fromstring(xml_text)
    ns = ""  # NCBI BLAST XML has no namespace

    query_len_el = root.find(f".//{ns}BlastOutput_query-len")
    query_length = int(query_len_el.text) if query_len_el is not None and query_len_el.text else len(params.sequence)

    hits: list[BlastHit] = []
    for hit_el in root.findall(f".//{ns}Hit"):
        accession = _el_text(hit_el, "Hit_accession", "")
        description = _el_text(hit_el, "Hit_def", "")

        for hsp_el in hit_el.findall(f".//{ns}Hsp"):
            evalue = float(_el_text(hsp_el, "Hsp_evalue", "999"))
            bitscore = float(_el_text(hsp_el, "Hsp_bit-score", "0"))
            identity_count = int(_el_text(hsp_el, "Hsp_identity", "0"))
            align_len = int(_el_text(hsp_el, "Hsp_align-len", "1"))
            identity_pct = round(identity_count / align_len * 100, 2)

            alignment = BlastAlignment(
                query_start=int(_el_text(hsp_el, "Hsp_query-from", "0")),
                query_end=int(_el_text(hsp_el, "Hsp_query-to", "0")),
                subject_start=int(_el_text(hsp_el, "Hsp_hit-from", "0")),
                subject_end=int(_el_text(hsp_el, "Hsp_hit-to", "0")),
                query_seq=_el_text(hsp_el, "Hsp_qseq", ""),
                subject_seq=_el_text(hsp_el, "Hsp_hseq", ""),
                midline=_el_text(hsp_el, "Hsp_midline", ""),
            )

            hits.append(BlastHit(
                accession=accession,
                description=description,
                evalue=evalue,
                bitscore=bitscore,
                identity=identity_pct,
                alignment=alignment,
            ))

    return BlastResults(
        program=params.program,
        database=params.database,
        query_length=query_length,
        hits=hits,
        search_id=rid,
    )


def _el_text(parent: ET.Element, tag: str, default: str) -> str:
    """Safely extract text from an XML element."""
    el = parent.find(tag)
    if el is not None and el.text is not None:
        return el.text
    return default


async def hmmer_search(params: HmmerInput) -> HmmerResults:
    """Submit a protein sequence to HMMER hmmscan and return domain hits."""
    db_map = {
        "pfam": "pfam",
        "tigrfam": "tigrfam",
    }
    hmmdb = db_map[params.database]

    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(
            HMMER_URL,
            data={
                "seqdb": hmmdb,
                "seq": f">query\n{params.sequence}\n",
            },
            headers={"Accept": "application/json"},
            follow_redirects=True,
        )
        resp.raise_for_status()

    data = resp.json()
    results_obj = data.get("results", data)

    domains: list[HmmerDomain] = []

    hits_list = results_obj.get("hits", [])
    for hit in hits_list:
        hit_evalue = float(hit.get("evalue", 999))
        if hit_evalue > params.evalue:
            continue

        domain_list = hit.get("domains", [])
        if domain_list:
            for dom in domain_list:
                domains.append(HmmerDomain(
                    name=hit.get("name", ""),
                    accession=hit.get("acc", ""),
                    evalue=hit_evalue,
                    score=float(hit.get("score", 0)),
                    description=hit.get("desc", ""),
                    env_from=int(dom.get("ienv", dom.get("env_from", 0))),
                    env_to=int(dom.get("jenv", dom.get("env_to", 0))),
                ))
        else:
            domains.append(HmmerDomain(
                name=hit.get("name", ""),
                accession=hit.get("acc", ""),
                evalue=hit_evalue,
                score=float(hit.get("score", 0)),
                description=hit.get("desc", ""),
                env_from=0,
                env_to=0,
            ))

    return HmmerResults(
        query_length=len(params.sequence),
        database=params.database,
        domains=domains,
        total_hits=len(domains),
    )


async def foldseek_search(params: FoldseekInput) -> FoldseekResults:
    """Submit a PDB structure to Foldseek API for structural similarity search."""
    async with httpx.AsyncClient(timeout=120.0) as client:
        # 1. Submit ticket
        submit_resp = await client.post(
            f"{FOLDSEEK_URL}/ticket",
            data={
                "q": params.pdb_data,
                "database[]": params.database,
                "mode": params.mode,
            },
        )
        submit_resp.raise_for_status()
        ticket_data = submit_resp.json()

        ticket_id = ticket_data.get("id")
        if not ticket_id:
            raise RuntimeError("Foldseek did not return a ticket ID.")

        # 2. Poll for completion
        max_wait = 300.0
        elapsed = 0.0
        poll_interval = 5.0

        while elapsed < max_wait:
            await asyncio.sleep(poll_interval)
            elapsed += poll_interval

            status_resp = await client.get(f"{FOLDSEEK_URL}/ticket/{ticket_id}")
            status_resp.raise_for_status()
            status_data = status_resp.json()

            status = status_data.get("status")
            if status == "COMPLETE":
                break
            if status == "ERROR":
                raise RuntimeError(f"Foldseek search {ticket_id} failed.")
        else:
            raise TimeoutError(f"Foldseek search {ticket_id} did not complete within {max_wait}s.")

        # 3. Retrieve results
        result_resp = await client.get(
            f"{FOLDSEEK_URL}/result/download/{ticket_id}",
            params={"format": "json"},
        )
        result_resp.raise_for_status()
        result_data = result_resp.json()

    return _parse_foldseek_results(result_data, params)


def _parse_foldseek_results(data: dict | list, params: FoldseekInput) -> FoldseekResults:
    """Parse Foldseek JSON results into FoldseekResults."""
    structural_hits: list[FoldseekHit] = []
    query_length = 0

    results_list = data if isinstance(data, list) else data.get("results", [data])

    for result_block in results_list:
        alignments = result_block if isinstance(result_block, list) else result_block.get("alignments", [])
        for aln in alignments:
            target = aln.get("target", "")
            # Parse PDB ID and chain from target identifier (e.g. "1abc_A")
            parts = target.split("_")
            pdb_id = parts[0] if parts else target
            chain = parts[1] if len(parts) > 1 else ""

            tmscore = float(aln.get("tmscore", aln.get("tmScore", 0)))
            rmsd = float(aln.get("rmsd", 0))
            aligned_length = int(aln.get("alnLength", aln.get("aligned_length", 0)))

            if query_length == 0:
                query_length = int(aln.get("qLen", aln.get("query_length", 0)))

            structural_hits.append(FoldseekHit(
                pdb_id=pdb_id,
                chain=chain,
                tmscore=tmscore,
                rmsd=rmsd,
                aligned_length=aligned_length,
                description=aln.get("description", aln.get("taxName", "")),
            ))

    return FoldseekResults(
        query_length=query_length,
        database=params.database,
        mode=params.mode,
        structural_hits=structural_hits,
    )
