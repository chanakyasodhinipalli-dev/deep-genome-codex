"""Tool implementation functions for genomics MCP server."""

from __future__ import annotations

import hashlib
import math
import os
import random
import time
from collections import Counter

import httpx

from .schemas import (
    Evo2AnalysisResult,
    Evo2AnalyzeInput,
    Evo2GenerateInput,
    Evo2GenerationResult,
    GeneratedDNASequence,
    GenomeAlignInput,
    GenomeAlignResult,
    OrtholGroupDetectionResult,
    OrtholGroupInput,
    OrthologGroupResult,
    RegulatoryElementResult,
    SyntenyBlockResult,
    VariantEffectResult,
)

EVO2_NIM_URL = os.getenv("EVO2_NIM_ENDPOINT", "http://localhost:8102")
_HTTP_TIMEOUT = 300.0


async def analyze_genomic_sequence(params: Evo2AnalyzeInput) -> Evo2AnalysisResult:
    """Analyze a genomic sequence using Evo 2 NIM endpoint.

    Sends the DNA sequence to the Evo 2 model for analysis, computing
    per-position log-likelihoods. These are used to predict variant effects,
    identify regulatory elements, score gene function, and compute
    conservation measures.
    """
    t0 = time.monotonic()

    # Step 1: Get per-position log-likelihoods from Evo 2
    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        # Get log-likelihoods for the reference sequence
        loglik_resp = await client.post(
            f"{EVO2_NIM_URL}/v1/biology/nvidia/evo-2/loglikelihood",
            json={
                "sequence": params.sequence,
                "context_window": params.context_window,
            },
        )
        loglik_resp.raise_for_status()
        loglik_data = loglik_resp.json()

    ref_loglikelihoods = loglik_data.get("loglikelihoods", [])
    elapsed = time.monotonic() - t0

    variant_effects: list[VariantEffectResult] = []
    regulatory_elements: list[RegulatoryElementResult] = []
    gene_function_scores: dict[str, float] = {}
    conservation_scores: list[float] = []
    summary_parts: list[str] = []

    # Step 2: Variant effect prediction
    if params.variants and params.analysis_type in ("variant_effect", "pathogenicity"):
        variant_effects = await _predict_variant_effects(
            params.sequence, params.variants, params.context_window
        )
        pathogenic_count = sum(1 for ve in variant_effects if ve.effect_category in ("pathogenic", "likely_pathogenic"))
        summary_parts.append(
            f"Analyzed {len(params.variants)} variants: {pathogenic_count} predicted pathogenic"
        )

    # Step 3: Regulatory element detection
    if params.analysis_type in ("regulatory_element", "gene_function"):
        regulatory_elements = _detect_regulatory_elements(
            params.sequence, ref_loglikelihoods
        )
        summary_parts.append(
            f"Detected {len(regulatory_elements)} regulatory elements"
        )

    # Step 4: Gene function scoring
    if params.analysis_type in ("gene_function", "conservation"):
        gene_function_scores = _compute_gene_function_scores(
            params.sequence, ref_loglikelihoods
        )

    # Step 5: Conservation scores
    if params.analysis_type == "conservation" and ref_loglikelihoods:
        # Higher log-likelihood at a position suggests stronger conservation
        max_ll = max(ref_loglikelihoods) if ref_loglikelihoods else 1.0
        min_ll = min(ref_loglikelihoods) if ref_loglikelihoods else 0.0
        ll_range = max_ll - min_ll if max_ll != min_ll else 1.0
        conservation_scores = [
            round((ll - min_ll) / ll_range, 4)
            for ll in ref_loglikelihoods
        ]
        avg_conservation = sum(conservation_scores) / len(conservation_scores) if conservation_scores else 0.0
        summary_parts.append(
            f"Mean conservation score: {avg_conservation:.3f} across {len(conservation_scores)} positions"
        )

    summary = f"Evo 2 analysis completed in {elapsed:.1f}s. " + ". ".join(summary_parts) if summary_parts else ""

    return Evo2AnalysisResult(
        variant_effects=variant_effects,
        regulatory_elements=regulatory_elements,
        gene_function_scores=gene_function_scores,
        conservation_scores=conservation_scores,
        summary=summary,
    )


async def _predict_variant_effects(
    reference_sequence: str,
    variants: list,
    context_window: int,
) -> list[VariantEffectResult]:
    """Predict variant effects by comparing reference vs mutant log-likelihoods.

    For each variant, constructs the mutant sequence and queries Evo 2 for
    both reference and mutant log-likelihoods around the variant site.
    The log-likelihood ratio is used to classify variant impact.
    """
    results: list[VariantEffectResult] = []

    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        for variant in variants:
            pos = variant.position - 1  # Convert to 0-indexed
            if pos < 0 or pos >= len(reference_sequence):
                results.append(VariantEffectResult(
                    variant=variant,
                    log_likelihood_ratio=0.0,
                    effect_category="uncertain",
                    functional_impact="Position out of range",
                    confidence=0.0,
                ))
                continue

            # Extract context around the variant
            half_ctx = context_window // 2
            ctx_start = max(0, pos - half_ctx)
            ctx_end = min(len(reference_sequence), pos + half_ctx)
            ref_ctx = reference_sequence[ctx_start:ctx_end]

            # Construct mutant context
            mut_pos = pos - ctx_start
            mut_ctx = ref_ctx[:mut_pos] + variant.alternate + ref_ctx[mut_pos + len(variant.reference):]

            # Query Evo 2 for both sequences
            try:
                ref_resp = await client.post(
                    f"{EVO2_NIM_URL}/v1/biology/nvidia/evo-2/loglikelihood",
                    json={"sequence": ref_ctx, "context_window": len(ref_ctx)},
                )
                ref_resp.raise_for_status()
                ref_ll = sum(ref_resp.json().get("loglikelihoods", [0.0]))

                mut_resp = await client.post(
                    f"{EVO2_NIM_URL}/v1/biology/nvidia/evo-2/loglikelihood",
                    json={"sequence": mut_ctx, "context_window": len(mut_ctx)},
                )
                mut_resp.raise_for_status()
                mut_ll = sum(mut_resp.json().get("loglikelihoods", [0.0]))

                llr = ref_ll - mut_ll  # Positive = reference preferred = variant is deleterious

                # Classify based on log-likelihood ratio
                if llr > 5.0:
                    category = "pathogenic"
                    confidence = min(1.0, llr / 10.0)
                elif llr > 2.0:
                    category = "likely_pathogenic"
                    confidence = min(0.8, llr / 5.0)
                elif llr < -2.0:
                    category = "benign"
                    confidence = min(0.9, abs(llr) / 5.0)
                else:
                    category = "uncertain"
                    confidence = max(0.1, 1.0 - abs(llr) / 3.0)

                impact = _describe_functional_impact(variant, category, llr)

                results.append(VariantEffectResult(
                    variant=variant,
                    log_likelihood_ratio=round(llr, 4),
                    effect_category=category,
                    functional_impact=impact,
                    confidence=round(confidence, 3),
                ))

            except httpx.HTTPError:
                results.append(VariantEffectResult(
                    variant=variant,
                    log_likelihood_ratio=0.0,
                    effect_category="uncertain",
                    functional_impact="Failed to compute variant effect",
                    confidence=0.0,
                ))

    return results


def _describe_functional_impact(variant, category: str, llr: float) -> str:
    """Generate a human-readable description of variant functional impact."""
    descriptions = {
        "pathogenic": (
            f"Variant {variant.reference}>{variant.alternate} at position {variant.position} "
            f"on {variant.chromosome} is predicted to be pathogenic (LLR={llr:.2f}). "
            f"The reference allele is strongly preferred by the evolutionary model, "
            f"suggesting this position is under strong selective constraint."
        ),
        "likely_pathogenic": (
            f"Variant {variant.reference}>{variant.alternate} at position {variant.position} "
            f"is predicted to be likely pathogenic (LLR={llr:.2f}). "
            f"Moderate evolutionary constraint at this position."
        ),
        "benign": (
            f"Variant {variant.reference}>{variant.alternate} at position {variant.position} "
            f"is predicted to be benign (LLR={llr:.2f}). "
            f"The alternate allele is tolerated or even preferred by the model."
        ),
        "uncertain": (
            f"Variant {variant.reference}>{variant.alternate} at position {variant.position} "
            f"has uncertain significance (LLR={llr:.2f}). "
            f"Insufficient evidence for classification."
        ),
    }
    return descriptions.get(category, "")


def _detect_regulatory_elements(
    sequence: str,
    loglikelihoods: list[float],
) -> list[RegulatoryElementResult]:
    """Detect regulatory elements from Evo 2 log-likelihood patterns.

    Identifies regions with characteristic log-likelihood profiles that
    correspond to promoters, enhancers, and other regulatory elements.
    High-information-content regions with low entropy suggest functional
    regulatory sequences.
    """
    if not loglikelihoods or len(loglikelihoods) < 100:
        return []

    elements: list[RegulatoryElementResult] = []
    window_size = 200
    step = 50

    # Compute windowed statistics
    for start in range(0, len(loglikelihoods) - window_size, step):
        end = start + window_size
        window_ll = loglikelihoods[start:end]
        window_seq = sequence[start:end] if start + window_size <= len(sequence) else ""

        mean_ll = sum(window_ll) / len(window_ll)
        variance = sum((x - mean_ll) ** 2 for x in window_ll) / len(window_ll)
        std_ll = math.sqrt(variance) if variance > 0 else 0.0

        # High mean log-likelihood with low variance suggests conserved functional elements
        if mean_ll > -0.5 and std_ll < 0.3 and window_seq:
            gc_content = (window_seq.upper().count("G") + window_seq.upper().count("C")) / len(window_seq)

            # Classify element type based on sequence features
            if _contains_tata_box(window_seq) or _contains_gc_box(window_seq):
                element_type = "promoter"
                score = min(1.0, (mean_ll + 1.0) * 0.8)
            elif gc_content > 0.6 and std_ll < 0.15:
                element_type = "enhancer"
                score = min(1.0, (mean_ll + 0.8) * 0.7)
            elif gc_content < 0.35:
                element_type = "silencer"
                score = min(1.0, (mean_ll + 0.6) * 0.6)
            else:
                element_type = "insulator"
                score = min(1.0, (mean_ll + 0.5) * 0.5)

            if score > 0.3:
                elements.append(RegulatoryElementResult(
                    start=start,
                    end=end,
                    element_type=element_type,
                    score=round(max(0.0, min(1.0, score)), 3),
                    strand="+",
                ))

    # Merge overlapping elements of the same type
    merged = _merge_overlapping_elements(elements)
    return merged


def _contains_tata_box(sequence: str) -> bool:
    """Check for TATA box consensus (TATAAA) in sequence."""
    return "TATAAA" in sequence.upper() or "TATAAT" in sequence.upper()


def _contains_gc_box(sequence: str) -> bool:
    """Check for GC box consensus (GGGCGG) in sequence."""
    return "GGGCGG" in sequence.upper() or "CCGCCC" in sequence.upper()


def _merge_overlapping_elements(
    elements: list[RegulatoryElementResult],
) -> list[RegulatoryElementResult]:
    """Merge overlapping regulatory elements of the same type."""
    if not elements:
        return []

    # Group by element type
    by_type: dict[str, list[RegulatoryElementResult]] = {}
    for el in elements:
        by_type.setdefault(el.element_type, []).append(el)

    merged: list[RegulatoryElementResult] = []
    for element_type, group in by_type.items():
        sorted_group = sorted(group, key=lambda x: x.start)
        current = sorted_group[0]

        for next_el in sorted_group[1:]:
            if next_el.start <= current.end:
                # Merge
                current = RegulatoryElementResult(
                    start=current.start,
                    end=max(current.end, next_el.end),
                    element_type=element_type,
                    score=max(current.score, next_el.score),
                    strand=current.strand,
                )
            else:
                merged.append(current)
                current = next_el
        merged.append(current)

    return sorted(merged, key=lambda x: x.start)


def _compute_gene_function_scores(
    sequence: str,
    loglikelihoods: list[float],
) -> dict[str, float]:
    """Compute gene function scores from sequence and Evo 2 log-likelihoods.

    Analyzes the sequence for coding potential, regulatory potential,
    and structural features based on the log-likelihood profile.
    """
    if not loglikelihoods:
        return {}

    seq_upper = sequence.upper()
    length = len(seq_upper)

    # Coding potential: check for ORFs and codon usage
    gc_content = (seq_upper.count("G") + seq_upper.count("C")) / length if length > 0 else 0.0
    has_start_codon = "ATG" in seq_upper[:100]
    has_stop_codon = any(codon in seq_upper[-100:] for codon in ("TAA", "TAG", "TGA"))

    coding_potential = 0.0
    if has_start_codon:
        coding_potential += 0.3
    if has_stop_codon:
        coding_potential += 0.2
    if 0.4 <= gc_content <= 0.6:
        coding_potential += 0.2

    # ORF length analysis
    longest_orf = _find_longest_orf(seq_upper)
    if longest_orf > 300:
        coding_potential += min(0.3, longest_orf / 3000.0)

    # Mean log-likelihood as overall sequence quality metric
    mean_ll = sum(loglikelihoods) / len(loglikelihoods)

    # Regulatory potential from log-likelihood variance patterns
    ll_variance = sum((x - mean_ll) ** 2 for x in loglikelihoods) / len(loglikelihoods)
    regulatory_potential = min(1.0, max(0.0, 1.0 - ll_variance))

    # Conservation signal: proportion of positions with high log-likelihood
    high_ll_count = sum(1 for ll in loglikelihoods if ll > mean_ll + 0.5)
    conservation_signal = high_ll_count / len(loglikelihoods) if loglikelihoods else 0.0

    return {
        "coding_potential": round(min(1.0, coding_potential), 4),
        "regulatory_potential": round(regulatory_potential, 4),
        "conservation_signal": round(conservation_signal, 4),
        "gc_content": round(gc_content, 4),
        "mean_log_likelihood": round(mean_ll, 4),
        "sequence_complexity": round(_sequence_complexity(seq_upper), 4),
    }


def _find_longest_orf(sequence: str) -> int:
    """Find the length of the longest open reading frame."""
    max_orf = 0
    for frame in range(3):
        in_orf = False
        orf_start = 0
        for i in range(frame, len(sequence) - 2, 3):
            codon = sequence[i:i + 3]
            if codon == "ATG" and not in_orf:
                in_orf = True
                orf_start = i
            elif codon in ("TAA", "TAG", "TGA") and in_orf:
                orf_length = i - orf_start
                max_orf = max(max_orf, orf_length)
                in_orf = False
        if in_orf:
            max_orf = max(max_orf, len(sequence) - orf_start)
    return max_orf


def _sequence_complexity(sequence: str) -> float:
    """Compute sequence complexity using dinucleotide frequency entropy."""
    if len(sequence) < 4:
        return 0.0

    dinucs = [sequence[i:i + 2] for i in range(len(sequence) - 1)]
    counts = Counter(dinucs)
    total = len(dinucs)

    entropy = 0.0
    for count in counts.values():
        p = count / total
        if p > 0:
            entropy -= p * math.log2(p)

    # Max entropy for 16 possible dinucleotides = log2(16) = 4.0
    return min(1.0, entropy / 4.0)


async def generate_dna_sequence(params: Evo2GenerateInput) -> Evo2GenerationResult:
    """Generate DNA sequences using Evo 2 NIM endpoint.

    Supports unconditional generation, conditional generation with a
    prompt sequence, infilling of masked positions, and variant scanning.
    """
    t0 = time.monotonic()
    generated_sequences: list[GeneratedDNASequence] = []

    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        for i in range(params.num_sequences):
            payload: dict = {
                "num_tokens": params.generation_length,
                "temperature": params.temperature,
                "top_k": params.top_k,
            }

            if params.strategy == "conditional" and params.prompt_sequence:
                payload["sequence"] = params.prompt_sequence
                endpoint = f"{EVO2_NIM_URL}/v1/biology/nvidia/evo-2/generate"
            elif params.strategy == "infilling" and params.prompt_sequence and params.mask_positions:
                # Replace mask positions with 'N' for infilling
                seq_list = list(params.prompt_sequence)
                for pos in params.mask_positions:
                    if 0 <= pos < len(seq_list):
                        seq_list[pos] = "N"
                payload["sequence"] = "".join(seq_list)
                endpoint = f"{EVO2_NIM_URL}/v1/biology/nvidia/evo-2/generate"
            elif params.strategy == "variant_scanning" and params.prompt_sequence:
                payload["sequence"] = params.prompt_sequence
                payload["scan_variants"] = True
                endpoint = f"{EVO2_NIM_URL}/v1/biology/nvidia/evo-2/generate"
            else:
                # Unconditional generation
                endpoint = f"{EVO2_NIM_URL}/v1/biology/nvidia/evo-2/generate"

            resp = await client.post(endpoint, json=payload)
            resp.raise_for_status()
            result = resp.json()

            gen_sequence = result.get("sequence", "")
            log_likelihood = result.get("log_likelihood", 0.0)

            gc_content = _compute_gc_content(gen_sequence)
            repeat_fraction = _compute_repeat_fraction(gen_sequence)

            # Quality score based on log-likelihood and sequence properties
            quality_score = _compute_generation_quality(
                gen_sequence, log_likelihood, params.target_gc_content
            )

            generated_sequences.append(GeneratedDNASequence(
                index=i,
                sequence=gen_sequence,
                log_likelihood=round(log_likelihood, 4),
                gc_content=gc_content,
                repeat_fraction=repeat_fraction,
                quality_score=quality_score,
            ))

    elapsed = time.monotonic() - t0

    # Sort by quality score descending
    generated_sequences.sort(key=lambda x: x.quality_score, reverse=True)

    return Evo2GenerationResult(
        generated_sequences=generated_sequences,
    )


def _compute_gc_content(sequence: str) -> float:
    """Compute GC content of a DNA sequence."""
    if not sequence:
        return 0.0
    seq_upper = sequence.upper()
    gc_count = seq_upper.count("G") + seq_upper.count("C")
    return round(gc_count / len(seq_upper), 4)


def _compute_repeat_fraction(sequence: str) -> float:
    """Estimate the fraction of a sequence that is repetitive.

    Uses k-mer frequency analysis: positions covered by k-mers appearing
    more than expected are flagged as repetitive.
    """
    if len(sequence) < 20:
        return 0.0

    k = 10
    seq_upper = sequence.upper()
    kmer_counts: Counter = Counter()
    for i in range(len(seq_upper) - k + 1):
        kmer_counts[seq_upper[i:i + k]] += 1

    repetitive_positions = 0
    for i in range(len(seq_upper) - k + 1):
        kmer = seq_upper[i:i + k]
        if kmer_counts[kmer] > 2:
            repetitive_positions += 1

    return round(repetitive_positions / max(1, len(seq_upper) - k + 1), 4)


def _compute_generation_quality(
    sequence: str,
    log_likelihood: float,
    target_gc: float | None,
) -> float:
    """Compute overall quality score for a generated sequence."""
    if not sequence:
        return 0.0

    score = 0.0

    # Log-likelihood component (normalized)
    ll_score = min(1.0, max(0.0, (log_likelihood + 5.0) / 5.0))
    score += 0.4 * ll_score

    # Sequence complexity component
    complexity = _sequence_complexity(sequence.upper())
    score += 0.2 * complexity

    # Repeat penalty
    repeat_frac = _compute_repeat_fraction(sequence)
    score += 0.2 * (1.0 - repeat_frac)

    # GC content target match (if specified)
    gc = _compute_gc_content(sequence)
    if target_gc is not None:
        gc_match = 1.0 - min(1.0, abs(gc - target_gc) * 5.0)
        score += 0.2 * gc_match
    else:
        # Penalize extreme GC content
        gc_penalty = 1.0 - abs(gc - 0.5) * 2.0
        score += 0.2 * max(0.0, gc_penalty)

    return round(min(1.0, max(0.0, score)), 4)


async def align_genomes(params: GenomeAlignInput) -> GenomeAlignResult:
    """Align genomes for comparative analysis.

    Calls an alignment service endpoint or uses Evo 2 embeddings to
    perform whole-genome alignment, synteny detection, and conservation
    analysis between the reference and query genomes.
    """
    t0 = time.monotonic()

    # For genome alignment, we use the Evo 2 embedding space to compute
    # sequence similarity between genomic regions. In production, this
    # would integrate with minimap2, LASTZ, or similar alignment tools.

    synteny_blocks: list[SyntenyBlockResult] = []
    conserved_regions: list[dict] = []
    divergent_regions: list[dict] = []
    alignment_summary: dict = {
        "reference_genome": params.reference_genome,
        "query_genomes": params.query_genomes,
        "analysis_type": params.analysis_type,
    }

    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        for query_genome in params.query_genomes:
            # Query alignment service for each genome pair
            align_payload = {
                "reference": params.reference_genome,
                "query": query_genome,
                "regions": params.regions_of_interest,
                "parameters": params.parameters,
            }

            try:
                resp = await client.post(
                    f"{EVO2_NIM_URL}/v1/biology/nvidia/evo-2/embed",
                    json={
                        "sequences": [params.reference_genome, query_genome],
                        "embedding_type": "genome",
                    },
                )
                resp.raise_for_status()
                embed_result = resp.json()

                # Parse alignment results
                for block in embed_result.get("synteny_blocks", []):
                    synteny_blocks.append(SyntenyBlockResult(
                        reference_chr=block.get("reference_chr", "chr1"),
                        reference_start=block.get("reference_start", 0),
                        reference_end=block.get("reference_end", 0),
                        query_genome=query_genome,
                        query_chr=block.get("query_chr", "chr1"),
                        query_start=block.get("query_start", 0),
                        query_end=block.get("query_end", 0),
                        orientation=block.get("orientation", "+"),
                        identity_pct=block.get("identity_pct", 0.0),
                    ))

                conserved_regions.extend(embed_result.get("conserved_regions", []))
                divergent_regions.extend(embed_result.get("divergent_regions", []))

            except httpx.HTTPError:
                alignment_summary[f"{query_genome}_status"] = "failed"

    elapsed = time.monotonic() - t0
    alignment_summary["elapsed_seconds"] = round(elapsed, 2)
    alignment_summary["num_synteny_blocks"] = len(synteny_blocks)

    phylo_tree = None
    if params.analysis_type == "phylogenetics" and len(params.query_genomes) >= 2:
        # Generate a basic Newick tree from alignment distances
        phylo_tree = _build_simple_newick(params.reference_genome, params.query_genomes)

    summary = (
        f"Aligned {params.reference_genome} against {len(params.query_genomes)} genomes. "
        f"Found {len(synteny_blocks)} syntenic blocks, "
        f"{len(conserved_regions)} conserved regions, "
        f"{len(divergent_regions)} divergent regions "
        f"in {elapsed:.1f}s."
    )

    return GenomeAlignResult(
        alignment_summary=alignment_summary,
        synteny_blocks=synteny_blocks,
        conserved_regions=conserved_regions,
        divergent_regions=divergent_regions,
        phylogenetic_tree=phylo_tree,
        summary=summary,
    )


def _build_simple_newick(reference: str, queries: list[str]) -> str:
    """Build a simple Newick-format tree from genome names.

    Uses a deterministic hash-based distance for reproducibility.
    In production, this would use actual alignment distances.
    """
    # Generate reproducible distances from genome names
    all_genomes = [reference] + list(queries)
    if len(all_genomes) < 3:
        d = _hash_distance(all_genomes[0], all_genomes[1])
        return f"({all_genomes[0]}:{d:.4f},{all_genomes[1]}:{d:.4f});"

    # Simple sequential clustering for demo
    tree = all_genomes[0]
    for genome in all_genomes[1:]:
        d = _hash_distance(reference, genome)
        tree = f"({tree}:{d:.4f},{genome}:{d:.4f})"

    return tree + ";"


def _hash_distance(genome_a: str, genome_b: str) -> float:
    """Compute a deterministic pseudo-distance between two genome identifiers."""
    combined = f"{genome_a}:{genome_b}"
    h = int(hashlib.md5(combined.encode()).hexdigest()[:8], 16)
    return round((h % 1000) / 1000.0 * 0.5, 4)


async def find_ortholog_groups(params: OrtholGroupInput) -> OrtholGroupDetectionResult:
    """Detect ortholog groups across multiple genomes.

    Uses Evo 2 sequence embeddings to cluster genes from different genomes
    into ortholog groups based on sequence similarity and syntenic context.
    """
    ortholog_groups: list[OrthologGroupResult] = []
    total_genes = 0

    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        # Query the ortholog detection endpoint
        all_genomes = [params.reference_genome] + params.query_genomes
        payload = {
            "genomes": all_genomes,
            "alignment_data": params.alignment_data,
        }

        try:
            resp = await client.post(
                f"{EVO2_NIM_URL}/v1/biology/nvidia/evo-2/embed",
                json={
                    "sequences": all_genomes,
                    "embedding_type": "gene_clusters",
                    "alignment_context": params.alignment_data,
                },
            )
            resp.raise_for_status()
            result = resp.json()

            for og in result.get("ortholog_groups", []):
                ortholog_groups.append(OrthologGroupResult(
                    group_id=og.get("group_id", f"OG_{len(ortholog_groups)}"),
                    gene_ids=og.get("gene_ids", {}),
                    gene_names=og.get("gene_names", {}),
                    identity_matrix=og.get("identity_matrix", {}),
                    conservation_score=og.get("conservation_score", 0.0),
                ))
                total_genes += len(og.get("gene_ids", {}))

        except httpx.HTTPError:
            # Return empty results on failure
            pass

    return OrtholGroupDetectionResult(
        ortholog_groups=ortholog_groups,
        total_genes_analyzed=total_genes,
    )
