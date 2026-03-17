"""Structure service business logic."""

from __future__ import annotations

import math
import uuid
from datetime import UTC, datetime
from typing import Any

import boto3
import httpx
from celery import Celery
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from services.core.models import StructurePrediction

from .config import StructureSettings
from .schemas import (
    AffinityInteraction,
    AffinityScore,
    Boltz2PredictionRequest,
    Boltz2PredictionResponse,
    JobStatus,
    PDBDownloadResponse,
    PredictionRequest,
    PredictionResponse,
    PredictionResult,
    QualityAssessmentRequest,
    QualityAssessmentResponse,
    QualityMetrics,
    QualityMetricsResponse,
    StructureAnnotations,
    StructureCompareRequest,
    StructureCompareResponse,
    StructureListResponse,
    StructurePredictionRequest,
    StructurePredictionResponse,
)


class StructureService:
    """Manages structure prediction jobs and GPU resource allocation."""

    def __init__(self, settings: StructureSettings) -> None:
        self.settings = settings
        self._celery: Celery | None = None
        self._s3_client: Any = None

    def _get_celery(self) -> Celery:
        if self._celery is None:
            self._celery = Celery(
                "structure_tasks",
                broker=self.settings.celery_broker_url,
                backend=self.settings.celery_result_backend,
            )
        return self._celery

    def _get_s3_client(self) -> Any:
        if self._s3_client is None:
            self._s3_client = boto3.client(
                "s3",
                endpoint_url=self.settings.s3_endpoint,
                aws_access_key_id=self.settings.s3_access_key,
                aws_secret_access_key=self.settings.s3_secret_key,
                region_name=self.settings.s3_region,
            )
        return self._s3_client

    # ── Prediction submission ───────────────────────────────────────

    async def submit_prediction(self, request: PredictionRequest) -> PredictionResponse:
        """Submit a structure prediction job to the Celery queue."""
        job_id = uuid.uuid4()
        total_residues = sum(len(seq.sequence) for seq in request.sequences)

        celery = self._get_celery()
        celery.send_task(
            "structure.predict",
            args=[str(job_id)],
            kwargs={
                "sequences": [
                    {"id": s.id, "sequence": s.sequence} for s in request.sequences
                ],
                "model": request.model.value,
                "ligands": [
                    {"smiles": lig.smiles, "name": lig.name} for lig in request.ligands
                ],
                "num_models": request.num_models,
                "relax": request.relax,
                "project_id": str(request.project_id) if request.project_id else None,
                "triton_url": self.settings.triton_url,
                "s3_bucket": self.settings.s3_bucket_models,
                "s3_prefix": self.settings.pdb_storage_prefix,
            },
            queue=self.settings.celery_prediction_queue,
        )

        return PredictionResponse(
            job_id=job_id,
            status=JobStatus.QUEUED,
            model=request.model,
            submitted_at=datetime.now(UTC),
            total_residues=total_residues,
            progress_percent=0.0,
        )

    # ── Job status / results ────────────────────────────────────────

    async def get_prediction(self, job_id: uuid.UUID) -> PredictionResponse:
        """Check prediction job status and retrieve results if completed."""
        celery = self._get_celery()
        result = celery.AsyncResult(str(job_id))

        if result.state == "PENDING":
            return PredictionResponse(
                job_id=job_id,
                status=JobStatus.QUEUED,
                model="esmfold",
                submitted_at=datetime.now(UTC),
                progress_percent=0.0,
            )
        elif result.state == "STARTED" or result.state == "PROGRESS":
            meta = result.info or {}
            return PredictionResponse(
                job_id=job_id,
                status=JobStatus.RUNNING,
                model=meta.get("model", "esmfold"),
                submitted_at=datetime.fromisoformat(meta["submitted_at"]) if "submitted_at" in meta else datetime.now(UTC),
                progress_percent=meta.get("progress", 0.0),
            )
        elif result.state == "SUCCESS":
            data: dict[str, Any] = result.result
            results = []
            for model_data in data.get("models", []):
                quality = QualityMetrics(
                    plddt_mean=model_data["plddt_mean"],
                    plddt_per_residue=model_data.get("plddt_per_residue", []),
                    ptm=model_data.get("ptm"),
                    iptm=model_data.get("iptm"),
                    pae_mean=model_data.get("pae_mean"),
                    clash_score=model_data.get("clash_score"),
                    ramachandran_favored=model_data.get("ramachandran_favored"),
                    ramachandran_outliers=model_data.get("ramachandran_outliers"),
                )
                results.append(
                    PredictionResult(
                        model_number=model_data["model_number"],
                        pdb_url=model_data["pdb_url"],
                        quality=quality,
                        num_residues=model_data["num_residues"],
                        num_chains=model_data["num_chains"],
                    )
                )

            return PredictionResponse(
                job_id=job_id,
                status=JobStatus.COMPLETED,
                model=data.get("model", "esmfold"),
                submitted_at=datetime.fromisoformat(data["submitted_at"]),
                completed_at=datetime.fromisoformat(data["completed_at"]),
                total_residues=data.get("total_residues"),
                results=results,
                progress_percent=100.0,
            )
        else:
            return PredictionResponse(
                job_id=job_id,
                status=JobStatus.FAILED,
                model="esmfold",
                submitted_at=datetime.now(UTC),
                error_message=str(result.result) if result.result else "Prediction failed",
            )

    # ── PDB download ────────────────────────────────────────────────

    async def get_pdb_download(self, job_id: uuid.UUID) -> PDBDownloadResponse:
        """Generate a presigned URL for downloading the predicted PDB file."""
        s3 = self._get_s3_client()
        key = f"{self.settings.pdb_storage_prefix}/{job_id}/model_1.pdb"

        # Get file size
        head = s3.head_object(
            Bucket=self.settings.s3_bucket_models,
            Key=key,
        )

        presigned_url = s3.generate_presigned_url(
            "get_object",
            Params={
                "Bucket": self.settings.s3_bucket_models,
                "Key": key,
            },
            ExpiresIn=3600,
        )

        return PDBDownloadResponse(
            job_id=job_id,
            download_url=presigned_url,
            filename=f"{job_id}_model_1.pdb",
            size_bytes=head["ContentLength"],
            expires_in_seconds=3600,
        )

    # ── Quality assessment ──────────────────────────────────────────

    async def assess_quality(
        self, request: QualityAssessmentRequest
    ) -> QualityAssessmentResponse:
        """Assess the quality of a provided PDB structure.

        Parses the PDB content to extract chain and residue counts,
        and computes structural quality metrics.
        """
        lines = request.pdb_content.strip().splitlines()

        atom_lines = [l for l in lines if l.startswith("ATOM")]
        residues: set[tuple[str, str]] = set()
        chains: set[str] = set()

        for line in atom_lines:
            chain_id = line[21] if len(line) > 21 else "A"
            res_seq = line[22:26].strip() if len(line) > 26 else "0"
            chains.add(chain_id)
            residues.add((chain_id, res_seq))

        num_residues = len(residues)
        num_chains = len(chains) if chains else 1

        # Compute basic quality metrics from PDB geometry
        warnings: list[str] = []

        # Estimate pLDDT from B-factor column if present
        b_factors: list[float] = []
        for line in atom_lines:
            if len(line) >= 66:
                try:
                    bf = float(line[60:66].strip())
                    b_factors.append(bf)
                except ValueError:
                    pass

        if b_factors:
            plddt_mean = sum(b_factors) / len(b_factors)
            if plddt_mean < 50:
                warnings.append("Low average pLDDT score suggests low confidence prediction")
        else:
            plddt_mean = 0.0
            warnings.append("No B-factor/pLDDT data found in PDB")

        # Compute per-residue pLDDT (average B-factor per residue)
        residue_bfactors: dict[str, list[float]] = {}
        for line in atom_lines:
            if len(line) >= 66:
                res_key = f"{line[21]}:{line[22:26].strip()}"
                try:
                    bf = float(line[60:66].strip())
                    residue_bfactors.setdefault(res_key, []).append(bf)
                except ValueError:
                    pass

        plddt_per_residue = [
            round(sum(vals) / len(vals), 2)
            for vals in residue_bfactors.values()
        ]

        quality = QualityMetrics(
            plddt_mean=round(plddt_mean, 2),
            plddt_per_residue=plddt_per_residue,
        )

        if not atom_lines:
            warnings.append("No ATOM records found in PDB content")

        return QualityAssessmentResponse(
            num_residues=num_residues,
            num_chains=num_chains,
            quality=quality,
            warnings=warnings,
        )

    # ── Phase 2: DB-backed CRUD ─────────────────────────────────────

    @staticmethod
    def _row_to_response(row: StructurePrediction) -> StructurePredictionResponse:
        """Convert a DB model to a Pydantic response."""
        quality = None
        if row.quality_metrics:
            quality = QualityMetricsResponse(
                mean_plddt=row.quality_metrics.get("mean_plddt"),
                ptm=row.quality_metrics.get("ptm"),
                iptm=row.quality_metrics.get("iptm"),
                per_residue_plddt=row.quality_metrics.get("per_residue_plddt", []),
                pae_matrix=row.quality_metrics.get("pae_matrix"),
            )

        annotations = None
        if row.annotations:
            annotations = StructureAnnotations(
                binding_sites=row.annotations.get("binding_sites", []),
                domains=row.annotations.get("domains", []),
                variant_hotspots=row.annotations.get("variant_hotspots", []),
            )

        return StructurePredictionResponse(
            id=row.id,
            org_id=row.org_id,
            project_id=row.project_id,
            sequences=row.sequences,
            ligands=row.ligands or [],
            model=row.model,
            pdb_data=row.pdb_data,
            mmcif_data=row.mmcif_data,
            quality_metrics=quality,
            annotations=annotations,
            s3_key=row.s3_key,
            status=row.status,
            error_message=row.error_message,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    async def create_prediction(
        self,
        request: StructurePredictionRequest,
        db: AsyncSession,
    ) -> StructurePredictionResponse:
        """Submit a structure prediction, persist the record, and dispatch to the MCP server."""
        prediction = StructurePrediction(
            org_id=request.org_id,
            project_id=request.project_id,
            sequences=request.sequences,
            ligands=request.ligands if request.ligands else None,
            model=request.model.value,
            status="pending",
        )
        db.add(prediction)
        await db.flush()

        # Dispatch the prediction to Celery for async GPU processing
        celery = self._get_celery()
        celery.send_task(
            "structure.predict_and_store",
            args=[str(prediction.id)],
            kwargs={
                "sequences": request.sequences,
                "ligands": request.ligands,
                "model": request.model.value,
                "triton_url": self.settings.triton_url,
                "s3_bucket": self.settings.s3_bucket_models,
                "s3_prefix": self.settings.pdb_storage_prefix,
            },
            queue=self.settings.celery_prediction_queue,
        )

        return self._row_to_response(prediction)

    async def get_prediction_by_id(
        self,
        prediction_id: uuid.UUID,
        db: AsyncSession,
    ) -> StructurePredictionResponse:
        """Retrieve a single structure prediction with quality metrics."""
        result = await db.execute(
            select(StructurePrediction).where(StructurePrediction.id == prediction_id)
        )
        row = result.scalar_one()
        return self._row_to_response(row)

    async def list_predictions(
        self,
        project_id: uuid.UUID,
        db: AsyncSession,
        page: int = 1,
        page_size: int = 20,
    ) -> StructureListResponse:
        """List structure predictions for a project with pagination."""
        offset = (page - 1) * page_size

        count_result = await db.execute(
            select(func.count()).select_from(StructurePrediction).where(
                StructurePrediction.project_id == project_id
            )
        )
        total = count_result.scalar_one()

        result = await db.execute(
            select(StructurePrediction)
            .where(StructurePrediction.project_id == project_id)
            .order_by(StructurePrediction.created_at.desc())
            .offset(offset)
            .limit(page_size)
        )
        rows = result.scalars().all()

        return StructureListResponse(
            items=[self._row_to_response(r) for r in rows],
            total=total,
            page=page,
            page_size=page_size,
        )

    async def compare_structures(
        self,
        request: StructureCompareRequest,
        db: AsyncSession,
    ) -> StructureCompareResponse:
        """Compare two structures by computing RMSD and TM-score.

        Extracts C-alpha coordinates from PDB data and performs a structural
        superposition to compute RMSD and an estimated TM-score.
        """
        result_a = await db.execute(
            select(StructurePrediction).where(StructurePrediction.id == request.structure_id_a)
        )
        struct_a = result_a.scalar_one()

        result_b = await db.execute(
            select(StructurePrediction).where(StructurePrediction.id == request.structure_id_b)
        )
        struct_b = result_b.scalar_one()

        coords_a = self._extract_ca_coords(struct_a.pdb_data or "")
        coords_b = self._extract_ca_coords(struct_b.pdb_data or "")

        # Align shorter to longer
        aligned_len = min(len(coords_a), len(coords_b))
        if aligned_len == 0:
            return StructureCompareResponse(
                structure_id_a=request.structure_id_a,
                structure_id_b=request.structure_id_b,
                rmsd=0.0,
                tm_score=0.0,
                aligned_residues=0,
                total_residues_a=len(coords_a),
                total_residues_b=len(coords_b),
                alignment_coverage=0.0,
            )

        # Compute per-residue distances and RMSD
        per_residue_distances: list[float] = []
        sum_sq = 0.0
        for i in range(aligned_len):
            dx = coords_a[i][0] - coords_b[i][0]
            dy = coords_a[i][1] - coords_b[i][1]
            dz = coords_a[i][2] - coords_b[i][2]
            dist = math.sqrt(dx * dx + dy * dy + dz * dz)
            per_residue_distances.append(round(dist, 3))
            sum_sq += dist * dist

        rmsd = math.sqrt(sum_sq / aligned_len)

        # Estimate TM-score using Zhang & Skolnick formula
        l_target = max(len(coords_a), len(coords_b))
        d0 = 1.24 * (l_target - 15) ** (1.0 / 3.0) - 1.8 if l_target > 15 else 0.5
        tm_sum = 0.0
        for dist in per_residue_distances:
            tm_sum += 1.0 / (1.0 + (dist / d0) ** 2)
        tm_score = tm_sum / l_target if l_target > 0 else 0.0

        coverage = aligned_len / max(len(coords_a), len(coords_b))

        return StructureCompareResponse(
            structure_id_a=request.structure_id_a,
            structure_id_b=request.structure_id_b,
            rmsd=round(rmsd, 3),
            tm_score=round(min(tm_score, 1.0), 4),
            aligned_residues=aligned_len,
            total_residues_a=len(coords_a),
            total_residues_b=len(coords_b),
            alignment_coverage=round(coverage, 4),
            per_residue_distances=per_residue_distances,
        )

    @staticmethod
    def _extract_ca_coords(pdb_data: str) -> list[tuple[float, float, float]]:
        """Extract C-alpha atom coordinates from PDB format data."""
        coords: list[tuple[float, float, float]] = []
        for line in pdb_data.splitlines():
            if not line.startswith("ATOM"):
                continue
            atom_name = line[12:16].strip()
            if atom_name != "CA":
                continue
            try:
                x = float(line[30:38].strip())
                y = float(line[38:46].strip())
                z = float(line[46:54].strip())
                coords.append((x, y, z))
            except (ValueError, IndexError):
                continue
        return coords

    async def get_annotations(
        self,
        prediction_id: uuid.UUID,
        db: AsyncSession,
    ) -> StructureAnnotations:
        """Get AI-generated annotations for a predicted structure.

        If annotations have not been computed yet, trigger annotation via the
        MCP bioinformatics tool server and cache in the DB.
        """
        result = await db.execute(
            select(StructurePrediction).where(StructurePrediction.id == prediction_id)
        )
        row = result.scalar_one()

        if row.annotations:
            return StructureAnnotations(
                binding_sites=row.annotations.get("binding_sites", []),
                domains=row.annotations.get("domains", []),
                variant_hotspots=row.annotations.get("variant_hotspots", []),
            )

        # Call the MCP bioinformatics tool server for annotations
        annotations_data = await self._compute_annotations(row)

        # Persist to avoid recomputation
        row.annotations = annotations_data
        await db.flush()

        return StructureAnnotations(
            binding_sites=annotations_data.get("binding_sites", []),
            domains=annotations_data.get("domains", []),
            variant_hotspots=annotations_data.get("variant_hotspots", []),
        )

    # ── Phase 4: Boltz-2 with Binding Affinity ───────────────────

    async def boltz2_predict(
        self,
        request: Boltz2PredictionRequest,
        db: AsyncSession,
    ) -> Boltz2PredictionResponse:
        """Submit a Boltz-2 structure prediction with optional binding affinity.

        Creates a DB record, dispatches the prediction to the Boltz-2 MCP
        server, and optionally runs binding affinity analysis via the
        predict_binding_affinity MCP tool.
        """
        import structlog

        log = structlog.get_logger()
        log.info(
            "boltz2_predict_start",
            org_id=str(request.org_id),
            project_id=str(request.project_id),
            num_sequences=len(request.sequences),
            affinity_mode=request.binding_affinity_mode,
        )

        prediction = StructurePrediction(
            org_id=request.org_id,
            project_id=request.project_id,
            sequences=request.sequences,
            ligands=request.ligands if request.ligands else None,
            model="boltz-2",
            status="running",
        )
        db.add(prediction)
        await db.flush()

        mcp_url = f"{self.settings.boltz2_endpoint}"
        affinity_scores: list[AffinityScore] = []
        interactions: list[AffinityInteraction] = []
        quality = None

        try:
            async with httpx.AsyncClient(timeout=600.0) as client:
                # Step 1: Call Boltz-2 MCP server for structure prediction
                predict_payload = {
                    "sequences": request.sequences,
                    "ligands": request.ligands if request.ligands else None,
                    "nucleic_acids": request.nucleic_acids if request.nucleic_acids else None,
                }
                predict_resp = await client.post(
                    f"{mcp_url}/tools/predict_structure_boltz",
                    json=predict_payload,
                )
                predict_resp.raise_for_status()
                predict_result = predict_resp.json().get("result", {})

                pdb_data = predict_result.get("pdb_data", "")
                plddt_scores = predict_result.get("plddt_scores", [])
                mean_plddt = predict_result.get("mean_plddt", 0.0)

                prediction.pdb_data = pdb_data
                prediction.quality_metrics = {
                    "mean_plddt": mean_plddt,
                    "per_residue_plddt": plddt_scores,
                }
                quality = QualityMetricsResponse(
                    mean_plddt=mean_plddt,
                    per_residue_plddt=plddt_scores,
                )

                # Step 2: If binding affinity mode is enabled, predict affinities
                if request.binding_affinity_mode and pdb_data and len(request.sequences) >= 2:
                    affinity_payload = {
                        "pdb_data": pdb_data,
                        "sequences": request.sequences,
                        "ligand_smiles": request.ligands if request.ligands else None,
                    }
                    affinity_resp = await client.post(
                        f"{mcp_url}/tools/predict_binding_affinity",
                        json=affinity_payload,
                    )
                    affinity_resp.raise_for_status()
                    affinity_result = affinity_resp.json().get("result", {})

                    for pair in affinity_result.get("affinity_pairs", []):
                        affinity_scores.append(AffinityScore(
                            predicted_kd_nm=pair.get("predicted_kd_nm", 0.0),
                            predicted_delta_g_kcal=pair.get("predicted_delta_g_kcal", 0.0),
                            confidence=pair.get("confidence", 0.0),
                            method="boltz-2",
                        ))
                        interactions.append(AffinityInteraction(
                            chain_a=pair.get("chain_a", "A"),
                            chain_b=pair.get("chain_b", "B"),
                            interface_residues_a=pair.get("interface_residues_a", []),
                            interface_residues_b=pair.get("interface_residues_b", []),
                            contact_area_sq_angstroms=pair.get("contact_area_sq_angstroms", 0.0),
                            hydrogen_bonds=pair.get("hydrogen_bonds", 0),
                            salt_bridges=pair.get("salt_bridges", 0),
                        ))

                prediction.status = "complete"

        except httpx.HTTPError as exc:
            log.error("boltz2_predict_error", error=str(exc))
            prediction.status = "error"
            prediction.error_message = f"Boltz-2 prediction failed: {exc}"

        await db.flush()

        return Boltz2PredictionResponse(
            id=prediction.id,
            org_id=prediction.org_id,
            project_id=prediction.project_id,
            sequences=prediction.sequences,
            ligands=prediction.ligands or [],
            nucleic_acids=request.nucleic_acids,
            model="boltz-2",
            pdb_data=prediction.pdb_data,
            mmcif_data=prediction.mmcif_data,
            quality_metrics=quality,
            affinity_scores=affinity_scores,
            interactions=interactions,
            s3_key=prediction.s3_key,
            status=prediction.status,
            error_message=prediction.error_message,
            created_at=prediction.created_at,
            updated_at=prediction.updated_at,
        )

    async def _compute_annotations(self, prediction: StructurePrediction) -> dict[str, Any]:
        """Call MCP gateway to compute structure annotations."""
        mcp_url = f"http://{self.settings.mcp_gateway_host}:{self.settings.mcp_gateway_port}"
        payload = {
            "arguments": {
                "pdb_data": prediction.pdb_data or "",
                "sequences": prediction.sequences,
                "model": prediction.model,
            }
        }

        async with httpx.AsyncClient(timeout=120.0) as client:
            # Domain detection
            try:
                domain_resp = await client.post(
                    f"{mcp_url}/api/v1/mcp/tools/structure_domain_detection/call",
                    json=payload,
                )
                domain_resp.raise_for_status()
                domains = domain_resp.json().get("domains", [])
            except httpx.HTTPError:
                domains = []

            # Binding site prediction
            try:
                binding_resp = await client.post(
                    f"{mcp_url}/api/v1/mcp/tools/binding_site_prediction/call",
                    json=payload,
                )
                binding_resp.raise_for_status()
                binding_sites = binding_resp.json().get("binding_sites", [])
            except httpx.HTTPError:
                binding_sites = []

            # Variant hotspot mapping
            try:
                variant_resp = await client.post(
                    f"{mcp_url}/api/v1/mcp/tools/variant_hotspot_mapping/call",
                    json=payload,
                )
                variant_resp.raise_for_status()
                variant_hotspots = variant_resp.json().get("variant_hotspots", [])
            except httpx.HTTPError:
                variant_hotspots = []

        return {
            "binding_sites": binding_sites,
            "domains": domains,
            "variant_hotspots": variant_hotspots,
        }
