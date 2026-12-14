"""Doors, windows, hood and tailgate."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import VolvoConfigEntry
from .api.proto import exterior_pb2
from .api.services import DataSource
from .entity import VolvoEntity, VolvoEntityDescription

PARALLEL_UPDATES = 0

Exterior = exterior_pb2.Exterior
OpenStatus = Exterior.OpenStatus


def _is_open(status: int) -> bool | None:
    """Open or ajar counts as open; unreported is unknown."""
    if status in (OpenStatus.OPEN_STATUS_OPEN, OpenStatus.OPEN_STATUS_AJAR):
        return True
    if status == OpenStatus.OPEN_STATUS_CLOSED:
        return False
    return None


@dataclass(frozen=True, kw_only=True)
class VolvoBinarySensorEntityDescription(
    VolvoEntityDescription, BinarySensorEntityDescription
):
    """Describes a Volvo binary sensor."""

    value_fn: Callable[[Exterior], bool | None]
    source: DataSource | None = DataSource.EXTERIOR


def _opening(
    key: str, device_class: BinarySensorDeviceClass
) -> VolvoBinarySensorEntityDescription:
    return VolvoBinarySensorEntityDescription(
        key=key,
        translation_key=key,
        device_class=device_class,
        value_fn=lambda exterior: _is_open(getattr(exterior, key)),
    )


BINARY_SENSORS: tuple[VolvoBinarySensorEntityDescription, ...] = (
    _opening("front_left_door", BinarySensorDeviceClass.DOOR),
    _opening("front_right_door", BinarySensorDeviceClass.DOOR),
    _opening("rear_left_door", BinarySensorDeviceClass.DOOR),
    _opening("rear_right_door", BinarySensorDeviceClass.DOOR),
    _opening("front_left_window", BinarySensorDeviceClass.WINDOW),
    _opening("front_right_window", BinarySensorDeviceClass.WINDOW),
    _opening("rear_left_window", BinarySensorDeviceClass.WINDOW),
    _opening("rear_right_window", BinarySensorDeviceClass.WINDOW),
    _opening("hood", BinarySensorDeviceClass.OPENING),
    _opening("tailgate", BinarySensorDeviceClass.OPENING),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VolvoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up binary sensors for each car."""
    async_add_entities(
        VolvoBinarySensor(coordinator, description)
        for coordinator in entry.runtime_data.coordinators.values()
        for description in BINARY_SENSORS
    )


class VolvoBinarySensor(VolvoEntity, BinarySensorEntity):
    """A door, window, hood or tailgate."""

    entity_description: VolvoBinarySensorEntityDescription

    @property
    def is_on(self) -> bool | None:
        """Open."""
        return self.entity_description.value_fn(self.state_message)
