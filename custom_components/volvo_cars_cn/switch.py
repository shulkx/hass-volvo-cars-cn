"""Air purification (pre-cleaning) switch."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import VolvoConfigEntry
from .api.proto import pre_cleaning_pb2
from .api.services import DataSource
from .entity import VolvoEntityDescription, VolvoTargetEntity

PARALLEL_UPDATES = 1

RunningStatus = pre_cleaning_pb2.PreCleaning.RunningStatus


@dataclass(frozen=True, kw_only=True)
class VolvoSwitchEntityDescription(VolvoEntityDescription, SwitchEntityDescription):
    """Describes a Volvo switch."""


PRE_CLEANING_DESCRIPTION = VolvoSwitchEntityDescription(
    key="pre_cleaning", translation_key="pre_cleaning", source=DataSource.PRE_CLEANING
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VolvoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the air purification switch of each car."""
    async_add_entities(
        VolvoPreCleaningSwitch(coordinator, PRE_CLEANING_DESCRIPTION)
        for coordinator in entry.runtime_data.coordinators.values()
    )


class VolvoPreCleaningSwitch(VolvoTargetEntity, SwitchEntity):
    """Starts and stops air purification."""

    entity_description: VolvoSwitchEntityDescription

    @property
    def reported_state(self) -> bool:
        """Running or about to run. Never having run counts as off."""
        return self.state_message.running_status in (
            RunningStatus.RUNNING_STATUS_ON,
            RunningStatus.RUNNING_STATUS_PENDING,
        )

    @property
    def is_on(self) -> bool:
        """The requested state while waiting for the car, else the reported one."""
        return self._target if self._target is not None else self.reported_state

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Start air purification."""
        await self.async_request_state(
            True, lambda: self.coordinator.commands.async_pre_cleaning(start=True)
        )

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Stop air purification."""
        await self.async_request_state(
            False, lambda: self.coordinator.commands.async_pre_cleaning(start=False)
        )
