"""Tool implementation functions for pathway lookup MCP server."""

from __future__ import annotations

import math

import httpx

from .schemas import (
    DrugEntry,
    DrugTargetInfo,
    DrugTargetInput,
    InteractionEdge,
    InteractionInput,
    InteractionNetwork,
    InteractionNode,
    PathwayEntry,
    PathwayEnrichment,
    PathwayInput,
)

KEGG_BASE = "https://rest.kegg.jp"
STRING_BASE = "https://string-db.org/api"
OPEN_TARGETS_GQL = "https://api.platform.opentargets.org/api/v4/graphql"

_HTTP_TIMEOUT = 30.0


# ── KEGG pathway enrichment ─────────────────────────────────────────────────

async def get_pathways(params: PathwayInput) -> PathwayEnrichment:
    """Query KEGG REST API for pathway enrichment of a gene list.

    Steps:
    1. Convert gene symbols to KEGG gene IDs via /conv/{org}/
    2. For each gene, get its pathways via /link/pathway/{gene_id}
    3. Get all pathway gene counts via /link/pathway/{org}
    4. Compute Fisher's exact test p-values for enrichment
    """
    org = params.organism
    gene_symbols_upper = [g.upper() for g in params.gene_list]

    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        # Step 1: Map gene symbols to KEGG IDs
        kegg_ids = await _symbols_to_kegg_ids(client, gene_symbols_upper, org)

        if not kegg_ids:
            return PathwayEnrichment(
                organism=org, query_genes=params.gene_list, pathways=[]
            )

        # Step 2: Get pathways for each gene
        gene_pathway_map: dict[str, set[str]] = {}
        pathway_gene_map: dict[str, set[str]] = {}

        for symbol, kegg_id in kegg_ids.items():
            resp = await client.get(f"{KEGG_BASE}/link/pathway/{kegg_id}")
            if resp.status_code != 200:
                continue
            for line in resp.text.strip().splitlines():
                parts = line.split("\t")
                if len(parts) == 2:
                    pathway_id = parts[1].strip()
                    if pathway_id.startswith(f"path:{org}"):
                        gene_pathway_map.setdefault(symbol, set()).add(pathway_id)
                        pathway_gene_map.setdefault(pathway_id, set()).add(symbol)

        if not pathway_gene_map:
            return PathwayEnrichment(
                organism=org, query_genes=params.gene_list, pathways=[]
            )

        # Step 3: Get pathway sizes (how many genes per pathway in genome)
        pathway_sizes = await _get_pathway_sizes(client, org, set(pathway_gene_map.keys()))

        # Step 4: Get total number of genes in organism
        total_genes_in_org = await _get_organism_gene_count(client, org)

        # Step 5: Compute enrichment p-values using Fisher's exact test (one-tailed)
        n_query = len(kegg_ids)
        pathways: list[PathwayEntry] = []

        for pathway_id, genes in pathway_gene_map.items():
            pathway_size = pathway_sizes.get(pathway_id, 100)
            k = len(genes)  # hits in query
            pvalue = _hypergeometric_pvalue(
                k=k,
                n=n_query,
                K=pathway_size,
                N=total_genes_in_org,
            )

            # Get pathway name
            pathway_name = await _get_pathway_name(client, pathway_id)

            pathways.append(PathwayEntry(
                id=pathway_id.replace("path:", ""),
                name=pathway_name,
                pvalue=pvalue,
                genes_found=sorted(genes),
                total_genes=pathway_size,
                organism=org,
            ))

        pathways.sort(key=lambda p: p.pvalue)

    return PathwayEnrichment(
        organism=org,
        query_genes=params.gene_list,
        pathways=pathways,
    )


async def _symbols_to_kegg_ids(
    client: httpx.AsyncClient, symbols: list[str], org: str
) -> dict[str, str]:
    """Convert gene symbols to KEGG gene identifiers."""
    resp = await client.get(f"{KEGG_BASE}/find/{org}/{'+'.join(symbols)}")
    if resp.status_code != 200:
        return {}

    result: dict[str, str] = {}
    for line in resp.text.strip().splitlines():
        parts = line.split("\t")
        if len(parts) < 2:
            continue
        kegg_id = parts[0].strip()
        desc = parts[1].upper()
        for sym in symbols:
            if sym in desc and sym not in result:
                result[sym] = kegg_id
                break

    return result


async def _get_pathway_sizes(
    client: httpx.AsyncClient, org: str, pathway_ids: set[str]
) -> dict[str, int]:
    """Get the number of genes in each pathway."""
    sizes: dict[str, int] = {}
    for pid in pathway_ids:
        resp = await client.get(f"{KEGG_BASE}/link/{org}/{pid.replace('path:', '')}")
        if resp.status_code == 200 and resp.text.strip():
            sizes[pid] = len(resp.text.strip().splitlines())
        else:
            sizes[pid] = 100  # default fallback
    return sizes


async def _get_organism_gene_count(client: httpx.AsyncClient, org: str) -> int:
    """Get approximate total gene count for an organism from KEGG."""
    resp = await client.get(f"{KEGG_BASE}/info/{org}")
    if resp.status_code == 200:
        for line in resp.text.splitlines():
            if "gene" in line.lower():
                parts = line.split()
                for part in parts:
                    try:
                        count = int(part.replace(",", ""))
                        if count > 1000:
                            return count
                    except ValueError:
                        continue
    # Fallback for common organisms
    defaults = {"hsa": 23000, "mmu": 22000, "rno": 22000, "dme": 14000, "sce": 6000}
    return defaults.get(org, 20000)


async def _get_pathway_name(client: httpx.AsyncClient, pathway_id: str) -> str:
    """Get the human-readable name of a KEGG pathway."""
    clean_id = pathway_id.replace("path:", "")
    resp = await client.get(f"{KEGG_BASE}/get/{clean_id}")
    if resp.status_code == 200:
        for line in resp.text.splitlines():
            if line.startswith("NAME"):
                name = line[len("NAME"):].strip()
                # Remove trailing "- Homo sapiens (human)" etc.
                if " - " in name:
                    name = name.split(" - ")[0].strip()
                return name
    return clean_id


def _hypergeometric_pvalue(k: int, n: int, K: int, N: int) -> float:
    """Compute upper-tail hypergeometric p-value (Fisher's exact test).

    k = number of successes in sample (genes found in pathway from query)
    n = sample size (number of query genes mapped)
    K = number of successes in population (pathway size)
    N = population size (total genes in organism)

    P(X >= k) using the hypergeometric distribution.
    """
    if k <= 0 or n <= 0 or K <= 0 or N <= 0:
        return 1.0
    if k > min(n, K):
        return 0.0

    pvalue = 0.0
    for i in range(k, min(n, K) + 1):
        pvalue += _hypergeometric_pmf(i, n, K, N)
    return min(pvalue, 1.0)


def _hypergeometric_pmf(k: int, n: int, K: int, N: int) -> float:
    """Probability mass function of the hypergeometric distribution.

    Uses log-space to avoid overflow with large factorials.
    """
    try:
        log_pmf = (
            _log_comb(K, k)
            + _log_comb(N - K, n - k)
            - _log_comb(N, n)
        )
        return math.exp(log_pmf)
    except (ValueError, OverflowError):
        return 0.0


def _log_comb(n: int, k: int) -> float:
    """Log of binomial coefficient C(n, k) using lgamma."""
    if k < 0 or k > n:
        return float("-inf")
    if k == 0 or k == n:
        return 0.0
    return math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)


# ── STRING interactions ─────────────────────────────────────────────────────

async def get_interactions(params: InteractionInput) -> InteractionNetwork:
    """Query STRING API for protein-protein interactions."""
    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        # Get interaction partners
        resp = await client.get(
            f"{STRING_BASE}/json/interaction_partners",
            params={
                "identifiers": params.protein,
                "species": params.organism,
                "required_score": int(params.confidence * 1000),
                "limit": 50,
            },
        )
        resp.raise_for_status()
        interactions = resp.json()

        nodes_map: dict[str, InteractionNode] = {}
        edges: list[InteractionEdge] = []

        # Add query protein as first node
        nodes_map[params.protein] = InteractionNode(
            id=params.protein, name=params.protein, annotation="query"
        )

        for interaction in interactions:
            source = interaction.get("preferredName_A", interaction.get("stringId_A", ""))
            target = interaction.get("preferredName_B", interaction.get("stringId_B", ""))
            score = float(interaction.get("score", 0)) / 1000.0

            if score < params.confidence:
                continue

            if source not in nodes_map:
                nodes_map[source] = InteractionNode(
                    id=source, name=source, annotation=interaction.get("annotation_A", "")
                )
            if target not in nodes_map:
                nodes_map[target] = InteractionNode(
                    id=target, name=target, annotation=interaction.get("annotation_B", "")
                )

            # Determine interaction type from STRING evidence scores
            interaction_type = _determine_interaction_type(interaction)

            edges.append(InteractionEdge(
                source=source,
                target=target,
                score=round(score, 3),
                interaction_type=interaction_type,
            ))

    return InteractionNetwork(
        query_protein=params.protein,
        nodes=list(nodes_map.values()),
        edges=edges,
    )


def _determine_interaction_type(interaction: dict) -> str:
    """Determine primary interaction type from STRING evidence channels."""
    type_scores = {
        "experimental": float(interaction.get("escore", 0)),
        "coexpression": float(interaction.get("ascore", 0)),
        "database": float(interaction.get("dscore", 0)),
        "textmining": float(interaction.get("tscore", 0)),
        "neighborhood": float(interaction.get("nscore", 0)),
        "cooccurrence": float(interaction.get("pscore", 0)),
    }
    if not any(type_scores.values()):
        return "combined"
    return max(type_scores, key=type_scores.get)  # type: ignore[arg-type]


# ── Open Targets drug targets ───────────────────────────────────────────────

async def get_drug_targets(params: DrugTargetInput) -> DrugTargetInfo:
    """Query Open Targets Platform GraphQL API for drug-target associations."""
    query = """
    query DrugTargets($ensemblId: String!) {
      target(ensemblId: $ensemblId) {
        id
        approvedSymbol
        knownDrugs {
          rows {
            drug {
              name
              drugType
              maximumClinicalTrialPhase
              mechanismsOfAction {
                rows {
                  mechanismOfAction
                }
              }
            }
            disease {
              name
            }
          }
        }
      }
    }
    """

    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        # First, resolve gene symbol to Ensembl ID via search
        ensembl_id = await _resolve_gene_to_ensembl(client, params.gene)

        if not ensembl_id:
            return DrugTargetInfo(gene=params.gene, drugs=[])

        resp = await client.post(
            OPEN_TARGETS_GQL,
            json={"query": query, "variables": {"ensemblId": ensembl_id}},
        )
        resp.raise_for_status()
        data = resp.json()

    target = data.get("data", {}).get("target")
    if not target:
        return DrugTargetInfo(gene=params.gene, drugs=[])

    known_drugs = target.get("knownDrugs", {})
    rows = known_drugs.get("rows", []) if known_drugs else []

    drugs: list[DrugEntry] = []
    seen_names: set[str] = set()

    for row in rows:
        drug_data = row.get("drug", {})
        drug_name = drug_data.get("name", "Unknown")

        if drug_name.lower() in seen_names:
            continue
        seen_names.add(drug_name.lower())

        mechanisms = drug_data.get("mechanismsOfAction", {})
        moa_rows = mechanisms.get("rows", []) if mechanisms else []
        mechanism = moa_rows[0].get("mechanismOfAction", "") if moa_rows else ""

        disease_data = row.get("disease", {})
        disease_name = disease_data.get("name", "") if disease_data else ""

        drugs.append(DrugEntry(
            name=drug_name,
            type=drug_data.get("drugType", ""),
            phase=int(drug_data.get("maximumClinicalTrialPhase", 0) or 0),
            mechanism=mechanism,
            disease=disease_name,
        ))

    return DrugTargetInfo(gene=params.gene, drugs=drugs)


async def _resolve_gene_to_ensembl(client: httpx.AsyncClient, gene_symbol: str) -> str | None:
    """Resolve a gene symbol to an Ensembl gene ID via Open Targets search."""
    search_query = """
    query GeneSearch($queryString: String!) {
      search(queryString: $queryString, entityNames: ["target"]) {
        hits {
          id
          entity
          name
        }
      }
    }
    """
    resp = await client.post(
        OPEN_TARGETS_GQL,
        json={"query": search_query, "variables": {"queryString": gene_symbol}},
    )
    if resp.status_code != 200:
        return None

    data = resp.json()
    hits = data.get("data", {}).get("search", {}).get("hits", [])

    for hit in hits:
        if hit.get("entity") == "target":
            return hit.get("id")

    return None
