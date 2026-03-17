"""Platform connectors for laboratory automation systems.

Each connector encapsulates the HTTP/API communication with a specific
robot vendor or LIMS, translating between the platform's native API and
the service's internal protocol/result representations.
"""

from __future__ import annotations

import abc
from datetime import UTC, datetime
from typing import Any

import httpx
import structlog

from .schemas import (
    ConnectionStatus,
    ExperimentResults,
    PlatformConnection,
    ProtocolDefinition,
    ProtocolValidationResult,
    RobotOperationalStatus,
    RobotStatus,
    WetlabPlatformType,
)

logger = structlog.get_logger(__name__)


# ── Abstract Base ────────────────────────────────────────────────────


class BaseLabConnector(abc.ABC):
    """Abstract base for laboratory automation platform connectors."""

    platform_type: WetlabPlatformType

    def __init__(self, api_url: str, timeout: float = 30.0) -> None:
        self.api_url = api_url.rstrip("/")
        self.timeout = timeout
        self._client: httpx.AsyncClient | None = None

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                base_url=self.api_url,
                timeout=self.timeout,
            )
        return self._client

    async def close(self) -> None:
        """Close the underlying HTTP client."""
        if self._client and not self._client.is_closed:
            await self._client.aclose()
            self._client = None

    @abc.abstractmethod
    async def connect(self) -> PlatformConnection:
        """Test connectivity and return platform information."""

    @abc.abstractmethod
    async def disconnect(self) -> None:
        """Gracefully disconnect from the platform."""

    @abc.abstractmethod
    async def get_status(self) -> RobotStatus:
        """Retrieve real-time operational status of the robot."""

    @abc.abstractmethod
    async def submit_protocol(
        self,
        protocol: ProtocolDefinition,
        experiment_params: dict[str, Any],
    ) -> str:
        """Submit a protocol for execution. Returns the platform run ID."""

    @abc.abstractmethod
    async def get_results(self, run_id: str) -> dict[str, Any]:
        """Retrieve raw results for a completed run."""

    @abc.abstractmethod
    async def cancel_run(self, run_id: str) -> bool:
        """Cancel a running protocol. Returns True if cancelled successfully."""

    @abc.abstractmethod
    async def validate_protocol(
        self, protocol: ProtocolDefinition
    ) -> ProtocolValidationResult:
        """Validate a protocol against platform capabilities."""


# ── Opentrons (OT-2 / Flex) ─────────────────────────────────────────


class OpentronsConnector(BaseLabConnector):
    """Connector for Opentrons OT-2 and Opentrons Flex robots via HTTP API.

    Communicates with the robot's local HTTP server (typically port 31950)
    or the Opentrons App server to upload Python protocol files, start
    runs, monitor progress, and retrieve results.
    """

    platform_type = WetlabPlatformType.OPENTRONS

    async def connect(self) -> PlatformConnection:
        client = await self._get_client()
        try:
            resp = await client.get("/health")
            resp.raise_for_status()
            data = resp.json()
            robot_name = data.get("name", "opentrons")
            fw_version = data.get("api_version", data.get("fw_version", ""))
            logger.info(
                "opentrons_connected",
                robot_name=robot_name,
                firmware=fw_version,
            )
            return PlatformConnection(
                platform_type=WetlabPlatformType.OPENTRONS,
                api_url=self.api_url,
                status=ConnectionStatus.CONNECTED,
                last_heartbeat=datetime.now(UTC),
                capabilities=[
                    "liquid_handling",
                    "thermocycler",
                    "temperature_module",
                    "magnetic_module",
                    "heater_shaker",
                ],
                firmware_version=fw_version,
            )
        except httpx.HTTPError as exc:
            logger.error("opentrons_connect_failed", error=str(exc))
            return PlatformConnection(
                platform_type=WetlabPlatformType.OPENTRONS,
                api_url=self.api_url,
                status=ConnectionStatus.ERROR,
                capabilities=[],
            )

    async def disconnect(self) -> None:
        await self.close()

    async def get_status(self) -> RobotStatus:
        client = await self._get_client()
        try:
            resp = await client.get("/runs")
            resp.raise_for_status()
            runs_data = resp.json().get("data", [])

            active_run = None
            for run in runs_data:
                if run.get("status") in ("running", "paused"):
                    active_run = run
                    break

            if active_run:
                current_cmd_idx = active_run.get("current_command_index", 0)
                total_cmds = active_run.get("total_commands", 0)
                run_status = active_run.get("status", "running")
                op_status = (
                    RobotOperationalStatus.PAUSED
                    if run_status == "paused"
                    else RobotOperationalStatus.RUNNING
                )
                return RobotStatus(
                    platform_type=WetlabPlatformType.OPENTRONS,
                    robot_id=active_run.get("robot_id", "ot2-default"),
                    status=op_status,
                    current_protocol=active_run.get("protocolId", ""),
                    current_step=current_cmd_idx,
                    total_steps=total_cmds,
                    estimated_completion=None,
                    error_state=None,
                )

            return RobotStatus(
                platform_type=WetlabPlatformType.OPENTRONS,
                robot_id="ot2-default",
                status=RobotOperationalStatus.IDLE,
            )

        except httpx.HTTPError as exc:
            logger.error("opentrons_status_error", error=str(exc))
            return RobotStatus(
                platform_type=WetlabPlatformType.OPENTRONS,
                robot_id="ot2-default",
                status=RobotOperationalStatus.OFFLINE,
                error_state=str(exc),
            )

    async def submit_protocol(
        self,
        protocol: ProtocolDefinition,
        experiment_params: dict[str, Any],
    ) -> str:
        """Upload a protocol to Opentrons and start a run.

        Converts the ProtocolDefinition into an Opentrons-compatible JSON
        protocol, uploads it, creates a run, and starts execution.
        """
        client = await self._get_client()

        # Step 1: Upload protocol
        ot_protocol = self._build_opentrons_protocol(protocol, experiment_params)
        upload_resp = await client.post(
            "/protocols",
            json={"data": ot_protocol, "protocolType": "json"},
        )
        upload_resp.raise_for_status()
        protocol_id = upload_resp.json()["data"]["id"]
        logger.info("opentrons_protocol_uploaded", protocol_id=protocol_id)

        # Step 2: Create a run from the protocol
        run_resp = await client.post(
            "/runs",
            json={"data": {"protocolId": protocol_id}},
        )
        run_resp.raise_for_status()
        run_id = run_resp.json()["data"]["id"]

        # Step 3: Start the run
        action_resp = await client.post(
            f"/runs/{run_id}/actions",
            json={"data": {"actionType": "play"}},
        )
        action_resp.raise_for_status()
        logger.info("opentrons_run_started", run_id=run_id)

        return run_id

    async def get_results(self, run_id: str) -> dict[str, Any]:
        client = await self._get_client()
        resp = await client.get(f"/runs/{run_id}")
        resp.raise_for_status()
        run_data = resp.json().get("data", {})

        commands_resp = await client.get(f"/runs/{run_id}/commands")
        commands_resp.raise_for_status()
        commands = commands_resp.json().get("data", [])

        return {
            "run_id": run_id,
            "status": run_data.get("status", "unknown"),
            "started_at": run_data.get("createdAt"),
            "completed_at": run_data.get("completedAt"),
            "commands": commands,
            "errors": run_data.get("errors", []),
            "liquids": run_data.get("liquids", []),
        }

    async def cancel_run(self, run_id: str) -> bool:
        client = await self._get_client()
        try:
            resp = await client.post(
                f"/runs/{run_id}/actions",
                json={"data": {"actionType": "stop"}},
            )
            resp.raise_for_status()
            logger.info("opentrons_run_cancelled", run_id=run_id)
            return True
        except httpx.HTTPError as exc:
            logger.error("opentrons_cancel_failed", run_id=run_id, error=str(exc))
            return False

    async def validate_protocol(
        self, protocol: ProtocolDefinition
    ) -> ProtocolValidationResult:
        errors: list[str] = []
        warnings: list[str] = []
        consumables: list[str] = []

        valid_actions = {
            "aspirate", "dispense", "mix", "transfer", "incubate",
            "thermocycle", "shake", "read_plate", "seal", "unseal",
        }
        tip_types_available = {"p20", "p300", "p1000"}

        for step in protocol.steps:
            if step.action not in valid_actions:
                errors.append(
                    f"Step {step.step_number}: unsupported action '{step.action}' "
                    f"for Opentrons. Supported: {sorted(valid_actions)}"
                )
            if step.tip_type and step.tip_type.lower() not in tip_types_available:
                warnings.append(
                    f"Step {step.step_number}: tip type '{step.tip_type}' may not "
                    f"be available. Standard tips: {sorted(tip_types_available)}"
                )
            if step.volume_ul and step.volume_ul > 1000:
                errors.append(
                    f"Step {step.step_number}: volume {step.volume_ul} uL exceeds "
                    f"maximum single-channel capacity (1000 uL)"
                )
            if step.tip_type:
                consumables.append(f"{step.tip_type} tips")

        for eq in protocol.required_equipment:
            if eq not in {
                "thermocycler", "temperature_module", "magnetic_module",
                "heater_shaker", "plate_reader",
            }:
                warnings.append(f"Equipment '{eq}' may require manual verification")

        total_duration = sum(
            s.duration_seconds for s in protocol.steps if s.duration_seconds
        )

        return ProtocolValidationResult(
            is_valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
            estimated_duration_minutes=round(total_duration / 60.0, 1) if total_duration else None,
            required_consumables=sorted(set(consumables)),
        )

    @staticmethod
    def _build_opentrons_protocol(
        protocol: ProtocolDefinition,
        params: dict[str, Any],
    ) -> dict[str, Any]:
        """Convert internal ProtocolDefinition to Opentrons JSON protocol format."""
        commands = []
        for step in protocol.steps:
            cmd: dict[str, Any] = {
                "commandType": _map_action_to_opentrons(step.action),
                "params": {
                    **step.parameters,
                },
            }
            if step.volume_ul is not None:
                cmd["params"]["volume"] = step.volume_ul
            if step.plate_position:
                cmd["params"]["labwareId"] = step.plate_position
            if step.temperature_c is not None:
                cmd["params"]["celsius"] = step.temperature_c
            commands.append(cmd)

        return {
            "protocolName": protocol.name,
            "protocolVersion": protocol.version,
            "commands": commands,
            "metadata": {
                "description": protocol.description,
                "author": protocol.author,
                **params,
            },
        }


# ── Hamilton (STAR / Vantage) ────────────────────────────────────────


class HamiltonConnector(BaseLabConnector):
    """Connector for Hamilton STAR and Vantage liquid handlers via VENUS API.

    Communicates with Hamilton's VENUS REST bridge to submit methods,
    monitor run progress, and retrieve result CSV/XML files.
    """

    platform_type = WetlabPlatformType.HAMILTON

    async def connect(self) -> PlatformConnection:
        client = await self._get_client()
        try:
            resp = await client.get("/api/v1/system/status")
            resp.raise_for_status()
            data = resp.json()
            return PlatformConnection(
                platform_type=WetlabPlatformType.HAMILTON,
                api_url=self.api_url,
                status=ConnectionStatus.CONNECTED,
                last_heartbeat=datetime.now(UTC),
                capabilities=[
                    "liquid_handling",
                    "co_re_gripper",
                    "imager",
                    "barcode_reader",
                    "tip_tracking",
                    "1536_well_support",
                ],
                firmware_version=data.get("version", ""),
            )
        except httpx.HTTPError as exc:
            logger.error("hamilton_connect_failed", error=str(exc))
            return PlatformConnection(
                platform_type=WetlabPlatformType.HAMILTON,
                api_url=self.api_url,
                status=ConnectionStatus.ERROR,
                capabilities=[],
            )

    async def disconnect(self) -> None:
        await self.close()

    async def get_status(self) -> RobotStatus:
        client = await self._get_client()
        try:
            resp = await client.get("/api/v1/runs/current")
            resp.raise_for_status()
            data = resp.json()

            if data.get("run_id"):
                status_map = {
                    "executing": RobotOperationalStatus.RUNNING,
                    "paused": RobotOperationalStatus.PAUSED,
                    "error": RobotOperationalStatus.ERROR,
                }
                op_status = status_map.get(
                    data.get("status", ""), RobotOperationalStatus.RUNNING
                )
                return RobotStatus(
                    platform_type=WetlabPlatformType.HAMILTON,
                    robot_id=data.get("instrument_id", "hamilton-default"),
                    status=op_status,
                    current_protocol=data.get("method_name", ""),
                    current_step=data.get("current_step"),
                    total_steps=data.get("total_steps"),
                    estimated_completion=None,
                    error_state=data.get("error_message"),
                )

            return RobotStatus(
                platform_type=WetlabPlatformType.HAMILTON,
                robot_id="hamilton-default",
                status=RobotOperationalStatus.IDLE,
            )

        except httpx.HTTPError as exc:
            logger.error("hamilton_status_error", error=str(exc))
            return RobotStatus(
                platform_type=WetlabPlatformType.HAMILTON,
                robot_id="hamilton-default",
                status=RobotOperationalStatus.OFFLINE,
                error_state=str(exc),
            )

    async def submit_protocol(
        self,
        protocol: ProtocolDefinition,
        experiment_params: dict[str, Any],
    ) -> str:
        client = await self._get_client()

        venus_method = self._build_venus_method(protocol, experiment_params)
        resp = await client.post("/api/v1/runs", json=venus_method)
        resp.raise_for_status()
        run_id = resp.json()["run_id"]

        start_resp = await client.post(f"/api/v1/runs/{run_id}/start")
        start_resp.raise_for_status()
        logger.info("hamilton_run_started", run_id=run_id)

        return run_id

    async def get_results(self, run_id: str) -> dict[str, Any]:
        client = await self._get_client()
        resp = await client.get(f"/api/v1/runs/{run_id}/results")
        resp.raise_for_status()
        return resp.json()

    async def cancel_run(self, run_id: str) -> bool:
        client = await self._get_client()
        try:
            resp = await client.post(f"/api/v1/runs/{run_id}/abort")
            resp.raise_for_status()
            logger.info("hamilton_run_cancelled", run_id=run_id)
            return True
        except httpx.HTTPError as exc:
            logger.error("hamilton_cancel_failed", run_id=run_id, error=str(exc))
            return False

    async def validate_protocol(
        self, protocol: ProtocolDefinition
    ) -> ProtocolValidationResult:
        errors: list[str] = []
        warnings: list[str] = []
        consumables: list[str] = []

        valid_actions = {
            "aspirate", "dispense", "mix", "transfer", "incubate",
            "thermocycle", "shake", "centrifuge", "read_plate", "seal", "unseal",
        }

        for step in protocol.steps:
            if step.action not in valid_actions:
                errors.append(
                    f"Step {step.step_number}: unsupported action '{step.action}' for Hamilton"
                )
            if step.volume_ul and step.volume_ul > 1000:
                warnings.append(
                    f"Step {step.step_number}: volume {step.volume_ul} uL may require "
                    f"multi-dispense mode on Hamilton"
                )
            if step.tip_type:
                consumables.append(f"{step.tip_type} CO-RE tips")

        total_duration = sum(
            s.duration_seconds for s in protocol.steps if s.duration_seconds
        )

        return ProtocolValidationResult(
            is_valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
            estimated_duration_minutes=round(total_duration / 60.0, 1) if total_duration else None,
            required_consumables=sorted(set(consumables)),
        )

    @staticmethod
    def _build_venus_method(
        protocol: ProtocolDefinition,
        params: dict[str, Any],
    ) -> dict[str, Any]:
        """Convert ProtocolDefinition to Hamilton VENUS method JSON."""
        steps = []
        for step in protocol.steps:
            venus_step: dict[str, Any] = {
                "step_index": step.step_number,
                "command": step.action,
                "parameters": step.parameters,
            }
            if step.volume_ul is not None:
                venus_step["volume_ul"] = step.volume_ul
            if step.temperature_c is not None:
                venus_step["temperature_c"] = step.temperature_c
            if step.plate_position:
                venus_step["position"] = step.plate_position
            steps.append(venus_step)

        return {
            "method_name": protocol.name,
            "version": protocol.version,
            "steps": steps,
            "required_equipment": protocol.required_equipment,
            "metadata": params,
        }


# ── Beckman (Biomek) ────────────────────────────────────────────────


class BeckmanConnector(BaseLabConnector):
    """Connector for Beckman Coulter Biomek liquid handlers.

    Communicates with the Biomek REST service to manage methods and runs.
    """

    platform_type = WetlabPlatformType.BECKMAN

    async def connect(self) -> PlatformConnection:
        client = await self._get_client()
        try:
            resp = await client.get("/biomek/api/v1/health")
            resp.raise_for_status()
            data = resp.json()
            return PlatformConnection(
                platform_type=WetlabPlatformType.BECKMAN,
                api_url=self.api_url,
                status=ConnectionStatus.CONNECTED,
                last_heartbeat=datetime.now(UTC),
                capabilities=[
                    "liquid_handling",
                    "multi_channel",
                    "span8",
                    "gripper",
                    "barcode_reader",
                ],
                firmware_version=data.get("version", ""),
            )
        except httpx.HTTPError as exc:
            logger.error("beckman_connect_failed", error=str(exc))
            return PlatformConnection(
                platform_type=WetlabPlatformType.BECKMAN,
                api_url=self.api_url,
                status=ConnectionStatus.ERROR,
                capabilities=[],
            )

    async def disconnect(self) -> None:
        await self.close()

    async def get_status(self) -> RobotStatus:
        client = await self._get_client()
        try:
            resp = await client.get("/biomek/api/v1/instrument/status")
            resp.raise_for_status()
            data = resp.json()

            status_map = {
                "idle": RobotOperationalStatus.IDLE,
                "running": RobotOperationalStatus.RUNNING,
                "paused": RobotOperationalStatus.PAUSED,
                "error": RobotOperationalStatus.ERROR,
                "offline": RobotOperationalStatus.OFFLINE,
            }

            return RobotStatus(
                platform_type=WetlabPlatformType.BECKMAN,
                robot_id=data.get("instrument_id", "biomek-default"),
                status=status_map.get(
                    data.get("status", "idle"), RobotOperationalStatus.IDLE
                ),
                current_protocol=data.get("current_method"),
                current_step=data.get("current_step"),
                total_steps=data.get("total_steps"),
                error_state=data.get("error"),
            )
        except httpx.HTTPError as exc:
            logger.error("beckman_status_error", error=str(exc))
            return RobotStatus(
                platform_type=WetlabPlatformType.BECKMAN,
                robot_id="biomek-default",
                status=RobotOperationalStatus.OFFLINE,
                error_state=str(exc),
            )

    async def submit_protocol(
        self,
        protocol: ProtocolDefinition,
        experiment_params: dict[str, Any],
    ) -> str:
        client = await self._get_client()

        biomek_method = {
            "method_name": protocol.name,
            "version": protocol.version,
            "steps": [
                {
                    "index": s.step_number,
                    "action": s.action,
                    "volume_ul": s.volume_ul,
                    "temperature_c": s.temperature_c,
                    "duration_s": s.duration_seconds,
                    "position": s.plate_position,
                    "tip": s.tip_type,
                    "params": s.parameters,
                }
                for s in protocol.steps
            ],
            "experiment_params": experiment_params,
        }

        resp = await client.post("/biomek/api/v1/methods/run", json=biomek_method)
        resp.raise_for_status()
        run_id = resp.json()["run_id"]
        logger.info("beckman_run_started", run_id=run_id)
        return run_id

    async def get_results(self, run_id: str) -> dict[str, Any]:
        client = await self._get_client()
        resp = await client.get(f"/biomek/api/v1/runs/{run_id}/results")
        resp.raise_for_status()
        return resp.json()

    async def cancel_run(self, run_id: str) -> bool:
        client = await self._get_client()
        try:
            resp = await client.post(f"/biomek/api/v1/runs/{run_id}/cancel")
            resp.raise_for_status()
            logger.info("beckman_run_cancelled", run_id=run_id)
            return True
        except httpx.HTTPError as exc:
            logger.error("beckman_cancel_failed", run_id=run_id, error=str(exc))
            return False

    async def validate_protocol(
        self, protocol: ProtocolDefinition
    ) -> ProtocolValidationResult:
        errors: list[str] = []
        warnings: list[str] = []

        valid_actions = {
            "aspirate", "dispense", "mix", "transfer", "incubate",
            "shake", "seal", "unseal",
        }

        for step in protocol.steps:
            if step.action not in valid_actions:
                errors.append(
                    f"Step {step.step_number}: unsupported action '{step.action}' for Biomek"
                )

        total_duration = sum(
            s.duration_seconds for s in protocol.steps if s.duration_seconds
        )

        return ProtocolValidationResult(
            is_valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
            estimated_duration_minutes=round(total_duration / 60.0, 1) if total_duration else None,
        )


# ── Tecan (Fluent / EVO) ────────────────────────────────────────────


class TecanConnector(BaseLabConnector):
    """Connector for Tecan Fluent and EVO liquid handlers.

    Communicates with Tecan FluentControl / Freedom EVOware REST bridge.
    """

    platform_type = WetlabPlatformType.TECAN

    async def connect(self) -> PlatformConnection:
        client = await self._get_client()
        try:
            resp = await client.get("/fluentcontrol/api/v1/status")
            resp.raise_for_status()
            data = resp.json()
            return PlatformConnection(
                platform_type=WetlabPlatformType.TECAN,
                api_url=self.api_url,
                status=ConnectionStatus.CONNECTED,
                last_heartbeat=datetime.now(UTC),
                capabilities=[
                    "liquid_handling",
                    "multi_channel_arm",
                    "robotic_manipulator",
                    "carrier_system",
                    "wash_station",
                ],
                firmware_version=data.get("version", ""),
            )
        except httpx.HTTPError as exc:
            logger.error("tecan_connect_failed", error=str(exc))
            return PlatformConnection(
                platform_type=WetlabPlatformType.TECAN,
                api_url=self.api_url,
                status=ConnectionStatus.ERROR,
                capabilities=[],
            )

    async def disconnect(self) -> None:
        await self.close()

    async def get_status(self) -> RobotStatus:
        client = await self._get_client()
        try:
            resp = await client.get("/fluentcontrol/api/v1/instrument")
            resp.raise_for_status()
            data = resp.json()

            status_map = {
                "idle": RobotOperationalStatus.IDLE,
                "running": RobotOperationalStatus.RUNNING,
                "paused": RobotOperationalStatus.PAUSED,
                "error": RobotOperationalStatus.ERROR,
            }

            return RobotStatus(
                platform_type=WetlabPlatformType.TECAN,
                robot_id=data.get("serial_number", "tecan-default"),
                status=status_map.get(
                    data.get("state", "idle"), RobotOperationalStatus.IDLE
                ),
                current_protocol=data.get("current_script"),
                current_step=data.get("current_step_index"),
                total_steps=data.get("total_steps"),
                error_state=data.get("error_description"),
            )
        except httpx.HTTPError as exc:
            logger.error("tecan_status_error", error=str(exc))
            return RobotStatus(
                platform_type=WetlabPlatformType.TECAN,
                robot_id="tecan-default",
                status=RobotOperationalStatus.OFFLINE,
                error_state=str(exc),
            )

    async def submit_protocol(
        self,
        protocol: ProtocolDefinition,
        experiment_params: dict[str, Any],
    ) -> str:
        client = await self._get_client()

        tecan_script = {
            "script_name": protocol.name,
            "version": protocol.version,
            "steps": [
                {
                    "index": s.step_number,
                    "command": s.action,
                    "volume_ul": s.volume_ul,
                    "temperature_c": s.temperature_c,
                    "duration_s": s.duration_seconds,
                    "carrier_position": s.plate_position,
                    "tip_type": s.tip_type,
                    "parameters": s.parameters,
                }
                for s in protocol.steps
            ],
            "metadata": experiment_params,
        }

        resp = await client.post(
            "/fluentcontrol/api/v1/scripts/execute", json=tecan_script
        )
        resp.raise_for_status()
        run_id = resp.json()["execution_id"]
        logger.info("tecan_run_started", run_id=run_id)
        return run_id

    async def get_results(self, run_id: str) -> dict[str, Any]:
        client = await self._get_client()
        resp = await client.get(
            f"/fluentcontrol/api/v1/executions/{run_id}/results"
        )
        resp.raise_for_status()
        return resp.json()

    async def cancel_run(self, run_id: str) -> bool:
        client = await self._get_client()
        try:
            resp = await client.post(
                f"/fluentcontrol/api/v1/executions/{run_id}/abort"
            )
            resp.raise_for_status()
            logger.info("tecan_run_cancelled", run_id=run_id)
            return True
        except httpx.HTTPError as exc:
            logger.error("tecan_cancel_failed", run_id=run_id, error=str(exc))
            return False

    async def validate_protocol(
        self, protocol: ProtocolDefinition
    ) -> ProtocolValidationResult:
        errors: list[str] = []
        warnings: list[str] = []

        valid_actions = {
            "aspirate", "dispense", "mix", "transfer", "incubate",
            "thermocycle", "shake", "centrifuge", "read_plate",
        }

        for step in protocol.steps:
            if step.action not in valid_actions:
                errors.append(
                    f"Step {step.step_number}: unsupported action '{step.action}' for Tecan"
                )

        total_duration = sum(
            s.duration_seconds for s in protocol.steps if s.duration_seconds
        )

        return ProtocolValidationResult(
            is_valid=len(errors) == 0,
            errors=errors,
            warnings=warnings,
            estimated_duration_minutes=round(total_duration / 60.0, 1) if total_duration else None,
        )


# ── Benchling LIMS ───────────────────────────────────────────────────


class BenchlingConnector(BaseLabConnector):
    """Integration with Benchling LIMS for sample tracking, notebook
    entries, and inventory management.

    Uses the Benchling REST API v2 for authenticated access.
    """

    platform_type = WetlabPlatformType.BENCHLING

    def __init__(self, api_url: str, api_key: str, timeout: float = 30.0) -> None:
        super().__init__(api_url, timeout)
        self.api_key = api_key

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                base_url=self.api_url,
                timeout=self.timeout,
                headers={
                    "Authorization": f"Basic {self.api_key}",
                    "Content-Type": "application/json",
                },
            )
        return self._client

    async def connect(self) -> PlatformConnection:
        client = await self._get_client()
        try:
            resp = await client.get("/api/v2/registries")
            resp.raise_for_status()
            return PlatformConnection(
                platform_type=WetlabPlatformType.BENCHLING,
                api_url=self.api_url,
                status=ConnectionStatus.CONNECTED,
                last_heartbeat=datetime.now(UTC),
                capabilities=[
                    "sample_tracking",
                    "notebook_entries",
                    "inventory",
                    "schema_management",
                    "workflow_management",
                    "registration",
                ],
            )
        except httpx.HTTPError as exc:
            logger.error("benchling_connect_failed", error=str(exc))
            return PlatformConnection(
                platform_type=WetlabPlatformType.BENCHLING,
                api_url=self.api_url,
                status=ConnectionStatus.ERROR,
                capabilities=[],
            )

    async def disconnect(self) -> None:
        await self.close()

    async def get_status(self) -> RobotStatus:
        """Benchling is a LIMS, not a robot. Returns a synthetic status."""
        conn = await self.connect()
        op_status = (
            RobotOperationalStatus.IDLE
            if conn.status == ConnectionStatus.CONNECTED
            else RobotOperationalStatus.OFFLINE
        )
        return RobotStatus(
            platform_type=WetlabPlatformType.BENCHLING,
            robot_id="benchling-lims",
            status=op_status,
        )

    async def submit_protocol(
        self,
        protocol: ProtocolDefinition,
        experiment_params: dict[str, Any],
    ) -> str:
        """Create a Benchling notebook entry for the protocol."""
        client = await self._get_client()

        step_text_parts: list[str] = []
        for step in protocol.steps:
            step_text_parts.append(
                f"Step {step.step_number}: {step.action}"
                + (f" ({step.volume_ul} uL)" if step.volume_ul else "")
                + (f" at {step.temperature_c}C" if step.temperature_c is not None else "")
            )
        protocol_text = "\n".join(step_text_parts)

        entry_payload = {
            "name": f"Protocol: {protocol.name} v{protocol.version}",
            "entryTemplateId": experiment_params.get("template_id"),
            "fields": {
                "Protocol Name": {"value": protocol.name},
                "Version": {"value": protocol.version},
                "Steps": {"value": protocol_text},
            },
        }
        if experiment_params.get("folder_id"):
            entry_payload["folderId"] = experiment_params["folder_id"]

        resp = await client.post("/api/v2/entries", json=entry_payload)
        resp.raise_for_status()
        entry_id = resp.json()["id"]
        logger.info("benchling_entry_created", entry_id=entry_id)
        return entry_id

    async def get_results(self, run_id: str) -> dict[str, Any]:
        """Retrieve a Benchling entry by ID."""
        client = await self._get_client()
        resp = await client.get(f"/api/v2/entries/{run_id}")
        resp.raise_for_status()
        return resp.json()

    async def cancel_run(self, run_id: str) -> bool:
        """Archive a Benchling entry (closest equivalent to cancel)."""
        client = await self._get_client()
        try:
            resp = await client.patch(
                f"/api/v2/entries/{run_id}",
                json={"fields": {"Status": {"value": "Cancelled"}}},
            )
            resp.raise_for_status()
            return True
        except httpx.HTTPError:
            return False

    async def validate_protocol(
        self, protocol: ProtocolDefinition
    ) -> ProtocolValidationResult:
        """Benchling accepts all protocols; validation is informational."""
        return ProtocolValidationResult(
            is_valid=True,
            warnings=["Benchling LIMS does not enforce protocol step validation"],
        )

    # ── Benchling-specific helpers ────────────────────────────────────

    async def create_sample_entries(
        self, samples: list[dict[str, Any]], schema_id: str
    ) -> list[str]:
        """Register samples in Benchling inventory.

        Returns the list of created entity IDs.
        """
        client = await self._get_client()
        entity_ids: list[str] = []

        for sample in samples:
            payload = {
                "name": sample.get("sample_id", "unnamed"),
                "schemaId": schema_id,
                "fields": sample.get("metadata", {}),
            }
            resp = await client.post(
                "/api/v2/custom-entities", json=payload
            )
            resp.raise_for_status()
            entity_ids.append(resp.json()["id"])

        logger.info("benchling_samples_created", count=len(entity_ids))
        return entity_ids

    async def create_notebook_entry(
        self,
        name: str,
        content: str,
        folder_id: str | None = None,
    ) -> dict[str, Any]:
        """Create a notebook entry with free-text content."""
        client = await self._get_client()
        payload: dict[str, Any] = {"name": name}
        if folder_id:
            payload["folderId"] = folder_id

        resp = await client.post("/api/v2/entries", json=payload)
        resp.raise_for_status()
        entry = resp.json()

        # Append content as a text block
        await client.post(
            f"/api/v2/entries/{entry['id']}:appendToEntry",
            json={"content": content},
        )
        return entry

    async def search_inventory(
        self, query: str, schema_id: str | None = None
    ) -> list[dict[str, Any]]:
        """Search Benchling inventory for entities matching a query."""
        client = await self._get_client()
        params: dict[str, str] = {"query": query}
        if schema_id:
            params["schemaId"] = schema_id

        resp = await client.get("/api/v2/custom-entities", params=params)
        resp.raise_for_status()
        return resp.json().get("customEntities", [])


# ── Connector Factory ────────────────────────────────────────────────


class ConnectorFactory:
    """Factory for obtaining the correct connector for a given platform type."""

    @staticmethod
    def get_connector(
        platform_type: WetlabPlatformType,
        *,
        opentrons_url: str = "",
        hamilton_url: str = "",
        beckman_url: str = "",
        tecan_url: str = "",
        benchling_url: str = "",
        benchling_api_key: str = "",
        timeout: float = 30.0,
    ) -> BaseLabConnector:
        """Instantiate and return the appropriate connector.

        Raises ``ValueError`` if the platform URL is not configured.
        """
        if platform_type == WetlabPlatformType.OPENTRONS:
            if not opentrons_url:
                raise ValueError("Opentrons API URL is not configured")
            return OpentronsConnector(opentrons_url, timeout=timeout)

        if platform_type == WetlabPlatformType.HAMILTON:
            if not hamilton_url:
                raise ValueError("Hamilton API URL is not configured")
            return HamiltonConnector(hamilton_url, timeout=timeout)

        if platform_type == WetlabPlatformType.BECKMAN:
            if not beckman_url:
                raise ValueError("Beckman API URL is not configured")
            return BeckmanConnector(beckman_url, timeout=timeout)

        if platform_type == WetlabPlatformType.TECAN:
            if not tecan_url:
                raise ValueError("Tecan API URL is not configured")
            return TecanConnector(tecan_url, timeout=timeout)

        if platform_type == WetlabPlatformType.BENCHLING:
            if not benchling_url:
                raise ValueError("Benchling tenant URL is not configured")
            return BenchlingConnector(
                benchling_url, api_key=benchling_api_key, timeout=timeout
            )

        raise ValueError(f"Unsupported platform type: {platform_type}")


# ── Helpers ──────────────────────────────────────────────────────────


def _map_action_to_opentrons(action: str) -> str:
    """Map a generic protocol action name to an Opentrons command type."""
    mapping = {
        "aspirate": "aspirate",
        "dispense": "dispense",
        "mix": "mix",
        "transfer": "moveToWell",
        "incubate": "waitForDuration",
        "thermocycle": "thermocycler/runProfile",
        "shake": "heaterShaker/setAndWaitForShakeSpeed",
        "read_plate": "absorbanceReader/read",
        "seal": "thermocycler/closeLid",
        "unseal": "thermocycler/openLid",
    }
    return mapping.get(action, action)
