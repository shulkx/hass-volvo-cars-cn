"""Refresh vehicle status button."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import VolvoConfigEntry
from .entity import VolvoEntity, VolvoEntityDescription

PARALLEL_UPDATES = 1


@dataclass(frozen=True, kw_only=True)
class VolvoButtonEntityDescription(VolvoEntityDescription, ButtonEntityDescription):
    """Describes a Volvo button."""


REFRESH_DESCRIPTION = VolvoButtonEntityDescription(key="refresh", translation_key="refresh")


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VolvoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the refresh button of each car."""
    async_add_entities(
        VolvoRefreshButton(coordinator, REFRESH_DESCRIPTION)
        for coordinator in entry.runtime_data.coordinators.values()
    )


class VolvoRefreshButton(VolvoEntity, ButtonEntity):
    """Asks the car to report its state now.

    This wakes the car and uses its 12 V battery, so it is only sent when the
    button is pressed, never on a schedule.
    """

    entity_description: VolvoButtonEntityDescription

    async def async_press(self) -> None:
        """Send UpdateStatus. The new state arrives through the state streams."""
        await self.async_run_command(self.coordinator.commands.async_update_status)
