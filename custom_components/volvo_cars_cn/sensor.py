"""Fuel amount and range; air purification status and end time; unlock deadline."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import UnitOfLength, UnitOfVolume
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import StateType

from . import VolvoConfigEntry
from .api.proto import pre_cleaning_pb2, timestamp_pb2
from .api.services import DataSource
from .entity import VolvoEntity, VolvoEntityDescription

PARALLEL_UPDATES = 0

PreCleaning = pre_cleaning_pb2.PreCleaning
RunningStatus = PreCleaning.RunningStatus
ErrorType = PreCleaning.ErrorType

PRE_CLEANING_STATES = ["running", "starting", "off", "interrupted", "error"]


@dataclass(frozen=True, kw_only=True)
class VolvoSensorEntityDescription(VolvoEntityDescription, SensorEntityDescription):
    """Describes a Volvo sensor.

    ``value_fn`` gets the latest state message of ``source``.
    """

    value_fn: Callable[[Any], StateType | datetime]


def end_time_description(
    key: str, source: DataSource, is_active: Callable[[Any], bool]
) -> VolvoSensorEntityDescription:
    """Describe the end time sensor of a function that runs for a set time.

    The state of such a function (air purification, engine remote start,
    parking climate) has an ``ending_at`` field. The sensor shows it while
    ``is_active`` says the function runs, and is unknown otherwise, so it
    never shows the end of an earlier run. Each function gets its own sensor,
    named after the function by its translation key.
    """

    def value(state: Any) -> datetime | None:
        if not is_active(state) or not state.HasField("ending_at"):
            return None
        return _to_datetime(state.ending_at)

    return VolvoSensorEntityDescription(
        key=f"{key}_end_time",
        translation_key=f"{key}_end_time",
        source=source,
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=value,
    )


def _to_datetime(timestamp: timestamp_pb2.Timestamp) -> datetime:
    """A car time, to the second."""
    return datetime.fromtimestamp(timestamp.seconds, UTC)


def _pre_cleaning_status(state: PreCleaning) -> str:
    """Running, starting, off, interrupted or error.

    A run that the car ended early stays "interrupted" until the car reports
    the next run, so it shows in the history and can trigger automations. (The
    official app shows it only for 30 seconds.) A run stopped by command ends
    without an error and is "off". Empty state means it never ran: "off".
    """
    if state.running_status == RunningStatus.RUNNING_STATUS_ON:
        return "running"
    if state.running_status == RunningStatus.RUNNING_STATUS_PENDING:
        return "starting"
    if state.error == ErrorType.ERROR_TYPE_INTERRUPTED:
        return "interrupted"
    if state.error == ErrorType.ERROR_TYPE_GENERIC_ERROR:
        return "error"
    return "off"


def _pre_cleaning_active(state: PreCleaning) -> bool:
    return state.running_status in (
        RunningStatus.RUNNING_STATUS_ON,
        RunningStatus.RUNNING_STATUS_PENDING,
    )


SENSORS: tuple[VolvoSensorEntityDescription, ...] = (
    VolvoSensorEntityDescription(
        key="fuel_amount",
        translation_key="fuel_amount",
        source=DataSource.FUEL,
        device_class=SensorDeviceClass.VOLUME_STORAGE,
        native_unit_of_measurement=UnitOfVolume.LITERS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        # Empty fuel data is unknown, not 0 L
        value_fn=lambda fuel: fuel.fuel_amount_liters if fuel.ListFields() else None,
    ),
    VolvoSensorEntityDescription(
        key="distance_to_empty",
        translation_key="distance_to_empty",
        source=DataSource.FUEL,
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda fuel: fuel.distance_to_empty_km if fuel.ListFields() else None,
    ),
    VolvoSensorEntityDescription(
        key="pre_cleaning_status",
        translation_key="pre_cleaning_status",
        source=DataSource.PRE_CLEANING,
        device_class=SensorDeviceClass.ENUM,
        options=PRE_CLEANING_STATES,
        value_fn=_pre_cleaning_status,
    ),
    end_time_description("pre_cleaning", DataSource.PRE_CLEANING, _pre_cleaning_active),
)


@dataclass(frozen=True, kw_only=True)
class VolvoReadyToUnlockSensorEntityDescription(
    VolvoEntityDescription, SensorEntityDescription
):
    """Describes the unlock deadline sensor; its value is in the coordinator."""


READY_TO_UNLOCK_DESCRIPTION = VolvoReadyToUnlockSensorEntityDescription(
    key="ready_to_unlock_until",
    translation_key="ready_to_unlock_until",
    source=DataSource.EXTERIOR,
    device_class=SensorDeviceClass.TIMESTAMP,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VolvoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up sensors for each car."""
    coordinators = entry.runtime_data.coordinators.values()
    async_add_entities(
        [
            *(
                VolvoSensor(coordinator, description)
                for coordinator in coordinators
                for description in SENSORS
            ),
            *(
                VolvoReadyToUnlockSensor(coordinator, READY_TO_UNLOCK_DESCRIPTION)
                for coordinator in coordinators
            ),
        ]
    )


class VolvoSensor(VolvoEntity, SensorEntity):
    """A value from one of the car's states."""

    entity_description: VolvoSensorEntityDescription

    @property
    def native_value(self) -> StateType | datetime:
        """Current value, from the latest state of the sensor's source."""
        return self.entity_description.value_fn(self.state_message)


class VolvoReadyToUnlockSensor(VolvoEntity, SensorEntity):
    """Until when pulling the tailgate handle unlocks the car.

    Set for the two minutes after a remote unlock that the car answered with
    "ready to unlock"; unknown otherwise.
    """

    entity_description: VolvoReadyToUnlockSensorEntityDescription

    @property
    def native_value(self) -> datetime | None:
        """The deadline of the current ready-to-unlock window."""
        return self.coordinator.ready_to_unlock_until
