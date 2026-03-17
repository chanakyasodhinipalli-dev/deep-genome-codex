"""Pydantic v2 schemas for the wet-lab integration service."""

from __future__ import annotations

import uuid
from datetime import datetime
from enum import Enum

from pydantic import BaseModel, Field


# ── Enums ────────────────────────────────────────────────────────────


class WetlabPlatformType(str, Enum):
    """Supported laboratory automation platforms."""

    OPENTRONS = "opentrons"
    HAMILTON = "hamilton"
    BECKMAN = "beckman"
    TECAN = "tecan"
    BENCHLING = "benchling"


class ExperimentStatus(str, Enum):
    """Lifecycle states of a wet-lab experiment."""

    DRAFT = "draft"
    VALIDATED = "validated"
    SUBMITTED = "submitted"
    QUEUED = "queued"
    RUNNING = "running"
    PAUSED = "paused"
    COMPLETE = "complete"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ConnectionStatus(str, Enum):
    """Platform connection health."""

    CONNECTED = "connected"
    DISCONNECTED = "disconnected"
    ERROR = "error"
    UNKNOWN = "unknown"


class RobotOperationalStatus(str, Enum):
    """Real-time robot operational status."""

    IDLE = "idle"
    RUNNING = "running"
    PAUSED = "paused"
    ERROR = "error"
    OFFLINE = "offline"
    MAINTENANCE = "maintenance"


# ── Platform / Connectivity ──────────────────────────────────────────


class PlatformConnection(BaseModel):
    """Status of a connection to a laboratory automation platform."""

    platform_type: WetlabPlatformType
    api_url: str
    status: ConnectionStatus
    last_heartbeat: datetime | None = None
    capabilities: list[str] = Field(default_factory=list)
    firmware_version: str | None = None


# ── Protocol Definitions ─────────────────────────────────────────────


class ProtocolStep(BaseModel):
    """A single step within a laboratory protocol."""

    step_number: int = Field(..., ge=1, description="1-based step index")
    action: str = Field(
        ...,
        description="Action type: aspirate, dispense, mix, incubate, transfer, "
        "thermocycle, shake, centrifuge, read_plate, seal, unseal",
    )
    parameters: dict = Field(
        default_factory=dict,
        description="Action-specific parameters (e.g., speed, cycles, wavelength)",
    )
    duration_seconds: float | None = Field(
        None, ge=0, description="Expected duration of this step in seconds"
    )
    temperature_c: float | None = Field(
        None, description="Temperature setpoint in Celsius"
    )
    volume_ul: float | None = Field(
        None, ge=0, description="Liquid volume in microlitres"
    )
    tip_type: str | None = Field(
        None, description="Pipette tip type (e.g., p20, p300, p1000)"
    )
    plate_position: str | None = Field(
        None, description="Deck slot or plate position identifier"
    )


class ProtocolDefinition(BaseModel):
    """A complete laboratory protocol composed of ordered steps."""

    name: str = Field(..., min_length=1, max_length=256)
    version: str = Field(default="1.0.0", description="Semantic version of the protocol")
    steps: list[ProtocolStep] = Field(..., min_length=1)
    required_equipment: list[str] = Field(
        default_factory=list,
        description="Equipment required (e.g., thermocycler, plate_reader, shaker)",
    )
    estimated_duration_minutes: float | None = Field(
        None, ge=0, description="Total estimated run time in minutes"
    )
    description: str = Field(default="", max_length=2000)
    author: str = Field(default="", max_length=256)


# ── Plate Layout & Samples ───────────────────────────────────────────


class WellAssignment(BaseModel):
    """Information about what is assigned to a single well."""

    sample_id: str = Field(default="", description="Sample identifier")
    sample_name: str = Field(default="", description="Human-readable sample name")
    concentration: float | None = Field(None, ge=0, description="Concentration in ng/uL")
    volume_ul: float | None = Field(None, ge=0, description="Volume in microlitres")
    reagent: str = Field(default="", description="Reagent name if not a sample")
    metadata: dict = Field(default_factory=dict)


class PlateLayout(BaseModel):
    """Layout of a microplate with well assignments."""

    plate_type: str = Field(
        default="96-well",
        description="Plate format (e.g., 96-well, 384-well, 24-well)",
    )
    rows: int = Field(default=8, ge=1, le=32)
    columns: int = Field(default=12, ge=1, le=48)
    well_assignments: dict[str, WellAssignment] = Field(
        default_factory=dict,
        description="Mapping of well position (e.g., 'A1') to assignment info",
    )


class SampleEntry(BaseModel):
    """A single sample within a manifest."""

    sample_id: str = Field(..., min_length=1)
    well_position: str = Field(..., description="Target well position (e.g., 'A1')")
    concentration: float | None = Field(None, ge=0, description="Concentration in ng/uL")
    volume_ul: float | None = Field(None, ge=0)
    metadata: dict = Field(default_factory=dict)


class SampleManifest(BaseModel):
    """Collection of samples to be processed in an experiment."""

    samples: list[SampleEntry] = Field(default_factory=list)


# ── Experiment CRUD ──────────────────────────────────────────────────


class ExperimentCreate(BaseModel):
    """Request body for creating a new wet-lab experiment."""

    project_id: uuid.UUID
    name: str = Field(..., min_length=1, max_length=256)
    description: str = Field(default="", max_length=4000)
    platform_type: WetlabPlatformType
    protocol_definition: ProtocolDefinition
    experiment_parameters: dict = Field(
        default_factory=dict,
        description="Key-value experiment parameters (e.g., target gene, replicate count)",
    )
    plate_layout: PlateLayout | None = None
    sample_manifest: SampleManifest | None = None


class ExperimentUpdate(BaseModel):
    """Fields that may be updated on an existing experiment."""

    name: str | None = Field(None, min_length=1, max_length=256)
    description: str | None = Field(None, max_length=4000)
    experiment_parameters: dict | None = None
    plate_layout: PlateLayout | None = None
    sample_manifest: SampleManifest | None = None


class ExperimentResponse(BaseModel):
    """Full experiment representation returned by the API."""

    id: uuid.UUID
    org_id: uuid.UUID
    project_id: uuid.UUID
    user_id: uuid.UUID
    name: str
    description: str
    platform_type: WetlabPlatformType
    status: ExperimentStatus
    protocol_definition: ProtocolDefinition
    experiment_parameters: dict = Field(default_factory=dict)
    plate_layout: PlateLayout | None = None
    sample_manifest: SampleManifest | None = None
    progress: float = Field(
        default=0.0, ge=0.0, le=100.0,
        description="Execution progress percentage",
    )
    linked_analyses: list[uuid.UUID] = Field(
        default_factory=list,
        description="IDs of computational analyses linked to this experiment",
    )
    robot_run_id: str | None = None
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime


class ExperimentListResponse(BaseModel):
    """Paginated list of experiments."""

    items: list[ExperimentResponse]
    total: int
    page: int
    page_size: int
    has_more: bool


# ── Experiment Results ───────────────────────────────────────────────


class ExperimentResults(BaseModel):
    """Results retrieved from a completed wet-lab experiment."""

    experiment_id: uuid.UUID
    raw_data_uri: str = Field(
        default="", description="S3 URI to raw instrument data"
    )
    processed_data: dict = Field(
        default_factory=dict,
        description="Processed/parsed result data",
    )
    quality_metrics: dict = Field(
        default_factory=dict,
        description="QC metrics (e.g., CV%, Z-prime, signal-to-noise)",
    )
    plate_reader_data: dict | None = Field(
        None,
        description="Plate-reader absorbance/fluorescence data keyed by well",
    )
    qpcr_data: dict | None = Field(
        None,
        description="qPCR Ct values and amplification curves keyed by well",
    )
    status: str = Field(default="complete")
    retrieved_at: datetime


# ── Robot Status ─────────────────────────────────────────────────────


class RobotStatus(BaseModel):
    """Real-time operational status of a lab robot."""

    platform_type: WetlabPlatformType
    robot_id: str
    status: RobotOperationalStatus
    current_protocol: str | None = None
    current_step: int | None = None
    total_steps: int | None = None
    estimated_completion: datetime | None = None
    error_state: str | None = None
    deck_layout: dict | None = None


# ── Protocol Validation ──────────────────────────────────────────────


class ProtocolValidationResult(BaseModel):
    """Outcome of protocol validation against a target platform."""

    is_valid: bool
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    estimated_duration_minutes: float | None = None
    required_consumables: list[str] = Field(default_factory=list)


# ── Benchling Sync ───────────────────────────────────────────────────


class BenchlingSyncResult(BaseModel):
    """Result of syncing experiment data to Benchling LIMS."""

    experiment_id: uuid.UUID
    benchling_entry_id: str
    benchling_url: str
    synced_fields: list[str] = Field(default_factory=list)
    synced_at: datetime
