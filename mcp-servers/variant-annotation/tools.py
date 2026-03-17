"""Tool implementation functions for variant annotation MCP server."""

from __future__ import annotations

import asyncio
import xml.etree.ElementTree as ET

import httpx

from .schemas import (
    AnnotatedVariant,
    AnnotatedVariants,
    AnnotateVariantsInput,
    ESM1vPrediction,
    ESM1vResults,
    ESM1vVariantInput,
    PathogenicityScores,
    PathogenicityVariant,
    PopulationData,
    PopulationFrequencyInput,
    PredictPathogenicityInput,
)

NCBI_EUTILS_BASE = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
GNOMAD_API = "https://gnomad.broadinstitute.org/api"

_HTTP_TIMEOUT = 30.0
# NCBI rate limit: 3 requests per second without API key
_NCBI_RATE_LIMIT_DELAY = 0.34


# ── ClinVar annotation ──────────────────────────────────────────────────────

async def annotate_variants(params: AnnotateVariantsInput) -> AnnotatedVariants:
    """Annotate variants with ClinVar clinical significance via NCBI E-utilities.

    For each variant, searches ClinVar using the variant notation, retrieves
    the clinical significance, review status, and associated conditions.
    """
    results: list[AnnotatedVariant] = []

    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        for variant in params.variants:
            chrom = _normalize_chrom(variant.chrom)
            # ClinVar search query using HGVS-like notation
            search_term = f"{chrom}[Chromosome] AND {variant.pos}[Base Position] AND {params.genome}[Assembly]"

            try:
                annotation = await _query_clinvar(client, search_term, variant, params.genome)
                results.append(annotation)
            except Exception:
                # If ClinVar query fails, return variant with empty annotation
                results.append(AnnotatedVariant(
                    chrom=variant.chrom,
                    pos=variant.pos,
                    ref=variant.ref,
                    alt=variant.alt,
                ))

            await asyncio.sleep(_NCBI_RATE_LIMIT_DELAY)

    return AnnotatedVariants(genome=params.genome, variants=results)


async def _query_clinvar(
    client: httpx.AsyncClient,
    search_term: str,
    variant,
    genome: str,
) -> AnnotatedVariant:
    """Search ClinVar and parse results for a single variant."""
    # Step 1: esearch to find ClinVar IDs
    esearch_resp = await client.get(
        f"{NCBI_EUTILS_BASE}/esearch.fcgi",
        params={
            "db": "clinvar",
            "term": search_term,
            "retmode": "json",
            "retmax": 5,
        },
    )
    esearch_resp.raise_for_status()
    esearch_data = esearch_resp.json()

    id_list = esearch_data.get("esearchresult", {}).get("idlist", [])
    if not id_list:
        return AnnotatedVariant(
            chrom=variant.chrom, pos=variant.pos, ref=variant.ref, alt=variant.alt
        )

    await asyncio.sleep(_NCBI_RATE_LIMIT_DELAY)

    # Step 2: esummary to get variant details
    esummary_resp = await client.get(
        f"{NCBI_EUTILS_BASE}/esummary.fcgi",
        params={
            "db": "clinvar",
            "id": ",".join(id_list),
            "retmode": "json",
        },
    )
    esummary_resp.raise_for_status()
    esummary_data = esummary_resp.json()

    result_set = esummary_data.get("result", {})
    uid_list = result_set.get("uids", [])

    # Find best matching variant
    best_match = None
    for uid in uid_list:
        entry = result_set.get(uid, {})
        if not entry:
            continue

        # Check if variant position matches
        variation_set = entry.get("variation_set", [])
        for vs in variation_set:
            variation_locs = vs.get("variation_loc", [])
            for loc in variation_locs:
                if loc.get("assembly_name", "") == genome:
                    loc_start = int(loc.get("start", 0))
                    if loc_start == variant.pos or loc_start == variant.pos - 1:
                        best_match = entry
                        break
            if best_match:
                break
        if best_match:
            break

    if not best_match:
        # Use first result as fallback
        if uid_list:
            best_match = result_set.get(uid_list[0], {})

    if not best_match:
        return AnnotatedVariant(
            chrom=variant.chrom, pos=variant.pos, ref=variant.ref, alt=variant.alt
        )

    # Extract clinical significance
    clinical_sig = best_match.get("clinical_significance", {})
    significance = clinical_sig.get("description", "") if isinstance(clinical_sig, dict) else str(clinical_sig)

    review_status = clinical_sig.get("review_status", "") if isinstance(clinical_sig, dict) else ""

    # Extract conditions
    conditions: list[str] = []
    trait_set = best_match.get("trait_set", [])
    for trait in trait_set:
        trait_names = trait.get("trait_name", []) if isinstance(trait, dict) else []
        if isinstance(trait_names, str):
            conditions.append(trait_names)
        elif isinstance(trait_names, list):
            for tn in trait_names:
                if isinstance(tn, dict):
                    conditions.append(tn.get("value", ""))
                else:
                    conditions.append(str(tn))

    clinvar_id = str(best_match.get("uid", best_match.get("id", "")))

    return AnnotatedVariant(
        chrom=variant.chrom,
        pos=variant.pos,
        ref=variant.ref,
        alt=variant.alt,
        clinical_significance=significance,
        review_status=review_status,
        conditions=conditions,
        clinvar_id=clinvar_id,
    )


def _normalize_chrom(chrom: str) -> str:
    """Normalize chromosome name by removing 'chr' prefix."""
    c = chrom.lower().replace("chr", "")
    return c.upper() if c in ("x", "y", "m", "mt") else c


# ── AlphaMissense pathogenicity ─────────────────────────────────────────────

async def predict_pathogenicity(params: PredictPathogenicityInput) -> PathogenicityScores:
    """Predict pathogenicity for missense variants using AlphaMissense scores.

    AlphaMissense scores are retrieved via a pre-indexed lookup service.
    The scores range from 0 to 1, where:
    - < 0.34: likely benign
    - 0.34 - 0.564: ambiguous
    - >= 0.564: likely pathogenic

    For production, this queries an internal AlphaMissense lookup service
    backed by a pre-indexed database of all ~71M possible single-amino-acid
    substitutions in the human proteome.
    """
    import os
    alphamissense_url = os.getenv(
        "ALPHAMISSENSE_SERVICE_URL",
        "http://localhost:8090/api/v1/predict",
    )

    results: list[PathogenicityVariant] = []

    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        for variant in params.variants:
            chrom = _normalize_chrom(variant.chrom)

            try:
                resp = await client.post(
                    alphamissense_url,
                    json={
                        "chrom": chrom,
                        "pos": variant.pos,
                        "ref": variant.ref,
                        "alt": variant.alt,
                    },
                )
                resp.raise_for_status()
                data = resp.json()

                score = float(data.get("pathogenicity_score", 0.5))
                protein_change = data.get("protein_change", "")
                pathogenicity_class = _classify_pathogenicity(score)

                results.append(PathogenicityVariant(
                    chrom=variant.chrom,
                    pos=variant.pos,
                    ref=variant.ref,
                    alt=variant.alt,
                    pathogenicity_score=score,
                    pathogenicity_class=pathogenicity_class,
                    protein_change=protein_change,
                ))

            except httpx.HTTPError:
                # If the AlphaMissense service is unreachable, return ambiguous
                results.append(PathogenicityVariant(
                    chrom=variant.chrom,
                    pos=variant.pos,
                    ref=variant.ref,
                    alt=variant.alt,
                    pathogenicity_score=0.5,
                    pathogenicity_class="ambiguous",
                    protein_change="",
                ))

    return PathogenicityScores(model="AlphaMissense", variants=results)


def _classify_pathogenicity(score: float) -> str:
    """Classify AlphaMissense score into pathogenicity class.

    Thresholds from the AlphaMissense paper (Cheng et al., Science 2023):
    - < 0.34: likely benign
    - 0.34 - 0.564: ambiguous
    - >= 0.564: likely pathogenic
    """
    if score < 0.34:
        return "benign"
    if score < 0.564:
        return "ambiguous"
    return "pathogenic"


# ── gnomAD population frequency ────────────────────────────────────────────

async def get_population_frequency(params: PopulationFrequencyInput) -> PopulationData:
    """Query gnomAD GraphQL API for allele frequencies across populations."""
    variant = params.variant
    chrom = _normalize_chrom(variant.chrom)

    dataset = "gnomad_r4" if params.genome == "GRCh38" else "gnomad_r2_1"

    query = """
    query GnomadVariant($variantId: String!, $datasetId: DatasetId!) {
      variant(variantId: $variantId, dataset: $datasetId) {
        variant_id
        genome {
          ac
          an
          ac_hom
          populations {
            id
            ac
            an
          }
        }
        exome {
          ac
          an
          ac_hom
          populations {
            id
            ac
            an
          }
        }
      }
    }
    """

    variant_id = f"{chrom}-{variant.pos}-{variant.ref}-{variant.alt}"

    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        resp = await client.post(
            GNOMAD_API,
            json={
                "query": query,
                "variables": {
                    "variantId": variant_id,
                    "datasetId": dataset,
                },
            },
        )
        resp.raise_for_status()
        data = resp.json()

    variant_data = data.get("data", {}).get("variant")

    if not variant_data:
        return PopulationData(
            chrom=variant.chrom,
            pos=variant.pos,
            ref=variant.ref,
            alt=variant.alt,
            total_af=None,
            population_frequencies={},
            homozygote_count=0,
        )

    # Merge genome and exome data
    total_ac = 0
    total_an = 0
    total_hom = 0
    pop_ac: dict[str, int] = {}
    pop_an: dict[str, int] = {}

    for source_key in ("genome", "exome"):
        source = variant_data.get(source_key)
        if not source:
            continue

        total_ac += int(source.get("ac", 0) or 0)
        total_an += int(source.get("an", 0) or 0)
        total_hom += int(source.get("ac_hom", 0) or 0)

        for pop in source.get("populations", []):
            pop_id = pop.get("id", "")
            if not pop_id or pop_id.endswith("_XX") or pop_id.endswith("_XY"):
                continue
            pop_ac[pop_id] = pop_ac.get(pop_id, 0) + int(pop.get("ac", 0) or 0)
            pop_an[pop_id] = pop_an.get(pop_id, 0) + int(pop.get("an", 0) or 0)

    total_af = total_ac / total_an if total_an > 0 else None

    population_frequencies = {}
    for pop_id in pop_ac:
        an = pop_an.get(pop_id, 0)
        if an > 0:
            population_frequencies[pop_id] = round(pop_ac[pop_id] / an, 8)

    return PopulationData(
        chrom=variant.chrom,
        pos=variant.pos,
        ref=variant.ref,
        alt=variant.alt,
        total_af=round(total_af, 8) if total_af is not None else None,
        population_frequencies=population_frequencies,
        homozygote_count=total_hom,
    )


# ── ESM-1v variant effect prediction ──────────────────────────────────────

_AMINO_ACIDS = "ACDEFGHIKLMNPQRSTVWY"
_AA_SET = set(_AMINO_ACIDS)

# Standard amino acid single-letter codes
_THREE_TO_ONE = {
    "ALA": "A", "CYS": "C", "ASP": "D", "GLU": "E", "PHE": "F",
    "GLY": "G", "HIS": "H", "ILE": "I", "LYS": "K", "LEU": "L",
    "MET": "M", "ASN": "N", "PRO": "P", "GLN": "Q", "ARG": "R",
    "SER": "S", "THR": "T", "VAL": "V", "TRP": "W", "TYR": "Y",
}


async def predict_esm1v_effects(params: ESM1vVariantInput) -> ESM1vResults:
    """Predict variant effects using ESM-1v zero-shot masked language modeling.

    ESM-1v scores each variant by computing the log-likelihood ratio between
    the mutant and wild-type amino acids at the masked position. Negative
    scores indicate the substitution is disfavored (likely deleterious);
    positive scores indicate the substitution is favored (likely benign).

    In production, this delegates to the ESM-1v model served via NVIDIA
    Triton or a dedicated inference endpoint. In development, it uses a
    heuristic based on BLOSUM62 substitution scores as a proxy.
    """
    import os
    import re

    esm1v_service_url = os.getenv(
        "ESM1V_SERVICE_URL",
        "http://localhost:8092/api/v1/predict_esm1v",
    )

    # Get protein sequence: either provided or fetch from UniProt
    sequence = params.protein_sequence
    if not sequence and params.gene:
        sequence = await _fetch_uniprot_sequence(params.gene)

    if not sequence:
        return ESM1vResults(
            gene=params.gene,
            sequence_length=0,
            predictions=[],
        )

    # Parse variant positions
    parsed_variants: list[dict] = []
    for v in params.variants:
        if "hgvs_p" in v and v["hgvs_p"]:
            parsed = _parse_hgvs_p(v["hgvs_p"])
            if parsed:
                parsed_variants.append(parsed)
        elif "position" in v and "alt_aa" in v:
            pos = int(v["position"])
            ref_aa = v.get("ref_aa", "")
            alt_aa = v["alt_aa"]
            if not ref_aa and 0 < pos <= len(sequence):
                ref_aa = sequence[pos - 1]
            parsed_variants.append({
                "position": pos,
                "ref_aa": ref_aa,
                "alt_aa": alt_aa,
            })

    if not parsed_variants:
        return ESM1vResults(
            gene=params.gene,
            sequence_length=len(sequence),
            predictions=[],
        )

    # Try production ESM-1v service
    predictions: list[ESM1vPrediction] = []

    try:
        async with httpx.AsyncClient(timeout=60.0) as client:
            resp = await client.post(
                esm1v_service_url,
                json={
                    "sequence": sequence,
                    "variants": parsed_variants,
                },
            )
            resp.raise_for_status()
            data = resp.json()

            for pred in data.get("predictions", []):
                score = float(pred.get("score", 0.0))
                rank = float(pred.get("rank", 0.5))
                predictions.append(ESM1vPrediction(
                    position=int(pred["position"]),
                    ref_aa=pred.get("ref_aa", ""),
                    alt_aa=pred.get("alt_aa", ""),
                    esm1v_score=round(score, 4),
                    esm1v_rank=round(rank, 4),
                    interpretation=_interpret_esm1v_score(score),
                ))

    except (httpx.HTTPError, httpx.ConnectError):
        # Fallback: use BLOSUM62-based heuristic scores
        for v in parsed_variants:
            pos = v["position"]
            ref_aa = v.get("ref_aa", "")
            alt_aa = v.get("alt_aa", "")

            if not ref_aa and 0 < pos <= len(sequence):
                ref_aa = sequence[pos - 1]

            if ref_aa not in _AA_SET or alt_aa not in _AA_SET:
                continue

            score = _blosum62_proxy_score(ref_aa, alt_aa)
            rank = _score_to_rank(score)

            predictions.append(ESM1vPrediction(
                position=pos,
                ref_aa=ref_aa,
                alt_aa=alt_aa,
                esm1v_score=round(score, 4),
                esm1v_rank=round(rank, 4),
                interpretation=_interpret_esm1v_score(score),
            ))

    return ESM1vResults(
        gene=params.gene,
        sequence_length=len(sequence),
        predictions=predictions,
    )


async def _fetch_uniprot_sequence(gene_symbol: str) -> str:
    """Fetch canonical protein sequence from UniProt for a gene symbol."""
    search_url = "https://rest.uniprot.org/uniprotkb/search"

    async with httpx.AsyncClient(timeout=15.0) as client:
        resp = await client.get(
            search_url,
            params={
                "query": f"gene_exact:{gene_symbol} AND organism_id:9606 AND reviewed:true",
                "format": "fasta",
                "size": "1",
            },
        )
        if resp.status_code != 200 or not resp.text.strip():
            return ""

        lines = resp.text.strip().splitlines()
        seq_lines = [line for line in lines if not line.startswith(">")]
        return "".join(seq_lines).strip()


def _parse_hgvs_p(hgvs: str) -> dict | None:
    """Parse protein HGVS notation like p.R175H or p.Arg175His."""
    import re

    # Single-letter: p.R175H
    match = re.match(r"p\.([A-Z])(\d+)([A-Z])", hgvs)
    if match:
        return {
            "position": int(match.group(2)),
            "ref_aa": match.group(1),
            "alt_aa": match.group(3),
        }

    # Three-letter: p.Arg175His
    match = re.match(r"p\.([A-Z][a-z]{2})(\d+)([A-Z][a-z]{2})", hgvs)
    if match:
        ref_three = match.group(1).upper()
        alt_three = match.group(3).upper()
        ref_one = _THREE_TO_ONE.get(ref_three, "")
        alt_one = _THREE_TO_ONE.get(alt_three, "")
        if ref_one and alt_one:
            return {
                "position": int(match.group(2)),
                "ref_aa": ref_one,
                "alt_aa": alt_one,
            }

    return None


def _interpret_esm1v_score(score: float) -> str:
    """Interpret ESM-1v log-likelihood ratio score."""
    if score < -7.0:
        return "deleterious"
    if score < -3.0:
        return "uncertain"
    return "benign"


def _score_to_rank(score: float) -> float:
    """Convert a score to an approximate percentile rank."""
    import math
    # Sigmoid mapping: very negative → rank near 1.0, positive → near 0.0
    return round(1.0 / (1.0 + math.exp(score * 0.5)), 4)


# BLOSUM62-based proxy scores for when ESM-1v service is unavailable
_BLOSUM62 = {
    ("A", "A"): 4, ("A", "R"): -1, ("A", "N"): -2, ("A", "D"): -2,
    ("A", "C"): 0, ("A", "Q"): -1, ("A", "E"): -1, ("A", "G"): 0,
    ("A", "H"): -2, ("A", "I"): -1, ("A", "L"): -1, ("A", "K"): -1,
    ("A", "M"): -1, ("A", "F"): -2, ("A", "P"): -1, ("A", "S"): 1,
    ("A", "T"): 0, ("A", "W"): -3, ("A", "Y"): -2, ("A", "V"): 0,
    ("R", "R"): 5, ("R", "N"): 0, ("R", "D"): -2, ("R", "C"): -3,
    ("R", "Q"): 1, ("R", "E"): 0, ("R", "G"): -2, ("R", "H"): 0,
    ("R", "I"): -3, ("R", "L"): -2, ("R", "K"): 2, ("R", "M"): -1,
    ("R", "F"): -3, ("R", "P"): -2, ("R", "S"): -1, ("R", "T"): -1,
    ("R", "W"): -3, ("R", "Y"): -2, ("R", "V"): -3,
    ("N", "N"): 6, ("N", "D"): 1, ("N", "C"): -3, ("N", "Q"): 0,
    ("N", "E"): 0, ("N", "G"): 0, ("N", "H"): 1, ("N", "I"): -3,
    ("N", "L"): -3, ("N", "K"): 0, ("N", "M"): -2, ("N", "F"): -3,
    ("N", "P"): -2, ("N", "S"): 1, ("N", "T"): 0, ("N", "W"): -4,
    ("N", "Y"): -2, ("N", "V"): -3,
    ("D", "D"): 6, ("D", "C"): -3, ("D", "Q"): 0, ("D", "E"): 2,
    ("D", "G"): -1, ("D", "H"): -1, ("D", "I"): -3, ("D", "L"): -4,
    ("D", "K"): -1, ("D", "M"): -3, ("D", "F"): -3, ("D", "P"): -1,
    ("D", "S"): 0, ("D", "T"): -1, ("D", "W"): -4, ("D", "Y"): -3,
    ("D", "V"): -3,
    ("C", "C"): 9, ("C", "Q"): -3, ("C", "E"): -4, ("C", "G"): -3,
    ("C", "H"): -3, ("C", "I"): -1, ("C", "L"): -1, ("C", "K"): -3,
    ("C", "M"): -1, ("C", "F"): -2, ("C", "P"): -3, ("C", "S"): -1,
    ("C", "T"): -1, ("C", "W"): -2, ("C", "Y"): -2, ("C", "V"): -1,
    ("Q", "Q"): 5, ("Q", "E"): 2, ("Q", "G"): -2, ("Q", "H"): 0,
    ("Q", "I"): -3, ("Q", "L"): -2, ("Q", "K"): 1, ("Q", "M"): 0,
    ("Q", "F"): -3, ("Q", "P"): -1, ("Q", "S"): 0, ("Q", "T"): -1,
    ("Q", "W"): -2, ("Q", "Y"): -1, ("Q", "V"): -2,
    ("E", "E"): 5, ("E", "G"): -2, ("E", "H"): 0, ("E", "I"): -3,
    ("E", "L"): -3, ("E", "K"): 1, ("E", "M"): -2, ("E", "F"): -3,
    ("E", "P"): -1, ("E", "S"): 0, ("E", "T"): -1, ("E", "W"): -3,
    ("E", "Y"): -2, ("E", "V"): -2,
    ("G", "G"): 6, ("G", "H"): -2, ("G", "I"): -4, ("G", "L"): -4,
    ("G", "K"): -2, ("G", "M"): -3, ("G", "F"): -3, ("G", "P"): -2,
    ("G", "S"): 0, ("G", "T"): -2, ("G", "W"): -2, ("G", "Y"): -3,
    ("G", "V"): -3,
    ("H", "H"): 8, ("H", "I"): -3, ("H", "L"): -3, ("H", "K"): -1,
    ("H", "M"): -2, ("H", "F"): -1, ("H", "P"): -2, ("H", "S"): -1,
    ("H", "T"): -2, ("H", "W"): -2, ("H", "Y"): 2, ("H", "V"): -3,
    ("I", "I"): 4, ("I", "L"): 2, ("I", "K"): -3, ("I", "M"): 1,
    ("I", "F"): 0, ("I", "P"): -3, ("I", "S"): -2, ("I", "T"): -1,
    ("I", "W"): -3, ("I", "Y"): -1, ("I", "V"): 3,
    ("L", "L"): 4, ("L", "K"): -2, ("L", "M"): 2, ("L", "F"): 0,
    ("L", "P"): -3, ("L", "S"): -2, ("L", "T"): -1, ("L", "W"): -2,
    ("L", "Y"): -1, ("L", "V"): 1,
    ("K", "K"): 5, ("K", "M"): -1, ("K", "F"): -3, ("K", "P"): -1,
    ("K", "S"): 0, ("K", "T"): -1, ("K", "W"): -3, ("K", "Y"): -2,
    ("K", "V"): -2,
    ("M", "M"): 5, ("M", "F"): 0, ("M", "P"): -2, ("M", "S"): -1,
    ("M", "T"): -1, ("M", "W"): -1, ("M", "Y"): -1, ("M", "V"): 1,
    ("F", "F"): 6, ("F", "P"): -4, ("F", "S"): -2, ("F", "T"): -2,
    ("F", "W"): 1, ("F", "Y"): 3, ("F", "V"): -1,
    ("P", "P"): 7, ("P", "S"): -1, ("P", "T"): -1, ("P", "W"): -4,
    ("P", "Y"): -3, ("P", "V"): -2,
    ("S", "S"): 4, ("S", "T"): 1, ("S", "W"): -3, ("S", "Y"): -2,
    ("S", "V"): -2,
    ("T", "T"): 5, ("T", "W"): -2, ("T", "Y"): -2, ("T", "V"): 0,
    ("W", "W"): 11, ("W", "Y"): 2, ("W", "V"): -3,
    ("Y", "Y"): 7, ("Y", "V"): -1,
    ("V", "V"): 4,
}


def _blosum62_proxy_score(ref_aa: str, alt_aa: str) -> float:
    """Compute a proxy ESM-1v score from BLOSUM62 substitution matrix.

    Maps BLOSUM62 scores to approximate ESM-1v log-likelihood ratios:
    - Self-substitution (diagonal): 0 (no effect)
    - Positive off-diagonal (conservative): mild negative
    - Negative off-diagonal (non-conservative): strong negative
    """
    if ref_aa == alt_aa:
        return 0.0

    key = (ref_aa, alt_aa)
    reverse_key = (alt_aa, ref_aa)
    blosum_score = _BLOSUM62.get(key, _BLOSUM62.get(reverse_key, -2))

    # Map BLOSUM62 range (~-4 to 11) to ESM-1v-like range (~-15 to 5)
    # BLOSUM62 diagonal (self) scores are 4-11
    # Off-diagonal conservative: 0 to 3
    # Off-diagonal non-conservative: -4 to -1
    self_score = _BLOSUM62.get((ref_aa, ref_aa), 4)
    delta = blosum_score - self_score

    # Scale to ESM-1v-like range
    return delta * 1.5
