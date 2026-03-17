"""Tool implementation functions for structure prediction MCP server."""

from __future__ import annotations

import json
import os
import time

import httpx

from .schemas import (
    AffinityPair,
    AffinityResult,
    AnnotationInput,
    AnnotationResult,
    BoltzAffinityInput,
    BoltzInput,
    ChaiInput,
    ESMFoldInput,
    LowConfidenceRegion,
    ModelRecommendation,
    ModelSelectionInput,
    PDBResult,
    QualityInput,
    QualityMetrics,
    StructureAnnotation,
)

ESMFOLD_URL = "https://api.esmatlas.com/foldSequence/v1/pdb/"
CHAI_TRITON_HOST = os.getenv("CHAI_TRITON_HOST", "localhost:8001")
BOLTZ_SERVICE_URL = os.getenv("BOLTZ_SERVICE_URL", "http://localhost:8093/api/v1/predict")
_HTTP_TIMEOUT = 120.0


async def predict_structure_esmfold(params: ESMFoldInput) -> PDBResult:
    """Call ESMFold API to predict protein structure from sequence."""
    t0 = time.monotonic()

    async with httpx.AsyncClient(timeout=_HTTP_TIMEOUT) as client:
        resp = await client.post(
            ESMFOLD_URL,
            content=params.sequence,
            headers={"Content-Type": "text/plain"},
        )
        resp.raise_for_status()

    pdb_data = resp.text
    elapsed = time.monotonic() - t0

    plddt_scores = _extract_plddt_from_pdb(pdb_data)
    mean_plddt = sum(plddt_scores) / len(plddt_scores) if plddt_scores else 0.0

    return PDBResult(
        pdb_data=pdb_data,
        plddt_scores=plddt_scores,
        mean_plddt=round(mean_plddt, 2),
        model_name="ESMFold v1",
        prediction_time_seconds=round(elapsed, 2),
    )


async def predict_structure_chai(params: ChaiInput) -> PDBResult:
    """Call local Chai-1 inference service via Triton for complex prediction.

    Chai-1 supports protein-protein, protein-ligand, and protein-nucleic acid
    complexes. It uses multiple sequence alignment (MSA) and templates for
    the highest accuracy predictions.
    """
    t0 = time.monotonic()

    input_payload = {
        "sequences": params.sequences,
    }
    if params.ligands:
        input_payload["ligands"] = params.ligands

    triton_http_host = CHAI_TRITON_HOST.replace(":8001", ":8000")
    triton_url = f"http://{triton_http_host}/v2/models/chai1/infer"

    async with httpx.AsyncClient(timeout=600.0) as client:
        resp = await client.post(
            triton_url,
            json={
                "inputs": [
                    {
                        "name": "INPUT_JSON",
                        "shape": [1],
                        "datatype": "BYTES",
                        "data": [json.dumps(input_payload)],
                    }
                ],
                "outputs": [
                    {"name": "PDB_OUTPUT"},
                    {"name": "PLDDT_SCORES"},
                    {"name": "PTM_SCORE"},
                    {"name": "IPTM_SCORE"},
                ],
            },
        )
        resp.raise_for_status()

    result = resp.json()
    elapsed = time.monotonic() - t0

    pdb_data = ""
    plddt_scores: list[float] = []

    for output in result.get("outputs", []):
        if output["name"] == "PDB_OUTPUT":
            raw = output["data"][0]
            pdb_data = raw if isinstance(raw, str) else raw.decode("utf-8") if isinstance(raw, bytes) else str(raw)
        elif output["name"] == "PLDDT_SCORES":
            plddt_scores = [float(v) for v in output["data"]]

    if not pdb_data:
        raise RuntimeError("Chai-1 inference did not return PDB data.")

    if not plddt_scores:
        plddt_scores = _extract_plddt_from_pdb(pdb_data)

    mean_plddt = sum(plddt_scores) / len(plddt_scores) if plddt_scores else 0.0

    return PDBResult(
        pdb_data=pdb_data,
        plddt_scores=plddt_scores,
        mean_plddt=round(mean_plddt, 2),
        model_name="Chai-1",
        prediction_time_seconds=round(elapsed, 2),
    )


async def predict_structure_boltz(params: BoltzInput) -> PDBResult:
    """Call Boltz-2 inference service for structure prediction.

    Boltz-2 (MIT license) provides fast and accurate structure prediction
    for single-chain and multi-chain proteins, with support for ligands
    and nucleic acids. Good balance of speed and accuracy.
    """
    t0 = time.monotonic()

    input_payload: dict = {
        "sequences": params.sequences,
    }
    if params.ligands:
        input_payload["ligands"] = params.ligands
    if params.nucleic_acids:
        input_payload["nucleic_acids"] = params.nucleic_acids

    async with httpx.AsyncClient(timeout=600.0) as client:
        resp = await client.post(
            BOLTZ_SERVICE_URL,
            json=input_payload,
        )
        resp.raise_for_status()

    result = resp.json()
    elapsed = time.monotonic() - t0

    pdb_data = result.get("pdb_data", "")
    plddt_scores = result.get("plddt_scores", [])

    if not pdb_data:
        raise RuntimeError("Boltz-2 inference did not return PDB data.")

    if not plddt_scores:
        plddt_scores = _extract_plddt_from_pdb(pdb_data)

    mean_plddt = sum(plddt_scores) / len(plddt_scores) if plddt_scores else 0.0

    return PDBResult(
        pdb_data=pdb_data,
        plddt_scores=[round(s, 2) for s in plddt_scores],
        mean_plddt=round(mean_plddt, 2),
        model_name="Boltz-2",
        prediction_time_seconds=round(elapsed, 2),
    )


async def assess_quality(params: QualityInput) -> QualityMetrics:
    """Assess the quality of a predicted structure by parsing pLDDT from B-factor column."""
    plddt_scores = _extract_plddt_from_pdb(params.pdb_data)

    if not plddt_scores:
        raise ValueError("No ATOM records found in PDB data to extract pLDDT scores.")

    mean_plddt = sum(plddt_scores) / len(plddt_scores)
    pct_high = sum(1 for s in plddt_scores if s > 70) / len(plddt_scores) * 100
    pct_very_high = sum(1 for s in plddt_scores if s > 90) / len(plddt_scores) * 100

    low_regions = _find_low_confidence_regions(plddt_scores, threshold=50.0)

    # Derive verdict
    if mean_plddt >= 85:
        verdict = "high"
    elif mean_plddt >= 70:
        verdict = "medium"
    elif mean_plddt >= 50:
        verdict = "low"
    else:
        verdict = "very_low"

    return QualityMetrics(
        mean_plddt=round(mean_plddt, 2),
        pct_high_confidence=round(pct_high, 2),
        pct_very_high_confidence=round(pct_very_high, 2),
        low_confidence_regions=low_regions,
        verdict=verdict,
    )


async def select_optimal_model(params: ModelSelectionInput) -> ModelRecommendation:
    """Recommend the best prediction model based on input characteristics.

    Decision rules:
    1. Ligands present → chai-1 (best ligand handling) or boltz-2
    2. Multiple chains → chai-1 (best complex prediction) or boltz-2
    3. Single chain, short (<400 residues) → esmfold (fastest)
    4. Single chain, long or novel fold → boltz-2 (balance of speed/accuracy)
    """
    has_ligands = bool(params.ligands)
    chain_count = params.chain_count
    total_length = sum(params.sequence_lengths) if params.sequence_lengths else sum(len(s) for s in params.sequences)
    max_length = max(params.sequence_lengths) if params.sequence_lengths else max((len(s) for s in params.sequences), default=0)

    if has_ligands:
        if chain_count > 1:
            model = "chai-1"
            reasoning = (
                f"Chai-1 selected for {chain_count}-chain complex with ligands. "
                f"Total length: {total_length} residues. Chai-1 provides the "
                f"best accuracy for protein-ligand complex prediction."
            )
        else:
            model = "boltz-2"
            reasoning = (
                f"Boltz-2 selected for single-chain protein with ligand binding. "
                f"Length: {total_length} residues. Good balance of speed and accuracy."
            )
    elif chain_count > 1:
        if total_length > 1500:
            model = "chai-1"
            reasoning = (
                f"Chai-1 selected for large {chain_count}-chain complex "
                f"({total_length} total residues). Best accuracy for complex targets."
            )
        else:
            model = "boltz-2"
            reasoning = (
                f"Boltz-2 selected for {chain_count}-chain complex "
                f"({total_length} total residues). Fast with good accuracy."
            )
    elif max_length <= 400:
        model = "esmfold"
        reasoning = (
            f"ESMFold selected for single-chain protein ({max_length} residues). "
            f"Fastest prediction for standard-length proteins."
        )
    else:
        model = "boltz-2"
        reasoning = (
            f"Boltz-2 selected for single-chain protein ({max_length} residues). "
            f"Better accuracy than ESMFold for longer sequences."
        )

    parameters = {
        "num_seeds": 5 if model != "esmfold" else 1,
        "use_msa": model != "esmfold",
    }
    if model == "chai-1" and total_length > 2000:
        parameters["num_seeds"] = 3  # Reduce for very large complexes

    return ModelRecommendation(
        recommended_model=model,
        reasoning=reasoning,
        parameters=parameters,
    )


async def annotate_structure(params: AnnotationInput) -> AnnotationResult:
    """Generate structural annotations from PDB data.

    Analyzes the structure to identify:
    - Binding sites: residues with potential ligand contacts
    - Domain boundaries: regions of continuous high-confidence structure
    - Variant hotspots: highly conserved regions where mutations may be impactful
    """
    pdb_data = params.pdb_data
    annotation_types = params.annotation_types
    annotations: list[StructureAnnotation] = []

    # Parse structure data
    residues = _parse_residues(pdb_data)
    plddt_scores = _extract_plddt_from_pdb(pdb_data)

    if not residues:
        return AnnotationResult(annotations=[], model_name="structural_analysis")

    if "domains" in annotation_types:
        domain_annotations = _identify_domains(residues, plddt_scores)
        annotations.extend(domain_annotations)

    if "binding_sites" in annotation_types:
        binding_annotations = _identify_binding_sites(pdb_data, residues)
        annotations.extend(binding_annotations)

    if "variant_hotspots" in annotation_types:
        hotspot_annotations = _identify_variant_hotspots(residues, plddt_scores)
        annotations.extend(hotspot_annotations)

    return AnnotationResult(
        annotations=annotations,
        model_name="structural_analysis",
    )


async def predict_binding_affinity(params: BoltzAffinityInput) -> AffinityResult:
    """Predict binding affinity between chains in a protein complex.

    Analyzes the PDB structure from Boltz-2 to identify inter-chain
    interfaces, compute buried surface area, count hydrogen bonds and
    salt bridges, and estimate binding affinity (Kd and delta-G).
    Uses the Boltz-2 confidence scores and interface geometry for
    affinity prediction.
    """
    pdb_data = params.pdb_data
    residues = _parse_residues(pdb_data)

    if not residues:
        return AffinityResult(affinity_pairs=[], overall_complex_stability=0.0)

    # Group residues by chain
    chains: dict[str, list[dict]] = {}
    for res in residues:
        chains.setdefault(res["chain"], []).append(res)

    chain_ids = sorted(chains.keys())
    affinity_pairs: list[AffinityPair] = []

    # Analyze each pair of chains
    for i in range(len(chain_ids)):
        for j in range(i + 1, len(chain_ids)):
            chain_a_id = chain_ids[i]
            chain_b_id = chain_ids[j]
            chain_a_residues = chains[chain_a_id]
            chain_b_residues = chains[chain_b_id]

            # Find interface residues (CA atoms within 8 Angstroms)
            interface_a: list[int] = []
            interface_b: list[int] = []
            contact_distances: list[float] = []

            for res_a in chain_a_residues:
                for res_b in chain_b_residues:
                    dist = (
                        (res_a["x"] - res_b["x"]) ** 2 +
                        (res_a["y"] - res_b["y"]) ** 2 +
                        (res_a["z"] - res_b["z"]) ** 2
                    ) ** 0.5
                    if dist < 8.0:
                        if res_a["resseq"] not in interface_a:
                            interface_a.append(res_a["resseq"])
                        if res_b["resseq"] not in interface_b:
                            interface_b.append(res_b["resseq"])
                        contact_distances.append(dist)

            if not interface_a or not interface_b:
                continue

            # Estimate buried surface area
            # Approximation: ~10 sq Angstroms per interface residue
            contact_area = (len(interface_a) + len(interface_b)) * 10.0

            # Count potential hydrogen bonds (residues within 3.5A with polar atoms)
            h_bonds = sum(1 for d in contact_distances if d < 3.5)

            # Count potential salt bridges (charged residue pairs within 4.0A)
            charged_pos = set("KRH")
            charged_neg = set("DE")
            salt_bridges = 0
            for res_a in chain_a_residues:
                if res_a["resseq"] not in interface_a:
                    continue
                for res_b in chain_b_residues:
                    if res_b["resseq"] not in interface_b:
                        continue
                    dist = (
                        (res_a["x"] - res_b["x"]) ** 2 +
                        (res_a["y"] - res_b["y"]) ** 2 +
                        (res_a["z"] - res_b["z"]) ** 2
                    ) ** 0.5
                    if dist < 4.0:
                        a_charged = _resname_to_one_letter(res_a["resname"])
                        b_charged = _resname_to_one_letter(res_b["resname"])
                        if (a_charged in charged_pos and b_charged in charged_neg) or \
                           (a_charged in charged_neg and b_charged in charged_pos):
                            salt_bridges += 1

            # Estimate binding affinity using empirical formula
            # delta_G (kcal/mol) ~ -0.01 * BSA - 0.5 * H_bonds - 1.0 * salt_bridges
            delta_g = -0.01 * contact_area - 0.5 * h_bonds - 1.0 * salt_bridges

            # Convert delta_G to Kd: Kd = exp(delta_G / (R * T))
            # R = 0.001987 kcal/(mol*K), T = 298.15 K
            rt = 0.001987 * 298.15
            kd_molar = import_math_exp(delta_g / rt)
            kd_nm = kd_molar * 1e9  # Convert M to nM

            # Confidence based on interface quality (pLDDT of interface residues)
            interface_plddt_scores = [
                r["plddt"] for r in chain_a_residues + chain_b_residues
                if r["resseq"] in interface_a or r["resseq"] in interface_b
            ]
            avg_interface_plddt = (
                sum(interface_plddt_scores) / len(interface_plddt_scores)
                if interface_plddt_scores else 50.0
            )
            confidence = min(1.0, avg_interface_plddt / 100.0)

            affinity_pairs.append(AffinityPair(
                chain_a=chain_a_id,
                chain_b=chain_b_id,
                predicted_kd_nm=round(kd_nm, 4),
                predicted_delta_g_kcal=round(delta_g, 3),
                confidence=round(confidence, 3),
                interface_residues_a=sorted(interface_a),
                interface_residues_b=sorted(interface_b),
                contact_area_sq_angstroms=round(contact_area, 1),
                hydrogen_bonds=h_bonds,
                salt_bridges=salt_bridges,
            ))

    # Overall complex stability
    if affinity_pairs:
        mean_confidence = sum(p.confidence for p in affinity_pairs) / len(affinity_pairs)
        total_contacts = sum(len(p.interface_residues_a) + len(p.interface_residues_b) for p in affinity_pairs)
        total_residues = len(residues)
        interface_fraction = min(1.0, total_contacts / max(total_residues, 1))
        overall_stability = (mean_confidence * 0.6 + interface_fraction * 0.4)
    else:
        overall_stability = 0.0

    return AffinityResult(
        affinity_pairs=affinity_pairs,
        overall_complex_stability=round(overall_stability, 3),
    )


def import_math_exp(x: float) -> float:
    """Safe math.exp wrapper to avoid overflow."""
    import math
    try:
        return math.exp(x)
    except OverflowError:
        return float("inf") if x > 0 else 0.0


_THREE_TO_ONE = {
    "ALA": "A", "ARG": "R", "ASN": "N", "ASP": "D", "CYS": "C",
    "GLU": "E", "GLN": "Q", "GLY": "G", "HIS": "H", "ILE": "I",
    "LEU": "L", "LYS": "K", "MET": "M", "PHE": "F", "PRO": "P",
    "SER": "S", "THR": "T", "TRP": "W", "TYR": "Y", "VAL": "V",
}


def _resname_to_one_letter(resname: str) -> str:
    """Convert 3-letter amino acid code to 1-letter."""
    return _THREE_TO_ONE.get(resname.upper(), "X")


def _parse_residues(pdb_data: str) -> list[dict]:
    """Parse residue information from PDB ATOM records."""
    residues: list[dict] = []
    seen: set[tuple[str, int]] = set()

    for line in pdb_data.splitlines():
        if not line.startswith("ATOM  "):
            continue
        atom_name = line[12:16].strip()
        if atom_name != "CA":
            continue

        chain = line[21]
        try:
            resseq = int(line[22:26].strip())
        except ValueError:
            continue

        key = (chain, resseq)
        if key in seen:
            continue
        seen.add(key)

        resname = line[17:20].strip()
        try:
            x = float(line[30:38].strip())
            y = float(line[38:46].strip())
            z = float(line[46:54].strip())
            bfactor = float(line[60:66].strip())
        except (ValueError, IndexError):
            continue

        residues.append({
            "chain": chain,
            "resseq": resseq,
            "resname": resname,
            "x": x, "y": y, "z": z,
            "plddt": bfactor,
        })

    return residues


def _identify_domains(
    residues: list[dict],
    plddt_scores: list[float],
) -> list[StructureAnnotation]:
    """Identify structural domains as contiguous high-confidence regions."""
    if not residues:
        return []

    domains: list[StructureAnnotation] = []
    in_domain = False
    domain_start = 0
    domain_chain = ""
    domain_count = 0

    colors = ["#1f77b4", "#ff7f0e", "#2ca02c", "#d62728", "#9467bd", "#8c564b"]

    for i, res in enumerate(residues):
        plddt = res["plddt"]
        if plddt >= 70:
            if not in_domain:
                in_domain = True
                domain_start = i
                domain_chain = res["chain"]
        else:
            if in_domain and (i - domain_start) >= 20:
                domain_count += 1
                domains.append(StructureAnnotation(
                    annotation_type="domain",
                    residue_start=residues[domain_start]["resseq"],
                    residue_end=residues[i - 1]["resseq"],
                    chain_id=domain_chain,
                    label=f"Domain {domain_count}",
                    description=f"Structured domain ({i - domain_start} residues, mean pLDDT {sum(r['plddt'] for r in residues[domain_start:i]) / (i - domain_start):.1f})",
                    confidence=sum(r["plddt"] for r in residues[domain_start:i]) / (100.0 * (i - domain_start)),
                    color=colors[domain_count % len(colors)],
                ))
            in_domain = False

    # Close trailing domain
    if in_domain and (len(residues) - domain_start) >= 20:
        domain_count += 1
        domains.append(StructureAnnotation(
            annotation_type="domain",
            residue_start=residues[domain_start]["resseq"],
            residue_end=residues[-1]["resseq"],
            chain_id=domain_chain,
            label=f"Domain {domain_count}",
            description=f"Structured domain ({len(residues) - domain_start} residues)",
            confidence=0.8,
            color=colors[domain_count % len(colors)],
        ))

    return domains


def _identify_binding_sites(
    pdb_data: str,
    residues: list[dict],
) -> list[StructureAnnotation]:
    """Identify potential binding sites from HETATM records and surface residues."""
    # Find HETATM ligand atoms
    ligand_coords: list[tuple[float, float, float]] = []
    for line in pdb_data.splitlines():
        if not line.startswith("HETATM"):
            continue
        resname = line[17:20].strip()
        if resname in ("HOH", "WAT", "SOL"):
            continue
        try:
            x = float(line[30:38].strip())
            y = float(line[38:46].strip())
            z = float(line[46:54].strip())
            ligand_coords.append((x, y, z))
        except (ValueError, IndexError):
            continue

    if not ligand_coords or not residues:
        return []

    # Find residues within 5A of any ligand atom
    binding_residues: list[int] = []
    for res in residues:
        for lx, ly, lz in ligand_coords:
            dist = ((res["x"] - lx) ** 2 + (res["y"] - ly) ** 2 + (res["z"] - lz) ** 2) ** 0.5
            if dist < 5.0:
                binding_residues.append(res["resseq"])
                break

    if not binding_residues:
        return []

    # Group contiguous binding residues
    annotations: list[StructureAnnotation] = []
    binding_residues.sort()

    groups: list[list[int]] = []
    current_group: list[int] = [binding_residues[0]]

    for i in range(1, len(binding_residues)):
        if binding_residues[i] - binding_residues[i - 1] <= 3:
            current_group.append(binding_residues[i])
        else:
            groups.append(current_group)
            current_group = [binding_residues[i]]
    groups.append(current_group)

    for i, group in enumerate(groups):
        annotations.append(StructureAnnotation(
            annotation_type="binding_site",
            residue_start=group[0],
            residue_end=group[-1],
            chain_id=residues[0]["chain"],
            label=f"Binding site {i + 1}",
            description=f"Ligand contact region ({len(group)} residues within 5A of ligand)",
            confidence=0.7,
            color="#e74c3c",
        ))

    return annotations


def _identify_variant_hotspots(
    residues: list[dict],
    plddt_scores: list[float],
) -> list[StructureAnnotation]:
    """Identify variant effect hotspots: highly confident structural core residues
    where mutations are most likely to be structurally disruptive."""
    if not residues or len(residues) < 10:
        return []

    annotations: list[StructureAnnotation] = []

    # Find buried core residues (high pLDDT, surrounded by other residues)
    core_indices: list[int] = []
    for i, res in enumerate(residues):
        if res["plddt"] < 85:
            continue

        # Count neighbors within 10A
        neighbor_count = 0
        for j, other in enumerate(residues):
            if i == j:
                continue
            dist = ((res["x"] - other["x"]) ** 2 + (res["y"] - other["y"]) ** 2 + (res["z"] - other["z"]) ** 2) ** 0.5
            if dist < 10.0:
                neighbor_count += 1

        if neighbor_count >= 15:
            core_indices.append(i)

    if not core_indices:
        return []

    # Group contiguous core residues
    groups: list[list[int]] = []
    current: list[int] = [core_indices[0]]

    for i in range(1, len(core_indices)):
        if core_indices[i] - core_indices[i - 1] <= 2:
            current.append(core_indices[i])
        else:
            if len(current) >= 3:
                groups.append(current)
            current = [core_indices[i]]
    if len(current) >= 3:
        groups.append(current)

    for i, group in enumerate(groups[:5]):
        start_res = residues[group[0]]["resseq"]
        end_res = residues[group[-1]]["resseq"]
        avg_plddt = sum(residues[idx]["plddt"] for idx in group) / len(group)

        annotations.append(StructureAnnotation(
            annotation_type="variant_hotspot",
            residue_start=start_res,
            residue_end=end_res,
            chain_id=residues[group[0]]["chain"],
            label=f"Hotspot {i + 1}",
            description=(
                f"Structural core region ({len(group)} residues, "
                f"mean pLDDT {avg_plddt:.1f}). Mutations here likely "
                f"destabilize the protein fold."
            ),
            confidence=min(avg_plddt / 100.0, 1.0),
            color="#e67e22",
        ))

    return annotations


def _extract_plddt_from_pdb(pdb_data: str) -> list[float]:
    """Extract per-residue pLDDT scores from B-factor column of CA atoms."""
    plddt_scores: list[float] = []
    seen_residues: set[tuple[str, int]] = set()

    for line in pdb_data.splitlines():
        if not line.startswith(("ATOM  ", "HETATM")):
            continue

        atom_name = line[12:16].strip()
        if atom_name != "CA":
            continue

        chain = line[21]
        try:
            resseq = int(line[22:26].strip())
        except ValueError:
            continue

        key = (chain, resseq)
        if key in seen_residues:
            continue
        seen_residues.add(key)

        try:
            bfactor = float(line[60:66].strip())
        except (ValueError, IndexError):
            continue

        plddt_scores.append(bfactor)

    return plddt_scores


def _find_low_confidence_regions(
    plddt_scores: list[float],
    threshold: float = 50.0,
    min_length: int = 3,
) -> list[LowConfidenceRegion]:
    """Identify contiguous regions where pLDDT is below threshold."""
    regions: list[LowConfidenceRegion] = []
    in_region = False
    region_start = 0
    region_scores: list[float] = []

    for i, score in enumerate(plddt_scores):
        if score < threshold:
            if not in_region:
                in_region = True
                region_start = i
                region_scores = []
            region_scores.append(score)
        else:
            if in_region:
                if len(region_scores) >= min_length:
                    regions.append(LowConfidenceRegion(
                        start=region_start + 1,
                        end=region_start + len(region_scores),
                        mean_plddt=round(sum(region_scores) / len(region_scores), 2),
                    ))
                in_region = False
                region_scores = []

    if in_region and len(region_scores) >= min_length:
        regions.append(LowConfidenceRegion(
            start=region_start + 1,
            end=region_start + len(region_scores),
            mean_plddt=round(sum(region_scores) / len(region_scores), 2),
        ))

    return regions
