"""Air purification (pre-cleaning), remote start and remote climate switches."""

from __future__ import annotations

from abc import abstractmethod
import asyncio
from dataclasses import dataclass
from typing import Any

from homeassistant.components.switch import (
    DOMAIN as SWITCH_DOMAIN,
    SwitchEntity,
    SwitchEntityDescription,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import VolvoConfigEntry
from .api.capabilities import Capability
from .api.commands import CommandResult
from .api.errors import CommandError, engine_start_error_key, parking_climate_error_key
from .api.proto import (
    engine_remote_start_pb2,
    parking_climatization_pb2,
    pre_cleaning_pb2,
)
from .api.services import DataSource
from .const import CONFIRM_TIMEOUT, DOMAIN, START_REPORT_TIMEOUT
from .coordinator import VolvoVehicleCoordinator
from .entity import (
    VolvoEntityDescription,
    VolvoTargetEntity,
    async_add_vehicle_entities,
)

# Each switch queues its own commands. A limit here would also make stopping the
# engine wait for air purification, or for another car.
PARALLEL_UPDATES = 0

PreCleaning = pre_cleaning_pb2.PreCleaning
RunningStatus = PreCleaning.RunningStatus
EngineRemoteStart = engine_remote_start_pb2.EngineRemoteStart
EngineStatus = EngineRemoteStart.RunningStatus
ParkingClimatization = parking_climatization_pb2.ParkingClimatization
ClimateStatus = ParkingClimatization.RunningStatus


@dataclass(frozen=True, kw_only=True)
class VolvoSwitchEntityDescription(VolvoEntityDescription, SwitchEntityDescription):
    """Describes a Volvo switch."""


PRE_CLEANING_DESCRIPTION = VolvoSwitchEntityDescription(
    key="pre_cleaning",
    translation_key="pre_cleaning",
    source=DataSource.PRE_CLEANING,
    capabilities=(Capability.AIR_PURIFICATION,),
)

ENGINE_REMOTE_START_DESCRIPTION = VolvoSwitchEntityDescription(
    key="engine_remote_start",
    translation_key="engine_remote_start",
    source=DataSource.ENGINE_REMOTE_START,
    capabilities=(Capability.ENGINE_REMOTE_START,),
)

PARKING_CLIMATE_DESCRIPTION = VolvoSwitchEntityDescription(
    key="parking_climate",
    translation_key="parking_climate",
    source=DataSource.PARKING_CLIMATE,
    capabilities=(Capability.PARKING_CLIMATE,),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VolvoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the switches of each car."""
    async_add_vehicle_entities(
        hass,
        entry,
        async_add_entities,
        SWITCH_DOMAIN,
        (PRE_CLEANING_DESCRIPTION,),
        VolvoPreCleaningSwitch,
    )
    async_add_vehicle_entities(
        hass,
        entry,
        async_add_entities,
        SWITCH_DOMAIN,
        (ENGINE_REMOTE_START_DESCRIPTION,),
        VolvoEngineRemoteStartSwitch,
    )
    async_add_vehicle_entities(
        hass,
        entry,
        async_add_entities,
        SWITCH_DOMAIN,
        (PARKING_CLIMATE_DESCRIPTION,),
        VolvoParkingClimateSwitch,
    )


class VolvoSwitch(VolvoTargetEntity, SwitchEntity):
    """A function of the car that is switched on and off by command."""

    entity_description: VolvoSwitchEntityDescription

    def __init__(
        self, coordinator: VolvoVehicleCoordinator, description: VolvoSwitchEntityDescription
    ) -> None:
        """Initialize."""
        super().__init__(coordinator, description)
        self._command_lock = asyncio.Lock()

    @property
    def is_on(self) -> bool | None:
        """The requested state while waiting for the car, else the reported one."""
        return self._target if self._target is not None else self.reported_state


class VolvoPreCleaningSwitch(VolvoSwitch):
    """Starts and stops air purification."""

    state_message: PreCleaning

    @property
    def reported_state(self) -> bool:
        """Running or about to run. Never having run counts as off."""
        return self.state_message.running_status in (
            RunningStatus.RUNNING_STATUS_ON,
            RunningStatus.RUNNING_STATUS_PENDING,
        )

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Start air purification."""
        async with self._command_lock:
            await self.async_request_state(
                True, lambda: self.coordinator.commands.async_pre_cleaning(start=True)
            )

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Stop air purification."""
        async with self._command_lock:
            await self.async_request_state(
                False, lambda: self.coordinator.commands.async_pre_cleaning(start=False)
            )


class VolvoStartSwitch(VolvoSwitch):
    """Starts something in the car that the car may refuse to start.

    When the car refuses, the command only fails with a general status, or
    even succeeds; the reason is in the state the car reports with it. So
    after a start the switch waits a moment for that report and fails with the
    car's reason.

    Like in the official app, no start is sent while it runs or starts.
    """

    # Time of the last report before the start command; later ones are news.
    _reported_before: tuple[int, int] = (0, 0)

    @abstractmethod
    async def async_send_start(self) -> CommandResult:
        """Send the start command."""

    @property
    @abstractmethod
    def reported_error(self) -> str | None:
        """Why it did not start, by the car's last report; may be an old one."""

    @abstractmethod
    def start_failed(self, error: str) -> HomeAssistantError | None:
        """The error to raise for the car's reason; None if it is no failure."""

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Start, unless it runs or starts already."""
        if self._is_started():
            return
        try:
            async with self._command_lock:
                if self._is_started():
                    return
                self._reported_before = self._report_time
                await self.async_request_state(True, self.async_send_start)
        except HomeAssistantError as err:
            if isinstance(err.__cause__, CommandError) and (
                error := await self._async_wait_for_start_error()
            ):
                if failure := self.start_failed(error):
                    raise failure from err
                return
            raise
        # Outside the lock: a stop does not have to wait for this
        if error := await self._async_wait_for_start_error():
            if self._start_has_failed:
                self._clear_target()
                self.async_write_ha_state()
            if failure := self.start_failed(error):
                raise failure

    def _is_started(self) -> bool:
        """Whether it runs, or was asked to start and may still do so."""
        return self._target if self._target is not None else bool(self.reported_state)

    @property
    def _report_time(self) -> tuple[int, int]:
        """When the car reported the current state, by its own clock."""
        timestamp = self.state_message.timestamp  # type: ignore[attr-defined]
        return (timestamp.seconds, timestamp.nanos)

    @property
    def _start_error(self) -> str | None:
        """Why the start failed, if the car reported it since the command was sent."""
        return self.reported_error if self._report_time > self._reported_before else None

    async def _async_wait_for_start_error(self) -> str | None:
        """Wait a moment for the car to report how the start went.

        Return the error, or None if it runs or nothing was reported.
        """
        updated = asyncio.Event()
        remove_listener = self.coordinator.async_add_listener(updated.set)
        try:
            async with asyncio.timeout(START_REPORT_TIMEOUT):
                while self.available and not self.reported_state:
                    if error := self._start_error:
                        return error
                    updated.clear()
                    await updated.wait()
        except TimeoutError:
            pass
        finally:
            remove_listener()
        return None

    @property
    def _start_has_failed(self) -> bool:
        """Whether the start command has ended and the car reported an error."""
        return bool(
            self._target
            and self._cancel_timeout is not None
            and self.available
            and self._start_error
        )

    @callback
    def _handle_coordinator_update(self) -> None:
        # An error reported after the command's result ends the transition;
        # the status sensor shows it.
        if self._start_has_failed:
            self._clear_target()
        super()._handle_coordinator_update()


class VolvoEngineRemoteStartSwitch(VolvoStartSwitch):
    """Starts the engine remotely and stops it again.

    On means what it means in the official app: the car reports that a remote
    start is running. The car's usage mode plays no part.

    The car allows only two remote starts before it has to be started with the
    key, so none may be wasted.
    """

    state_message: EngineRemoteStart

    @property
    def reported_state(self) -> bool:
        """Whether the car reports a running remote start."""
        return self.state_message.running_status == EngineStatus.RUNNING_STATUS_RUNNING

    async def async_send_start(self) -> CommandResult:
        """Start the engine for the set number of minutes."""
        return await self.coordinator.commands.async_engine_start(
            self.coordinator.engine_runtime_minutes
        )

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Stop the engine. Sent whatever the reported state is, to be safe."""
        async with self._command_lock:
            await self.async_request_state(
                False, self.coordinator.commands.async_engine_stop
            )

    def _is_started(self) -> bool:
        state = self.state_message
        if self._target is None and state.running_status == EngineStatus.RUNNING_STATUS_STARTING:
            # Started elsewhere. An old report must not block starts for good.
            age = dt_util.utcnow().timestamp() - state.timestamp.seconds
            return age < CONFIRM_TIMEOUT
        return super()._is_started()

    @property
    def reported_error(self) -> str | None:
        """The error of a remote start that neither runs nor starts.

        An error next to "starting" or "running" is left from an earlier start.
        """
        if self.state_message.running_status in (
            EngineStatus.RUNNING_STATUS_STARTING,
            EngineStatus.RUNNING_STATUS_RUNNING,
        ):
            return None
        return engine_start_error_key(self.state_message.error)

    def start_failed(self, error: str) -> HomeAssistantError:
        """Every reason is a failure."""
        return HomeAssistantError(
            translation_domain=DOMAIN, translation_key=f"engine_start_{error}"
        )


class VolvoParkingClimateSwitch(VolvoStartSwitch):
    """Starts and stops the climate control of the parked car.

    A switch and not a climate entity because, like in the official app, there
    is nothing to set: the car uses its own temperature and heating settings.
    """

    state_message: ParkingClimatization

    @property
    def reported_state(self) -> bool:
        """Whether the car reports it runs. In the app, pending counts as off."""
        return self.state_message.running_status == ClimateStatus.RUNNING_STATUS_ON

    async def async_send_start(self) -> CommandResult:
        """Start with the settings from the car's last report."""
        return await self.coordinator.commands.async_parking_climate_start(self.state_message)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Stop the climate control. Sent whatever the reported state is."""
        async with self._command_lock:
            await self.async_request_state(
                False, self.coordinator.commands.async_parking_climate_stop
            )

    @property
    def reported_error(self) -> str | None:
        """The reason of a run that did not start or that ended early."""
        if self.state_message.running_status in (
            ClimateStatus.RUNNING_STATUS_ON,
            ClimateStatus.RUNNING_STATUS_PENDING,
        ):
            return None
        return parking_climate_error_key(self.state_message.errors)

    def start_failed(self, error: str) -> HomeAssistantError | None:
        """A cabin that is comfortable already is no failure, as in the app."""
        if error == "not_needed":
            return None
        return HomeAssistantError(
            translation_domain=DOMAIN, translation_key=f"climate_start_{error}"
        )
