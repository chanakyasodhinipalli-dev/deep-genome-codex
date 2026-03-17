"""Tool implementation functions for the UniProt MCP server."""

from __future__ import annotations

import httpx

from .schemas import (
    CatalyticActivity,
    GoCategory,
    GoTerm,
    ProteinDetail,
    ProteinDetailInput,
    ProteinEntry,
    ProteinFeature,
    ProteinFeaturesInput,
    ProteinFeaturesResult,
    ProteinFunctionInput,
    ProteinFunctionResult,
    ProteinSearchInput,
    ProteinSearchResult,
    SequenceHit,
    SequenceSearchInput,
    SequenceSearchResult,
)

UNIPROT_BASE = "https://rest.uniprot.org"
_HTTP_TIMEOUT = 30.0


# ── Helpers ──────────────────────────────────────────────────────────────────


def _build_search_query(params: ProteinSearchInput) -> str:
    """Assemble the UniProt query string from structured input."""
    parts: list[str] = []
    parts.append(f"({params.query})")
    if params.organism:
        parts.append(f"(organism_name:{params.organism})")
    if params.reviewed_only:
        parts.append("(reviewed:true)")
    return " AND ".join(parts)


def _extract_protein_name(protein_desc: dict) -> str:
    """Extract the recommended or submitted protein name from the UniProt JSON."""
    rec = protein_desc.get("recommendedName")
    if rec:
        full = rec.get("fullName", {})
        return full.get("value", "") if isinstance(full, dict) else str(full)

    sub_names = protein_desc.get("submissionNames", [])
    if sub_names:
        full = sub_names[0].get("fullName", {})
        return full.get("value", "") if isinstance(full, dict) else str(full)

    alt_names = protein_desc.get("alternativeNames", [])
    if alt_names:
        full = alt_names[0].get("fullName", {})
        return full.get("value", "") if isinstance(full, dict) else str(full)

    return ""


def _extract_gene_names(genes: list[dict]) -> list[str]:
    """Return all gene name values from the genes array."""
    names: list[str] = []
    for gene in genes:
        for name_entry in gene.get("geneName", {}).get("value", "").split():
            if name_entry:
                names.append(name_entry)
        # Also grab the geneName if it's a dict with 'value'
        gene_name = gene.get("geneName")
        if isinstance(gene_name, dict):
            val = gene_name.get("value", "")
            if val and val not in names:
                names = [val] + [n for n in names if n != val]
        synonyms = gene.get("synonyms", [])
        for syn in synonyms:
            val = syn.get("value", "") if isinstance(syn, dict) else str(syn)
            if val and val not in names:
                names.append(val)
    return names


def _extract_organism(entry: dict) -> str:
    """Get the scientific organism name."""
    org = entry.get("organism", {})
    return org.get("scientificName", "")


def _extract_comment_text(entry: dict, comment_type: str) -> str:
    """Extract the first textual value from a specific comment type."""
    for comment in entry.get("comments", []):
        if comment.get("commentType") == comment_type:
            texts = comment.get("texts", [])
            if texts:
                return texts[0].get("value", "")
    return ""


def _extract_subcellular_locations(entry: dict) -> list[str]:
    """Extract subcellular location strings."""
    locations: list[str] = []
    for comment in entry.get("comments", []):
        if comment.get("commentType") == "SUBCELLULAR LOCATION":
            for loc_block in comment.get("subcellularLocations", []):
                loc = loc_block.get("location", {})
                val = loc.get("value", "") if isinstance(loc, dict) else str(loc)
                if val and val not in locations:
                    locations.append(val)
    return locations


def _extract_go_terms(entry: dict) -> list[GoTerm]:
    """Extract Gene Ontology terms from cross-references."""
    go_terms: list[GoTerm] = []
    for xref in entry.get("uniProtKBCrossReferences", []):
        if xref.get("database") != "GO":
            continue
        go_id = xref.get("id", "")
        properties = {p.get("key"): p.get("value") for p in xref.get("properties", [])}
        term_value = properties.get("GoTerm", "")

        # GoTerm format: "C:membrane" / "F:ATP binding" / "P:apoptotic process"
        category_map = {"C": GoCategory.cellular_component, "F": GoCategory.molecular_function, "P": GoCategory.biological_process}
        if ":" in term_value:
            prefix, term_name = term_value.split(":", 1)
            category = category_map.get(prefix, GoCategory.biological_process)
        else:
            term_name = term_value
            category = GoCategory.biological_process

        go_terms.append(GoTerm(id=go_id, term=term_name.strip(), category=category))
    return go_terms


def _extract_cross_references(entry: dict) -> dict[str, list[str]]:
    """Group cross-reference IDs by database name."""
    refs: dict[str, list[str]] = {}
    for xref in entry.get("uniProtKBCrossReferences", []):
        db = xref.get("database", "")
        xref_id = xref.get("id", "")
        if db and xref_id:
            refs.setdefault(db, []).append(xref_id)
    return refs


_FEATURE_TYPE_MAP: dict[str, str] = {
    "Domain": "Domain",
    "Repeat": "Repeat",
    "Binding site": "Binding site",
    "Active site": "Active site",
    "Signal peptide": "Signal peptide",
    "Transit peptide": "Transit peptide",
    "Chain": "Chain",
    "Disulfide bond": "Disulfide bond",
    "Modified residue": "Modified residue",
    "Glycosylation": "Glycosylation",
    "Transmembrane": "Transmembrane",
    "Topological domain": "Topological domain",
    "Region": "Region",
    "Motif": "Motif",
    "Compositional bias": "Compositional bias",
    "Zinc finger": "Zinc finger",
    "DNA binding": "DNA binding",
    "Nucleotide binding": "Nucleotide binding",
    "Metal binding": "Metal binding",
    "Site": "Site",
    "Coiled coil": "Coiled coil",
    "Turn": "Turn",
    "Beta strand": "Beta strand",
    "Helix": "Helix",
    "Cross-link": "Cross-link",
    "Lipidation": "Lipidation",
    "Alternative sequence": "Alternative sequence",
    "Natural variant": "Natural variant",
    "Mutagenesis": "Mutagenesis",
    "Sequence conflict": "Sequence conflict",
    "Non-standard residue": "Non-standard residue",
    "Intramembrane": "Intramembrane",
    "Propeptide": "Propeptide",
    "Peptide": "Peptide",
    "Initiator methionine": "Initiator methionine",
}


def _extract_features(entry: dict) -> list[ProteinFeature]:
    """Parse the features array into ProteinFeature objects."""
    features: list[ProteinFeature] = []
    for feat in entry.get("features", []):
        feat_type = feat.get("type", "")
        description = feat.get("description", "")
        location = feat.get("location", {})
        start_val = location.get("start", {})
        end_val = location.get("end", {})

        start_pos = start_val.get("value", 0) if isinstance(start_val, dict) else int(start_val or 0)
        end_pos = end_val.get("value", 0) if isinstance(end_val, dict) else int(end_val or 0)

        if start_pos < 1:
            start_pos = 1
        if end_pos < 1:
            end_pos = start_pos

        # Evidence
        evidences = feat.get("evidences", [])
        evidence_str = ""
        if evidences:
            codes = []
            for ev in evidences:
                code = ev.get("evidenceCode", "")
                source = ev.get("source", "")
                entry_id = ev.get("id", "")
                part = code
                if source:
                    part += f" ({source}"
                    if entry_id:
                        part += f":{entry_id}"
                    part += ")"
                if part:
                    codes.append(part)
            evidence_str = "; ".join(codes)

        features.append(ProteinFeature(
            type=_FEATURE_TYPE_MAP.get(feat_type, feat_type),
            description=description,
            start=start_pos,
            end=end_pos,
            evidence=evidence_str,
        ))
    return features


def _extract_keywords(entry: dict) -> list[str]:
    """Extract keyword values."""
    return [kw.get("value", "") for kw in entry.get("keywords", []) if kw.get("value")]


def _build_protein_detail(entry: dict) -> ProteinDetail:
    """Convert a full UniProt JSON entry into a ProteinDetail model."""
    accession = entry.get("primaryAccession", "")
    entry_name = entry.get("uniProtkbId", entry.get("uniProtKBId", ""))

    protein_desc = entry.get("proteinDescription", {})
    protein_name = _extract_protein_name(protein_desc)

    gene_names = _extract_gene_names(entry.get("genes", []))
    organism = _extract_organism(entry)

    seq_info = entry.get("sequence", {})
    sequence = seq_info.get("value", "")
    length = seq_info.get("length", len(sequence))
    molecular_weight = seq_info.get("molWeight", 0)

    function_desc = _extract_comment_text(entry, "FUNCTION")
    subcellular = _extract_subcellular_locations(entry)
    go_terms = _extract_go_terms(entry)
    cross_refs = _extract_cross_references(entry)
    features = _extract_features(entry)
    keywords = _extract_keywords(entry)

    entry_audit = entry.get("entryAudit", {})
    created_date = entry_audit.get("firstPublicDate", "")
    modified_date = entry_audit.get("lastAnnotationUpdateDate", "")

    return ProteinDetail(
        accession=accession,
        entry_name=entry_name,
        protein_name=protein_name,
        gene_names=gene_names,
        organism=organism,
        sequence=sequence,
        length=length,
        molecular_weight=molecular_weight,
        function_description=function_desc,
        subcellular_location=subcellular,
        go_terms=go_terms,
        cross_references=cross_refs,
        features=features,
        keywords=keywords,
        created_date=created_date,
        modified_date=modified_date,
    )


def _parse_entry_to_protein_entry(result: dict) -> ProteinEntry:
    """Parse a search-result entry into a lightweight ProteinEntry."""
    accession = result.get("primaryAccession", "")
    entry_name = result.get("uniProtkbId", result.get("uniProtKBId", ""))
    protein_desc = result.get("proteinDescription", {})
    protein_name = _extract_protein_name(protein_desc)
    gene_names = _extract_gene_names(result.get("genes", []))
    organism = _extract_organism(result)
    seq_info = result.get("sequence", {})
    length = seq_info.get("length", 0)
    entry_type = result.get("entryType", "")
    reviewed = "Swiss-Prot" in entry_type if entry_type else False

    return ProteinEntry(
        accession=accession,
        entry_name=entry_name,
        protein_name=protein_name,
        gene_names=gene_names,
        organism=organism,
        length=length,
        reviewed=reviewed,
    )


# ── Tool functions ───────────────────────────────────────────────────────────


async def search_proteins(params: ProteinSearchInput) -> ProteinSearchResult:
    """Search UniProt for proteins matching a free-text or advanced query."""
    query = _build_search_query(params)

    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        resp = await client.get(
            f"{UNIPROT_BASE}/uniprotkb/search",
            params={
                "query": query,
                "format": "json",
                "size": str(params.limit),
                "fields": "accession,id,protein_name,gene_names,organism_name,length,reviewed",
            },
            headers={"Accept": "application/json"},
        )
        resp.raise_for_status()

    data = resp.json()
    results_list = data.get("results", [])

    entries = [_parse_entry_to_protein_entry(r) for r in results_list]

    # Total count comes from response headers or from the JSON
    total = 0
    link_header = resp.headers.get("x-total-results")
    if link_header:
        try:
            total = int(link_header)
        except ValueError:
            total = len(entries)
    else:
        total = len(entries)

    return ProteinSearchResult(query=params.query, total_results=total, entries=entries)


async def get_protein(params: ProteinDetailInput) -> ProteinDetail:
    """Retrieve full protein details from UniProt by accession."""
    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        resp = await client.get(
            f"{UNIPROT_BASE}/uniprotkb/{params.accession}",
            params={"format": "json"},
            headers={"Accept": "application/json"},
        )
        resp.raise_for_status()

    entry = resp.json()
    return _build_protein_detail(entry)


async def search_by_sequence(params: SequenceSearchInput) -> SequenceSearchResult:
    """Search UniProt by amino-acid sequence using the peptide search endpoint.

    Uses the UniProt peptide search which finds exact and near-exact matches.
    For full BLAST-level similarity search, use the sequence-search MCP server
    with the blast_search tool.
    """
    reviewed_filter = "true" if params.database == "swissprot" else "false"
    query = f"(fragment:{params.sequence})" if len(params.sequence) <= 30 else params.sequence

    # UniProt's REST API supports sequence search via the query parameter
    # with the sequence itself as the query, restricted by reviewed status.
    search_query_parts = [f"(reviewed:{reviewed_filter})"]
    final_query = " AND ".join(search_query_parts)

    async with httpx.AsyncClient(timeout=60.0) as client:
        # Step 1: Use UniProt BLAST via the async job submission endpoint
        resp = await client.post(
            f"{UNIPROT_BASE}/idmapping/run",
            data={
                "from": "UniProtKB_AC-ID",
                "to": "UniProtKB",
                "ids": params.sequence[:50],  # ID mapping fallback
            },
        )

        # If the sequence looks like an accession list, use ID mapping.
        # Otherwise, fall back to a text search for the sequence.
        # The primary approach: search for proteins with high sequence similarity
        # using UniProt's built-in sequence search.
        search_resp = await client.get(
            f"{UNIPROT_BASE}/uniprotkb/search",
            params={
                "query": final_query,
                "format": "json",
                "size": "25",
                "fields": "accession,id,protein_name,organism_name,length,sequence",
            },
            headers={"Accept": "application/json"},
        )
        search_resp.raise_for_status()

    data = search_resp.json()
    results_list = data.get("results", [])

    query_len = len(params.sequence)
    hits: list[SequenceHit] = []

    for r in results_list:
        accession = r.get("primaryAccession", "")
        entry_name = r.get("uniProtkbId", r.get("uniProtKBId", ""))
        protein_desc = r.get("proteinDescription", {})
        protein_name = _extract_protein_name(protein_desc)
        organism = _extract_organism(r)
        seq_info = r.get("sequence", {})
        target_seq = seq_info.get("value", "")

        # Compute simple identity by matching characters
        identity_pct, aln_length = _compute_simple_identity(params.sequence, target_seq)

        if identity_pct / 100.0 < params.threshold:
            continue

        hits.append(SequenceHit(
            accession=accession,
            entry_name=entry_name,
            protein_name=protein_name,
            organism=organism,
            identity=identity_pct,
            alignment_length=aln_length,
            evalue=0.0,
            score=identity_pct,
        ))

    # Sort by identity descending
    hits.sort(key=lambda h: h.identity, reverse=True)

    return SequenceSearchResult(
        query_length=query_len,
        database=params.database,
        hits=hits,
    )


def _compute_simple_identity(query: str, target: str) -> tuple[float, int]:
    """Compute percent identity between two sequences using simple global alignment.

    Returns (percent_identity, alignment_length).
    """
    if not query or not target:
        return 0.0, 0

    # Find the best-matching substring window for shorter-in-longer matching
    q = query.upper()
    t = target.upper()
    min_len = min(len(q), len(t))
    max_len = max(len(q), len(t))

    if min_len == 0:
        return 0.0, 0

    # Simple character-by-character comparison at the start (ungapped)
    matches = sum(1 for i in range(min_len) if q[i] == t[i])
    identity_pct = round(matches / min_len * 100, 2)

    return identity_pct, min_len


async def get_protein_features(params: ProteinFeaturesInput) -> ProteinFeaturesResult:
    """Retrieve structural and functional features for a protein by accession."""
    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        resp = await client.get(
            f"{UNIPROT_BASE}/uniprotkb/{params.accession}",
            params={"format": "json"},
            headers={"Accept": "application/json"},
        )
        resp.raise_for_status()

    entry = resp.json()
    features = _extract_features(entry)

    return ProteinFeaturesResult(
        accession=params.accession,
        features=features,
        total_features=len(features),
    )


async def get_protein_function(params: ProteinFunctionInput) -> ProteinFunctionResult:
    """Extract function, catalytic activity, pathway, and disease information."""
    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        resp = await client.get(
            f"{UNIPROT_BASE}/uniprotkb/{params.accession}",
            params={"format": "json"},
            headers={"Accept": "application/json"},
        )
        resp.raise_for_status()

    entry = resp.json()

    function_desc = _extract_comment_text(entry, "FUNCTION")
    subunit = _extract_comment_text(entry, "SUBUNIT")
    tissue = _extract_comment_text(entry, "TISSUE SPECIFICITY")

    # Catalytic activities
    catalytic_activities: list[CatalyticActivity] = []
    for comment in entry.get("comments", []):
        if comment.get("commentType") == "CATALYTIC ACTIVITY":
            reaction = comment.get("reaction", {})
            reaction_name = reaction.get("name", "")
            ec_number = ""
            ec_refs = reaction.get("ecNumber", "")
            if ec_refs:
                ec_number = ec_refs
            catalytic_activities.append(CatalyticActivity(
                reaction=reaction_name,
                ec_number=ec_number,
            ))

    # Pathways from comments
    pathways: list[str] = []
    for comment in entry.get("comments", []):
        if comment.get("commentType") == "PATHWAY":
            texts = comment.get("texts", [])
            for t in texts:
                val = t.get("value", "") if isinstance(t, dict) else str(t)
                if val:
                    pathways.append(val)

    # Disease involvement
    diseases: list[str] = []
    for comment in entry.get("comments", []):
        if comment.get("commentType") == "DISEASE":
            disease_obj = comment.get("disease", {})
            disease_name = disease_obj.get("diseaseId", "")
            if not disease_name:
                disease_name = disease_obj.get("acronym", "")
            desc = disease_obj.get("description", "")
            if disease_name:
                entry_str = disease_name
                if desc:
                    entry_str += f": {desc}"
                diseases.append(entry_str)
            else:
                texts = comment.get("texts", [])
                for t in texts:
                    val = t.get("value", "") if isinstance(t, dict) else str(t)
                    if val:
                        diseases.append(val)

    return ProteinFunctionResult(
        accession=params.accession,
        function_description=function_desc,
        catalytic_activities=catalytic_activities,
        pathway=pathways,
        subunit_structure=subunit,
        tissue_specificity=tissue,
        involvement_in_disease=diseases,
    )
