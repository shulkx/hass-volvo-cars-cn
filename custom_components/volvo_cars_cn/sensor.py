"""Fuel amount and range."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import UnitOfLength, UnitOfVolume
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import VolvoConfigEntry
from .api.proto import fuel_pb2
from .api.services import DataSource
from .entity import VolvoEntity, VolvoEntityDescription

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class VolvoSensorEntityDescription(VolvoEntityDescription, SensorEntityDescription):
    """Describes a Volvo sensor."""

    value_fn: Callable[[fuel_pb2.Fuel], float | int | None]


SENSORS: tuple[VolvoSensorEntityDescription, ...] = (
    VolvoSensorEntityDescription(
        key="fuel_amount",
        translation_key="fuel_amount",
        source=DataSource.FUEL,
        device_class=SensorDeviceClass.VOLUME_STORAGE,
        native_unit_of_measurement=UnitOfVolume.LITERS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda fuel: fuel.fuel_amount_liters,
    ),
    VolvoSensorEntityDescription(
        key="distance_to_empty",
        translation_key="distance_to_empty",
        source=DataSource.FUEL,
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda fuel: fuel.distance_to_empty_km,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VolvoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up sensors for each car."""
    async_add_entities(
        VolvoSensor(coordinator, description)
        for coordinator in entry.runtime_data.coordinators.values()
        for description in SENSORS
    )


class VolvoSensor(VolvoEntity, SensorEntity):
    """A fuel sensor."""

    entity_description: VolvoSensorEntityDescription

    @property
    def native_value(self) -> float | int | None:
        """Current value; unknown while the car has sent no fuel data."""
        fuel = self.state_message
        if not fuel.ListFields():
            return None  # empty, not 0 L and 0 km
        return self.entity_description.value_fn(fuel)
