"""How long a remote start lets the engine run."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.number import (
    DOMAIN as NUMBER_DOMAIN,
    NumberDeviceClass,
    NumberEntityDescription,
    NumberMode,
    RestoreNumber,
)
from homeassistant.const import UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import VolvoConfigEntry
from .api.capabilities import Capability
from .entity import VolvoEntity, VolvoEntityDescription, async_add_vehicle_entities

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class VolvoNumberEntityDescription(VolvoEntityDescription, NumberEntityDescription):
    """Describes a Volvo number."""


# The range of the official app. No entity category: the device page then shows
# it with the remote start switch instead of in a section of its own.
ENGINE_RUNTIME_DESCRIPTION = VolvoNumberEntityDescription(
    key="engine_remote_start_duration",
    translation_key="engine_remote_start_duration",
    capabilities=(Capability.ENGINE_REMOTE_START,),
    device_class=NumberDeviceClass.DURATION,
    mode=NumberMode.SLIDER,
    native_min_value=1,
    native_max_value=15,
    native_step=1,
    native_unit_of_measurement=UnitOfTime.MINUTES,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VolvoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the remote start duration of each car."""
    async_add_vehicle_entities(
        hass,
        entry,
        async_add_entities,
        NUMBER_DOMAIN,
        (ENGINE_RUNTIME_DESCRIPTION,),
        VolvoEngineRuntimeNumber,
    )


class VolvoEngineRuntimeNumber(VolvoEntity, RestoreNumber):
    """How long the next remote start runs.

    A setting of Home Assistant, not of the car: it is sent with the start
    command. Changing it does not affect an engine that is running already.
    """

    entity_description: VolvoNumberEntityDescription

    async def async_added_to_hass(self) -> None:
        """Restore the setting."""
        await super().async_added_to_hass()
        if (last := await self.async_get_last_number_data()) and last.native_value:
            self.coordinator.engine_runtime_minutes = int(last.native_value)

    @property
    def native_value(self) -> int:
        """The minutes the next remote start will ask for."""
        return self.coordinator.engine_runtime_minutes

    async def async_set_native_value(self, value: float) -> None:
        """Change the setting."""
        self.coordinator.engine_runtime_minutes = int(value)
        self.async_write_ha_state()
