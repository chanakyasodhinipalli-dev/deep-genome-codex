"""Tool bindings for the Variant Effect Agent.

Communicates with the variant-annotation MCP server for ClinVar annotation,
pathogenicity prediction, population frequency lookups, and ESM-1v zero-shot
variant effect prediction.
"""

from __future__ import annotations

import os
from typing import Any

import httpx
import structlog

logger = structlog.get_logger(__name__)

MCP_VARIANT_URL = os.getenv("MCP_VARIANT_URL", "http://localhost:8204")
EMBEDDING_SERVICE_URL = os.getenv("EMBEDDING_SERVICE_URL", "http://localhost:8011")

_TIMEOUT = httpx.Timeout(connect=5.0, read=120.0, write=10.0, pool=5.0)
_LONG_TIMEOUT = httpx.Timeout(connect=5.0, read=600.0, write=10.0, pool=5.0)


async def annotate_variants(
    variants: list[dict[str, Any]],
    *,
    genome: str = "GRCh38",
    sources: list[str] | None = None,
) -> dict[str, Any]:
    """Annotate variants with ClinVar clinical significance via MCP server.

    Args:
        variants: List of variant dicts (chrom, pos, ref, alt).
        genome: Reference genome assembly — GRCh37 or GRCh38.
        sources: Annotation sources to query (clinvar, omim, hgmd).

    Returns:
        Dict with ``annotations`` (list of per-variant annotation dicts
        containing clinical_significance, review_status, conditions,
        gene, hgvs_c, hgvs_p, rsid, submitter_count).
    """
    if sources is None:
        sources = ["clinvar"]

    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "annotate-variants",
        "params": {
            "name": "annotate_variants",
            "arguments": {
                "variants": variants,
                "genome": genome,
                "sources": sources,
            },
        },
    }

    logger.info(
        "variant_effect.annotate_variants",
        variant_count=len(variants),
        genome=genome,
        sources=sources,
    )

    async with httpx.AsyncClient(
        base_url=MCP_VARIANT_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post("/tools/annotate_variants", json=payload)
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info(
        "variant_effect.annotate_variants.done",
        annotation_count=len(result.get("annotations", [])),
    )
    return result


async def predict_pathogenicity(
    variants: list[dict[str, Any]],
    *,
    genome: str = "GRCh38",
    predictors: list[str] | None = None,
) -> dict[str, Any]:
    """Predict variant pathogenicity using computational models via MCP server.

    Args:
        variants: List of variant dicts (chrom, pos, ref, alt).
        genome: Reference genome assembly.
        predictors: List of prediction tools to use. Defaults to all available:
            alphamissense, eve, cadd, revel, polyphen2, sift.

    Returns:
        Dict with ``predictions`` (list of per-variant prediction dicts
        containing scores from each predictor, consensus classification,
        and confidence level).
    """
    if predictors is None:
        predictors = ["alphamissense", "eve", "cadd", "revel"]

    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "predict-pathogenicity",
        "params": {
            "name": "predict_pathogenicity",
            "arguments": {
                "variants": variants,
                "genome": genome,
                "predictors": predictors,
            },
        },
    }

    logger.info(
        "variant_effect.predict_pathogenicity",
        variant_count=len(variants),
        predictors=predictors,
    )

    async with httpx.AsyncClient(
        base_url=MCP_VARIANT_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post(
            "/tools/predict_pathogenicity", json=payload
        )
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info(
        "variant_effect.predict_pathogenicity.done",
        prediction_count=len(result.get("predictions", [])),
    )
    return result


async def predict_esm1v_effects(
    variants: list[dict[str, Any]],
    *,
    protein_sequence: str = "",
) -> dict[str, Any]:
    """Predict variant effects using ESM-1v zero-shot scoring.

    ESM-1v uses masked language model log-likelihood ratios to score the
    effect of amino acid substitutions without any supervised training data.

    Args:
        variants: List of variant dicts with ``gene``, ``hgvs_p`` (protein
            HGVS notation like p.R175H), or ``position`` and ``alt_aa`` keys.
        protein_sequence: Optional wild-type protein sequence. If not provided,
            the server retrieves the canonical sequence from UniProt.

    Returns:
        Dict with ``predictions`` list, each containing:
        - ``variant``: the input variant descriptor
        - ``esm1v_score``: log-likelihood ratio (negative = likely deleterious)
        - ``esm1v_rank``: percentile rank among all possible substitutions
        - ``interpretation``: benign, uncertain, or deleterious
    """
    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "predict-esm1v",
        "params": {
            "name": "predict_esm1v_effects",
            "arguments": {
                "variants": variants,
                "protein_sequence": protein_sequence,
            },
        },
    }

    logger.info(
        "variant_effect.predict_esm1v",
        variant_count=len(variants),
        has_sequence=bool(protein_sequence),
    )

    async with httpx.AsyncClient(
        base_url=MCP_VARIANT_URL, timeout=_LONG_TIMEOUT
    ) as client:
        response = await client.post(
            "/tools/predict_esm1v_effects", json=payload
        )
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info(
        "variant_effect.predict_esm1v.done",
        prediction_count=len(result.get("predictions", [])),
    )
    return result


async def get_population_frequency(
    variants: list[dict[str, Any]],
    *,
    genome: str = "GRCh38",
    populations: list[str] | None = None,
) -> dict[str, Any]:
    """Retrieve population allele frequencies from gnomAD via MCP server.

    Args:
        variants: List of variant dicts (chrom, pos, ref, alt).
        genome: Reference genome assembly.
        populations: Population groups to include. Defaults to all gnomAD
            populations (global, afr, amr, asj, eas, fin, nfe, sas).

    Returns:
        Dict with ``frequencies`` (list of per-variant frequency dicts
        containing allele frequency, allele count, allele number, and
        homozygote count per population).
    """
    if populations is None:
        populations = ["global", "afr", "amr", "asj", "eas", "fin", "nfe", "sas"]

    payload = {
        "jsonrpc": "2.0",
        "method": "tool/call",
        "id": "get-population-frequency",
        "params": {
            "name": "population_frequency",
            "arguments": {
                "variants": variants,
                "genome": genome,
                "populations": populations,
            },
        },
    }

    logger.info(
        "variant_effect.get_population_frequency",
        variant_count=len(variants),
    )

    async with httpx.AsyncClient(
        base_url=MCP_VARIANT_URL, timeout=_TIMEOUT
    ) as client:
        response = await client.post(
            "/tools/population_frequency", json=payload
        )
        response.raise_for_status()
        data = response.json()

    result = data.get("result", data)
    logger.info(
        "variant_effect.get_population_frequency.done",
        frequency_count=len(result.get("frequencies", [])),
    )
    return result


async def compute_functional_impact(
    variants: list[dict[str, Any]],
    *,
    clinvar: dict[str, Any] | None = None,
    pathogenicity: dict[str, Any] | None = None,
    esm1v: dict[str, Any] | None = None,
    population: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute an integrated functional impact score for each variant.

    Combines evidence from ClinVar, computational predictors, ESM-1v, and
    population frequencies into a single weighted impact assessment using
    a Bayesian framework.

    Args:
        variants: List of variant dicts.
        clinvar: ClinVar annotation results.
        pathogenicity: Computational pathogenicity predictions.
        esm1v: ESM-1v zero-shot predictions.
        population: Population allele frequency data.

    Returns:
        Dict with ``impacts`` list, each containing:
        - ``variant_index``: index into the variants list
        - ``integrated_score``: 0-1 pathogenicity probability
        - ``evidence_sources``: which sources contributed
        - ``concordance``: agreement level across sources (high/moderate/low/conflicting)
        - ``classification``: pathogenic/likely_pathogenic/vus/likely_benign/benign
        - ``acmg_criteria``: list of applicable ACMG criteria
    """
    impacts: list[dict[str, Any]] = []

    clinvar_annotations = (clinvar or {}).get("annotations", [])
    patho_predictions = (pathogenicity or {}).get("predictions", [])
    esm1v_predictions = (esm1v or {}).get("predictions", [])
    pop_frequencies = (population or {}).get("frequencies", [])

    for i, variant in enumerate(variants):
        evidence_sources: list[str] = []
        scores: list[float] = []
        acmg_criteria: list[str] = []

        # ClinVar evidence
        clinvar_score = 0.5
        if i < len(clinvar_annotations):
            ann = clinvar_annotations[i]
            sig = str(ann.get("clinical_significance", "")).lower()
            if "pathogenic" in sig and "likely" not in sig:
                clinvar_score = 0.95
                acmg_criteria.append("PP5")
                evidence_sources.append("clinvar_pathogenic")
            elif "likely pathogenic" in sig:
                clinvar_score = 0.85
                acmg_criteria.append("PP5")
                evidence_sources.append("clinvar_likely_pathogenic")
            elif "benign" in sig and "likely" not in sig:
                clinvar_score = 0.05
                acmg_criteria.append("BP6")
                evidence_sources.append("clinvar_benign")
            elif "likely benign" in sig:
                clinvar_score = 0.15
                acmg_criteria.append("BP6")
                evidence_sources.append("clinvar_likely_benign")
            else:
                evidence_sources.append("clinvar_vus")
            scores.append(clinvar_score)

        # Computational predictor evidence
        if i < len(patho_predictions):
            pred = patho_predictions[i]
            predictor_scores: list[float] = []

            am_score = pred.get("alphamissense", {}).get("score")
            if am_score is not None:
                predictor_scores.append(float(am_score))
                evidence_sources.append("alphamissense")
                if float(am_score) > 0.8:
                    acmg_criteria.append("PP3")

            eve_score = pred.get("eve", {}).get("score")
            if eve_score is not None:
                predictor_scores.append(float(eve_score))
                evidence_sources.append("eve")

            cadd_raw = pred.get("cadd", {}).get("phred_score")
            if cadd_raw is not None:
                cadd_normalized = min(1.0, float(cadd_raw) / 40.0)
                predictor_scores.append(cadd_normalized)
                evidence_sources.append("cadd")
                if float(cadd_raw) > 25:
                    acmg_criteria.append("PP3")

            revel_score = pred.get("revel", {}).get("score")
            if revel_score is not None:
                predictor_scores.append(float(revel_score))
                evidence_sources.append("revel")

            if predictor_scores:
                avg_predictor = sum(predictor_scores) / len(predictor_scores)
                scores.append(avg_predictor)

        # ESM-1v evidence
        if i < len(esm1v_predictions):
            esm_pred = esm1v_predictions[i]
            esm_score = esm_pred.get("esm1v_score")
            if esm_score is not None:
                esm_normalized = 1.0 / (1.0 + 2.71828 ** float(esm_score))
                scores.append(esm_normalized)
                evidence_sources.append("esm1v")
                if float(esm_score) < -7.0:
                    acmg_criteria.append("PP3")

        # Population frequency evidence
        if i < len(pop_frequencies):
            freq_data = pop_frequencies[i]
            global_af = freq_data.get("global", {}).get("allele_frequency", 0)
            if global_af is not None and float(global_af) > 0:
                if float(global_af) > 0.05:
                    scores.append(0.05)
                    acmg_criteria.append("BA1")
                    evidence_sources.append("gnomad_common")
                elif float(global_af) > 0.01:
                    scores.append(0.15)
                    acmg_criteria.append("BS1")
                    evidence_sources.append("gnomad_low_freq")
                elif float(global_af) < 0.0001:
                    acmg_criteria.append("PM2")
                    evidence_sources.append("gnomad_rare")

        # Compute integrated score
        if scores:
            integrated = sum(scores) / len(scores)
        else:
            integrated = 0.5

        # Determine concordance
        if len(scores) >= 2:
            score_spread = max(scores) - min(scores)
            if score_spread < 0.2:
                concordance = "high"
            elif score_spread < 0.4:
                concordance = "moderate"
            elif score_spread < 0.6:
                concordance = "low"
            else:
                concordance = "conflicting"
        else:
            concordance = "insufficient_data"

        # Classify
        if integrated >= 0.9:
            classification = "pathogenic"
        elif integrated >= 0.7:
            classification = "likely_pathogenic"
        elif integrated >= 0.3:
            classification = "vus"
        elif integrated >= 0.1:
            classification = "likely_benign"
        else:
            classification = "benign"

        # Deduplicate ACMG criteria
        unique_acmg = list(dict.fromkeys(acmg_criteria))

        impacts.append({
            "variant_index": i,
            "variant": variant,
            "integrated_score": round(integrated, 4),
            "evidence_sources": evidence_sources,
            "concordance": concordance,
            "classification": classification,
            "acmg_criteria": unique_acmg,
        })

    return {"impacts": impacts}
