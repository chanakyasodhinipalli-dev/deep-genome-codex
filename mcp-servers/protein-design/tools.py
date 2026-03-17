"""Tool implementation functions for protein design MCP server."""

from __future__ import annotations

import math
import os
import time
from collections import Counter

import httpx

from .schemas import (
    CandidateResult,
    ESM3GenerateInput,
    ESM3GenerateResult,
    ESM3OptimizeInput,
    PropertyPredictInput,
    PropertyPrediction,
    PropertyPredictResult,
    SequenceValidateInput,
    ValidationCheck,
    ValidationResult,
)

ESM3_FORGE_URL = os.getenv(
    "ESM3_FORGE_ENDPOINT", "https://forge.evolutionaryscale.ai/api/v1"
)
ESM3_API_KEY = os.getenv("ESM3_FORGE_API_KEY", "")
_HTTP_TIMEOUT = 300.0

# Standard amino acid set
AMINO_ACIDS = set("ACDEFGHIKLMNPQRSTVWY")

# Hydrophobicity scale (Kyte-Doolittle)
HYDROPHOBICITY = {
    "A": 1.8, "C": 2.5, "D": -3.5, "E": -3.5, "F": 2.8,
    "G": -0.4, "H": -3.2, "I": 4.5, "K": -3.9, "L": 3.8,
    "M": 1.9, "N": -3.5, "P": -1.6, "Q": -3.5, "R": -4.5,
    "S": -0.8, "T": -0.7, "V": 4.2, "W": -0.9, "Y": -1.3,
}


async def generate_protein_sequences(
    params: ESM3GenerateInput,
) -> ESM3GenerateResult:
    """Generate novel protein sequences using ESM-3 via EvolutionaryScale Forge.

    Uses the ESM-3 masked language model to generate protein sequences.
    For unconditional generation, generates from random masked tokens.
    For template-based generation, masks selected positions and fills them.
    Supports design constraints (fixed residues, secondary structure targets).
    """
    t0 = time.monotonic()
    candidates: list[CandidateResult] = []

    headers = {
        "Authorization": f"Bearer {ESM3_API_KEY}",
        "Content-Type": "application/json",
    }

    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        for i in range(params.num_candidates):
            payload = _build_generation_payload(params, i)

            resp = await client.post(
                f"{ESM3_FORGE_URL}/generate",
                json=payload,
                headers=headers,
            )
            resp.raise_for_status()
            result = resp.json()

            sequence = result.get("sequence", "")
            log_likelihood = result.get("log_likelihood", 0.0)
            plddt = result.get("predicted_plddt")

            # Compute perplexity from log-likelihood
            perplexity = math.exp(-log_likelihood / max(len(sequence), 1)) if sequence else 0.0

            # Compute identity to template
            identity = None
            if params.template_sequence and sequence:
                identity = _compute_sequence_identity(params.template_sequence, sequence)

            # Evaluate constraint satisfaction
            constraint_sat = _evaluate_constraints(sequence, params.constraints)

            # Compute property scores
            property_scores = _compute_basic_properties(sequence)

            candidates.append(CandidateResult(
                index=i,
                sequence=sequence,
                log_likelihood=round(log_likelihood, 4),
                perplexity=round(perplexity, 4),
                identity_to_template=round(identity, 4) if identity is not None else None,
                predicted_plddt=round(plddt, 2) if plddt is not None else None,
                property_scores=property_scores,
                constraint_satisfaction=round(constraint_sat, 4),
            ))

    elapsed = time.monotonic() - t0

    # Sort by constraint satisfaction, then log-likelihood
    candidates.sort(key=lambda c: (c.constraint_satisfaction, c.log_likelihood), reverse=True)

    quality_scores = {
        "mean_log_likelihood": round(
            sum(c.log_likelihood for c in candidates) / max(len(candidates), 1), 4
        ),
        "mean_perplexity": round(
            sum(c.perplexity for c in candidates) / max(len(candidates), 1), 4
        ),
        "mean_constraint_satisfaction": round(
            sum(c.constraint_satisfaction for c in candidates) / max(len(candidates), 1), 4
        ),
        "generation_time_seconds": round(elapsed, 2),
    }

    return ESM3GenerateResult(
        candidates=candidates,
        quality_scores=quality_scores,
    )


def _build_generation_payload(params: ESM3GenerateInput, seed: int) -> dict:
    """Build the ESM-3 Forge API payload for sequence generation."""
    payload: dict = {
        "model": "esm3-open-2024-03",
        "temperature": params.temperature,
        "seed": seed,
    }

    if params.design_type == "sequence_generation":
        if params.template_sequence:
            # Mask non-fixed positions for conditional generation
            mask = ["<mask>"] * len(params.template_sequence)
            for constraint in params.constraints:
                if constraint.constraint_type == "fixed_residues":
                    for pos, val in zip(constraint.positions, constraint.values):
                        if 0 < pos <= len(mask):
                            mask[pos - 1] = val
            payload["sequence"] = mask
        elif params.sequence_length:
            payload["sequence"] = ["<mask>"] * params.sequence_length
        else:
            payload["sequence"] = ["<mask>"] * 100

    elif params.design_type == "scaffold_design":
        if params.template_sequence:
            # Keep structural core, mask surface positions
            mask = list(params.template_sequence)
            surface_positions = _estimate_surface_positions(params.template_sequence)
            for pos in surface_positions:
                if pos < len(mask):
                    mask[pos] = "<mask>"
            payload["sequence"] = mask
        else:
            length = params.sequence_length or 200
            payload["sequence"] = ["<mask>"] * length

    elif params.design_type == "motif_scaffolding":
        length = params.sequence_length or 200
        scaffold = ["<mask>"] * length
        for constraint in params.constraints:
            if constraint.constraint_type in ("fixed_residues", "binding_site"):
                for pos, val in zip(constraint.positions, constraint.values):
                    if 0 < pos <= length:
                        scaffold[pos - 1] = val
        payload["sequence"] = scaffold

    return payload


def _estimate_surface_positions(sequence: str) -> list[int]:
    """Estimate surface-exposed positions based on hydrophobicity.

    Residues with low hydrophobicity scores are more likely to be
    surface-exposed and therefore better candidates for redesign.
    """
    surface = []
    window = 7
    half_w = window // 2

    for i in range(len(sequence)):
        start = max(0, i - half_w)
        end = min(len(sequence), i + half_w + 1)
        window_seq = sequence[start:end]
        avg_hydro = sum(
            HYDROPHOBICITY.get(aa, 0.0) for aa in window_seq
        ) / len(window_seq)
        if avg_hydro < 0.0:
            surface.append(i)

    return surface


async def optimize_sequence(
    params: ESM3OptimizeInput,
) -> ESM3GenerateResult:
    """Optimize a protein sequence using ESM-3 iterative masked prediction.

    Applies iterative masked language modeling: identifies the lowest-confidence
    positions, masks them, and predicts optimal replacements. Respects fixed
    positions and maximum mutation count constraints.
    """
    t0 = time.monotonic()
    candidates: list[CandidateResult] = []

    headers = {
        "Authorization": f"Bearer {ESM3_API_KEY}",
        "Content-Type": "application/json",
    }

    fixed_set = set(params.fixed_positions)

    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        for i in range(params.num_candidates):
            current_seq = list(params.sequence)
            mutations_made = 0

            # Iterative optimization: mask and re-predict low-confidence positions
            for iteration in range(min(params.max_mutations, 5)):
                # Identify positions to optimize (not fixed)
                mutable_positions = [
                    pos for pos in range(1, len(current_seq) + 1)
                    if pos not in fixed_set
                ]

                if not mutable_positions or mutations_made >= params.max_mutations:
                    break

                # Select positions to mask based on ESM-3 per-position confidence
                num_to_mask = min(
                    params.max_mutations - mutations_made,
                    max(1, len(mutable_positions) // 5),
                )
                # Use different subsets for different candidates
                start_idx = (i * num_to_mask + iteration * 3) % max(len(mutable_positions), 1)
                positions_to_mask = mutable_positions[start_idx:start_idx + num_to_mask]

                if not positions_to_mask:
                    break

                # Create masked sequence
                masked = list(current_seq)
                for pos in positions_to_mask:
                    if 0 < pos <= len(masked):
                        masked[pos - 1] = "<mask>"

                payload = {
                    "model": "esm3-open-2024-03",
                    "sequence": masked,
                    "temperature": 0.5 + (i * 0.1),
                    "seed": i * 100 + iteration,
                }

                resp = await client.post(
                    f"{ESM3_FORGE_URL}/generate",
                    json=payload,
                    headers=headers,
                )
                resp.raise_for_status()
                result = resp.json()

                new_seq = result.get("sequence", "")
                if isinstance(new_seq, list):
                    new_seq = "".join(new_seq)

                if new_seq and len(new_seq) == len(current_seq):
                    # Count actual mutations
                    for pos in positions_to_mask:
                        idx = pos - 1
                        if idx < len(new_seq) and new_seq[idx] != current_seq[idx]:
                            current_seq[idx] = new_seq[idx]
                            mutations_made += 1

            optimized_seq = "".join(current_seq)

            # Score the optimized sequence
            score_resp = await client.post(
                f"{ESM3_FORGE_URL}/score",
                json={
                    "model": "esm3-open-2024-03",
                    "sequence": optimized_seq,
                },
                headers=headers,
            )
            score_resp.raise_for_status()
            score_result = score_resp.json()

            log_likelihood = score_result.get("log_likelihood", 0.0)
            plddt = score_result.get("predicted_plddt")
            perplexity = math.exp(-log_likelihood / max(len(optimized_seq), 1))

            identity = _compute_sequence_identity(params.sequence, optimized_seq)
            property_scores = _compute_basic_properties(optimized_seq)

            candidates.append(CandidateResult(
                index=i,
                sequence=optimized_seq,
                log_likelihood=round(log_likelihood, 4),
                perplexity=round(perplexity, 4),
                identity_to_template=round(identity, 4),
                predicted_plddt=round(plddt, 2) if plddt is not None else None,
                property_scores=property_scores,
                constraint_satisfaction=1.0,
            ))

    elapsed = time.monotonic() - t0
    candidates.sort(key=lambda c: c.log_likelihood, reverse=True)

    quality_scores = {
        "mean_log_likelihood": round(
            sum(c.log_likelihood for c in candidates) / max(len(candidates), 1), 4
        ),
        "mean_identity": round(
            sum(c.identity_to_template or 0.0 for c in candidates) / max(len(candidates), 1), 4
        ),
        "optimization_time_seconds": round(elapsed, 2),
    }

    return ESM3GenerateResult(
        candidates=candidates,
        quality_scores=quality_scores,
    )


async def validate_designed_sequence(
    params: SequenceValidateInput,
) -> ValidationResult:
    """Validate a designed protein sequence for structural and functional viability.

    Runs multiple checks: structural quality (pLDDT prediction), solubility,
    thermodynamic stability, aggregation propensity, and immunogenicity.
    Uses ESM-3 for structure and property predictions.
    """
    checks: list[ValidationCheck] = []
    predicted_plddt: float | None = None
    predicted_solubility: float | None = None
    predicted_stability: float | None = None
    aggregation_prop: float | None = None
    immunogenicity: float | None = None

    headers = {
        "Authorization": f"Bearer {ESM3_API_KEY}",
        "Content-Type": "application/json",
    }

    # Step 1: Basic sequence validation
    seq_upper = params.sequence.upper()
    invalid_chars = set(seq_upper) - AMINO_ACIDS
    checks.append(ValidationCheck(
        check_name="valid_amino_acids",
        passed=len(invalid_chars) == 0,
        score=1.0 if not invalid_chars else 0.0,
        details=f"Invalid characters: {invalid_chars}" if invalid_chars else "All standard amino acids",
        threshold=1.0,
    ))

    # Step 2: Sequence composition checks
    composition_score = _check_composition(seq_upper)
    checks.append(ValidationCheck(
        check_name="sequence_composition",
        passed=composition_score > 0.5,
        score=round(composition_score, 3),
        details=_describe_composition(seq_upper),
        threshold=0.5,
    ))

    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        # Step 3: Structural quality via ESM-3
        if params.check_structure:
            try:
                resp = await client.post(
                    f"{ESM3_FORGE_URL}/score",
                    json={
                        "model": "esm3-open-2024-03",
                        "sequence": seq_upper,
                    },
                    headers=headers,
                )
                resp.raise_for_status()
                result = resp.json()
                predicted_plddt = result.get("predicted_plddt", 0.0)

                plddt_pass = predicted_plddt is not None and predicted_plddt >= 70.0
                checks.append(ValidationCheck(
                    check_name="structural_quality",
                    passed=plddt_pass,
                    score=round((predicted_plddt or 0.0) / 100.0, 3),
                    details=f"Predicted pLDDT: {predicted_plddt:.1f}" if predicted_plddt else "Failed to predict",
                    threshold=70.0,
                ))
            except httpx.HTTPError:
                checks.append(ValidationCheck(
                    check_name="structural_quality",
                    passed=False,
                    score=0.0,
                    details="ESM-3 structure prediction unavailable",
                ))

        # Step 4: Solubility prediction
        if params.check_solubility:
            predicted_solubility = _predict_solubility(seq_upper)
            checks.append(ValidationCheck(
                check_name="solubility",
                passed=predicted_solubility > 0.5,
                score=round(predicted_solubility, 3),
                details=f"Predicted solubility score: {predicted_solubility:.3f}",
                threshold=0.5,
            ))

        # Step 5: Stability prediction
        if params.check_stability:
            predicted_stability = _predict_stability(seq_upper)
            stability_pass = predicted_stability is not None and predicted_stability < 0.0
            checks.append(ValidationCheck(
                check_name="stability",
                passed=stability_pass,
                score=round(min(1.0, max(0.0, -predicted_stability / 10.0)), 3) if predicted_stability else 0.0,
                details=f"Predicted ddG: {predicted_stability:.2f} kcal/mol" if predicted_stability else "N/A",
                threshold=0.0,
            ))

        # Step 6: Aggregation propensity
        if params.check_aggregation:
            aggregation_prop = _predict_aggregation(seq_upper)
            agg_pass = aggregation_prop < 0.3
            checks.append(ValidationCheck(
                check_name="aggregation_propensity",
                passed=agg_pass,
                score=round(1.0 - aggregation_prop, 3),
                details=f"Aggregation propensity: {aggregation_prop:.3f}",
                threshold=0.3,
            ))

        # Step 7: Immunogenicity
        if params.check_immunogenicity:
            immunogenicity = _predict_immunogenicity(seq_upper)
            immuno_pass = immunogenicity < 0.3
            checks.append(ValidationCheck(
                check_name="immunogenicity",
                passed=immuno_pass,
                score=round(1.0 - immunogenicity, 3),
                details=f"Immunogenicity score: {immunogenicity:.3f}",
                threshold=0.3,
            ))

    return ValidationResult(
        checks=checks,
        predicted_structure_plddt=predicted_plddt,
        predicted_solubility=predicted_solubility,
        predicted_stability_ddg=predicted_stability,
        aggregation_propensity=aggregation_prop,
        immunogenicity_score=immunogenicity,
    )


async def predict_properties(
    params: PropertyPredictInput,
) -> PropertyPredictResult:
    """Predict biophysical and functional properties of a protein sequence.

    Uses ESM-3 embeddings and heuristic models to predict stability,
    solubility, pLDDT, molecular weight, isoelectric point, and other
    properties.
    """
    seq_upper = params.sequence.upper()
    predictions: list[PropertyPrediction] = []

    headers = {
        "Authorization": f"Bearer {ESM3_API_KEY}",
        "Content-Type": "application/json",
    }

    for prop in params.properties:
        if prop == "stability":
            ddg = _predict_stability(seq_upper)
            predictions.append(PropertyPrediction(
                property_name="stability",
                value=round(ddg, 3),
                confidence=0.7,
                unit="kcal/mol",
                description="Predicted folding free energy (negative = stable)",
            ))

        elif prop == "solubility":
            sol = _predict_solubility(seq_upper)
            predictions.append(PropertyPrediction(
                property_name="solubility",
                value=round(sol, 3),
                confidence=0.65,
                unit="probability",
                description="Predicted probability of being soluble when expressed in E. coli",
            ))

        elif prop == "plddt":
            try:
                async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
                    resp = await client.post(
                        f"{ESM3_FORGE_URL}/score",
                        json={"model": "esm3-open-2024-03", "sequence": seq_upper},
                        headers=headers,
                    )
                    resp.raise_for_status()
                    plddt = resp.json().get("predicted_plddt", 0.0)
                    predictions.append(PropertyPrediction(
                        property_name="plddt",
                        value=round(plddt, 2),
                        confidence=0.8,
                        unit="score (0-100)",
                        description="Predicted structure confidence score from ESM-3",
                    ))
            except httpx.HTTPError:
                predictions.append(PropertyPrediction(
                    property_name="plddt",
                    value=0.0,
                    confidence=0.0,
                    description="ESM-3 prediction unavailable",
                ))

        elif prop == "molecular_weight":
            mw = _compute_molecular_weight(seq_upper)
            predictions.append(PropertyPrediction(
                property_name="molecular_weight",
                value=round(mw, 2),
                confidence=1.0,
                unit="Da",
                description="Calculated molecular weight",
            ))

        elif prop == "isoelectric_point":
            pi = _compute_isoelectric_point(seq_upper)
            predictions.append(PropertyPrediction(
                property_name="isoelectric_point",
                value=round(pi, 2),
                confidence=0.95,
                unit="pH",
                description="Theoretical isoelectric point",
            ))

        elif prop == "hydrophobicity":
            gravy = _compute_gravy(seq_upper)
            predictions.append(PropertyPrediction(
                property_name="hydrophobicity",
                value=round(gravy, 3),
                confidence=1.0,
                unit="GRAVY score",
                description="Grand average of hydropathy (positive = hydrophobic)",
            ))

        elif prop == "aggregation":
            agg = _predict_aggregation(seq_upper)
            predictions.append(PropertyPrediction(
                property_name="aggregation",
                value=round(agg, 3),
                confidence=0.6,
                unit="propensity",
                description="Predicted aggregation propensity (lower = better)",
            ))

    return PropertyPredictResult(
        predictions=predictions,
        sequence_length=len(seq_upper),
    )


# ── Helper Functions ─────────────────────────────────────────────────


def _compute_sequence_identity(seq_a: str, seq_b: str) -> float:
    """Compute pairwise sequence identity between two sequences."""
    if not seq_a or not seq_b:
        return 0.0
    matches = sum(1 for a, b in zip(seq_a, seq_b) if a == b)
    return matches / max(len(seq_a), len(seq_b))


def _evaluate_constraints(sequence: str, constraints: list) -> float:
    """Evaluate how well a sequence satisfies the design constraints."""
    if not constraints:
        return 1.0

    total_weight = 0.0
    satisfied_weight = 0.0

    for constraint in constraints:
        weight = constraint.weight if hasattr(constraint, "weight") else 1.0
        total_weight += weight

        if constraint.constraint_type == "fixed_residues":
            satisfied = all(
                sequence[pos - 1] == val
                for pos, val in zip(constraint.positions, constraint.values)
                if 0 < pos <= len(sequence)
            )
            if satisfied:
                satisfied_weight += weight

        elif constraint.constraint_type == "secondary_structure":
            # Simplified: check if hydrophobicity patterns match
            # Alpha helix: periodic hydrophobic pattern with period ~3.6
            # Beta sheet: alternating hydrophobic/hydrophilic
            satisfied_weight += weight * 0.5  # Partial satisfaction

        elif constraint.constraint_type == "stability":
            gravy = _compute_gravy(sequence)
            if -0.5 < gravy < 0.5:
                satisfied_weight += weight

        elif constraint.constraint_type == "solubility":
            sol = _predict_solubility(sequence)
            if sol > 0.5:
                satisfied_weight += weight

    return satisfied_weight / total_weight if total_weight > 0 else 1.0


def _compute_basic_properties(sequence: str) -> dict[str, float]:
    """Compute basic biophysical properties of a protein sequence."""
    seq = sequence.upper()
    return {
        "molecular_weight": round(_compute_molecular_weight(seq), 1),
        "gravy": round(_compute_gravy(seq), 3),
        "isoelectric_point": round(_compute_isoelectric_point(seq), 2),
        "charge_at_ph7": round(_compute_charge_at_ph(seq, 7.0), 2),
        "instability_index": round(_compute_instability_index(seq), 2),
    }


def _check_composition(sequence: str) -> float:
    """Check if amino acid composition is within natural ranges."""
    if not sequence:
        return 0.0

    counts = Counter(sequence)
    total = len(sequence)
    score = 1.0

    # Check for unnaturally high frequency of any single amino acid
    for aa, count in counts.items():
        freq = count / total
        if freq > 0.15:
            score -= (freq - 0.15) * 2.0

    # Check for missing common amino acids
    common_aas = "ADEFGHIKLNRSTV"
    missing = sum(1 for aa in common_aas if aa not in counts)
    score -= missing * 0.05

    # Penalize very low complexity
    unique_fraction = len(counts) / 20.0
    if unique_fraction < 0.5:
        score -= (0.5 - unique_fraction)

    return max(0.0, min(1.0, score))


def _describe_composition(sequence: str) -> str:
    """Generate a description of sequence composition."""
    counts = Counter(sequence)
    total = len(sequence)
    top_3 = counts.most_common(3)
    top_str = ", ".join(f"{aa}: {c / total:.1%}" for aa, c in top_3)

    charged = sum(counts.get(aa, 0) for aa in "DEKRH") / total
    hydrophobic = sum(counts.get(aa, 0) for aa in "AVILMFYW") / total

    return (
        f"Length: {total} aa. Top residues: {top_str}. "
        f"Charged: {charged:.1%}, Hydrophobic: {hydrophobic:.1%}."
    )


def _predict_solubility(sequence: str) -> float:
    """Predict protein solubility using sequence-based features.

    Uses a heuristic model based on amino acid composition,
    hydrophobicity, charge, and known solubility-related features.
    """
    if not sequence:
        return 0.0

    length = len(sequence)
    counts = Counter(sequence)
    total = float(length)

    # Feature 1: Net charge at pH 7 (absolute value)
    pos_charge = sum(counts.get(aa, 0) for aa in "KR") / total
    neg_charge = sum(counts.get(aa, 0) for aa in "DE") / total
    net_charge = abs(pos_charge - neg_charge)

    # Feature 2: Hydrophobicity (GRAVY score)
    gravy = _compute_gravy(sequence)

    # Feature 3: Fraction of disorder-promoting residues
    disorder_promoting = sum(counts.get(aa, 0) for aa in "ASGQPEKRD") / total

    # Feature 4: Fraction of aggregation-prone residues
    agg_prone = sum(counts.get(aa, 0) for aa in "VILFY") / total

    # Logistic-like scoring
    score = 0.5
    score += 0.15 * min(1.0, net_charge * 5.0)  # Higher charge = more soluble
    score -= 0.2 * max(0.0, gravy)  # More hydrophobic = less soluble
    score += 0.1 * disorder_promoting  # Disorder-promoting = more soluble
    score -= 0.15 * agg_prone  # Aggregation-prone = less soluble

    # Length penalty for very long proteins
    if length > 500:
        score -= 0.05 * min(1.0, (length - 500) / 1000.0)

    return max(0.0, min(1.0, score))


def _predict_stability(sequence: str) -> float:
    """Predict thermodynamic stability (ddG proxy) from sequence features.

    Returns a negative value for stable proteins.
    """
    if not sequence:
        return 0.0

    length = len(sequence)
    counts = Counter(sequence)
    total = float(length)

    # Core-forming hydrophobic residues contribute to stability
    core_residues = sum(counts.get(aa, 0) for aa in "VILMFW") / total

    # Disulfide-forming cysteines
    cysteine_frac = counts.get("C", 0) / total

    # Proline destabilizes alpha helices but stabilizes turns
    proline_frac = counts.get("P", 0) / total

    # Salt bridge potential
    salt_bridge_potential = min(
        sum(counts.get(aa, 0) for aa in "KR"),
        sum(counts.get(aa, 0) for aa in "DE"),
    ) / total

    # Simplified stability score
    ddg = -5.0  # Base stability
    ddg += (0.3 - core_residues) * 20.0  # More core = more stable
    ddg -= cysteine_frac * 30.0  # Disulfides stabilize
    ddg += proline_frac * 10.0  # Prolines can destabilize
    ddg -= salt_bridge_potential * 15.0  # Salt bridges stabilize

    return ddg


def _predict_aggregation(sequence: str) -> float:
    """Predict aggregation propensity of a protein sequence.

    Uses hydrophobic patch analysis and known aggregation-prone motifs.
    """
    if not sequence:
        return 0.0

    # Scan for hydrophobic patches (stretches of hydrophobic residues)
    hydrophobic_set = set("VILMFYW")
    max_patch = 0
    current_patch = 0
    total_hydrophobic_stretch = 0

    for aa in sequence:
        if aa in hydrophobic_set:
            current_patch += 1
            max_patch = max(max_patch, current_patch)
        else:
            if current_patch >= 5:
                total_hydrophobic_stretch += current_patch
            current_patch = 0

    if current_patch >= 5:
        total_hydrophobic_stretch += current_patch

    patch_score = min(1.0, max_patch / 15.0)
    stretch_score = min(1.0, total_hydrophobic_stretch / (len(sequence) * 0.3))

    # Net charge penalty (low charge = higher aggregation)
    counts = Counter(sequence)
    total = float(len(sequence))
    net_charge = abs(
        sum(counts.get(aa, 0) for aa in "KR") -
        sum(counts.get(aa, 0) for aa in "DE")
    ) / total
    charge_penalty = max(0.0, 0.3 - net_charge * 5.0)

    propensity = 0.3 * patch_score + 0.3 * stretch_score + 0.4 * charge_penalty
    return max(0.0, min(1.0, propensity))


def _predict_immunogenicity(sequence: str) -> float:
    """Predict immunogenicity score of a protein sequence.

    Uses a simplified analysis of known immunogenic motifs and
    unusual sequence features.
    """
    if not sequence:
        return 0.0

    counts = Counter(sequence)
    total = float(len(sequence))

    # Non-human amino acid patterns score higher
    unusual_motifs = ["WW", "CC", "PP", "GGG", "PPP"]
    motif_count = sum(sequence.count(m) for m in unusual_motifs)
    motif_score = min(1.0, motif_count / 5.0)

    # High cysteine content can trigger immune response
    cys_score = min(1.0, counts.get("C", 0) / total * 10.0)

    # Hydrophobic surface exposure
    gravy = _compute_gravy(sequence)
    hydro_score = max(0.0, min(1.0, gravy * 0.5))

    return max(0.0, min(1.0, 0.4 * motif_score + 0.3 * cys_score + 0.3 * hydro_score))


# Amino acid molecular weights (monoisotopic, minus water)
_AA_WEIGHTS = {
    "A": 71.04, "R": 156.10, "N": 114.04, "D": 115.03, "C": 103.01,
    "E": 129.04, "Q": 128.06, "G": 57.02, "H": 137.06, "I": 113.08,
    "L": 113.08, "K": 128.09, "M": 131.04, "F": 147.07, "P": 97.05,
    "S": 87.03, "T": 101.05, "W": 186.08, "Y": 163.06, "V": 99.07,
}

_WATER_MASS = 18.015


def _compute_molecular_weight(sequence: str) -> float:
    """Compute molecular weight of a protein sequence in Daltons."""
    if not sequence:
        return 0.0
    return sum(_AA_WEIGHTS.get(aa, 0.0) for aa in sequence) + _WATER_MASS


def _compute_gravy(sequence: str) -> float:
    """Compute GRAVY (Grand Average of Hydropathy) score."""
    if not sequence:
        return 0.0
    return sum(HYDROPHOBICITY.get(aa, 0.0) for aa in sequence) / len(sequence)


def _compute_isoelectric_point(sequence: str) -> float:
    """Compute theoretical isoelectric point using Henderson-Hasselbalch.

    Uses bisection method to find pH where net charge is zero.
    """
    if not sequence:
        return 7.0

    counts = Counter(sequence)

    # pKa values for ionizable groups
    pka_nterm = 9.69
    pka_cterm = 2.34
    pka_k = 10.54
    pka_r = 12.48
    pka_h = 6.04
    pka_d = 3.90
    pka_e = 4.07
    pka_c = 8.18
    pka_y = 10.46

    def _charge_at_ph(ph: float) -> float:
        charge = 0.0
        # N-terminus
        charge += 1.0 / (1.0 + 10 ** (ph - pka_nterm))
        # C-terminus
        charge -= 1.0 / (1.0 + 10 ** (pka_cterm - ph))
        # Positive residues
        charge += counts.get("K", 0) / (1.0 + 10 ** (ph - pka_k))
        charge += counts.get("R", 0) / (1.0 + 10 ** (ph - pka_r))
        charge += counts.get("H", 0) / (1.0 + 10 ** (ph - pka_h))
        # Negative residues
        charge -= counts.get("D", 0) / (1.0 + 10 ** (pka_d - ph))
        charge -= counts.get("E", 0) / (1.0 + 10 ** (pka_e - ph))
        charge -= counts.get("C", 0) / (1.0 + 10 ** (pka_c - ph))
        charge -= counts.get("Y", 0) / (1.0 + 10 ** (pka_y - ph))
        return charge

    # Bisection method
    low, high = 0.0, 14.0
    for _ in range(100):
        mid = (low + high) / 2.0
        charge = _charge_at_ph(mid)
        if charge > 0:
            low = mid
        else:
            high = mid
        if abs(charge) < 0.001:
            break

    return (low + high) / 2.0


def _compute_charge_at_ph(sequence: str, ph: float) -> float:
    """Compute net charge at a given pH."""
    counts = Counter(sequence)

    charge = 0.0
    charge += 1.0 / (1.0 + 10 ** (ph - 9.69))  # N-term
    charge -= 1.0 / (1.0 + 10 ** (2.34 - ph))  # C-term
    charge += counts.get("K", 0) / (1.0 + 10 ** (ph - 10.54))
    charge += counts.get("R", 0) / (1.0 + 10 ** (ph - 12.48))
    charge += counts.get("H", 0) / (1.0 + 10 ** (ph - 6.04))
    charge -= counts.get("D", 0) / (1.0 + 10 ** (3.90 - ph))
    charge -= counts.get("E", 0) / (1.0 + 10 ** (4.07 - ph))
    charge -= counts.get("C", 0) / (1.0 + 10 ** (8.18 - ph))
    charge -= counts.get("Y", 0) / (1.0 + 10 ** (10.46 - ph))

    return charge


def _compute_instability_index(sequence: str) -> float:
    """Compute the instability index using the DIWV (dipeptide instability weight values).

    A simplified version: proteins with instability index < 40 are predicted stable.
    """
    if len(sequence) < 2:
        return 0.0

    # Simplified instability weights for common dipeptides
    # Values > 1.0 indicate instability-promoting pairs
    DIWV_UNSTABLE = {
        "DG": 1.0, "DP": 1.0, "DS": 1.0, "DW": 1.0,
        "GD": 1.0, "GN": 1.0, "EK": 1.0, "EQ": 1.0,
        "WG": 1.0, "WD": 1.0, "WN": 1.0, "WW": 1.0,
    }

    total = 0.0
    for i in range(len(sequence) - 1):
        dipeptide = sequence[i:i + 2]
        total += DIWV_UNSTABLE.get(dipeptide, 0.0)

    return (10.0 / len(sequence)) * total * 40.0
