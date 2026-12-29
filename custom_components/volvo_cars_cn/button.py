"""Refresh vehicle status, open the tailgate, honk and flash."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from homeassistant.components.button import (
    DOMAIN as BUTTON_DOMAIN,
    ButtonEntity,
    ButtonEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import VolvoConfigEntry
from .api.capabilities import Capability
from .api.commands import CommandResult, VehicleCommands
from .api.proto import invocation_pb2
from .entity import VolvoEntity, VolvoEntityDescription, async_add_vehicle_entities

PARALLEL_UPDATES = 1


@dataclass(frozen=True, kw_only=True)
class VolvoButtonEntityDescription(VolvoEntityDescription, ButtonEntityDescription):
    """Describes a Volvo button; ``press_fn`` sends its command."""

    press_fn: Callable[[VehicleCommands], Awaitable[CommandResult]]


BUTTONS: tuple[VolvoButtonEntityDescription, ...] = (
    # Asks the car to report its state now. This wakes the car and uses its
    # 12 V battery, so it is only sent on a press, never on a schedule. The
    # new state arrives through the state streams.
    VolvoButtonEntityDescription(
        key="refresh",
        translation_key="refresh",
        capabilities=(Capability.UPDATE_STATUS,),
        press_fn=lambda commands: commands.async_update_status(),
    ),
    # Like the official app, open only: the tailgate has to be closed by hand.
    VolvoButtonEntityDescription(
        key="open_tailgate",
        translation_key="open_tailgate",
        capabilities=(Capability.TAILGATE,),
        press_fn=lambda commands: commands.async_tailgate(open_tailgate=True),
    ),
    VolvoButtonEntityDescription(
        key="honk_flash",
        translation_key="honk_flash",
        capabilities=(Capability.HONK_AND_FLASH,),
        press_fn=lambda commands: commands.async_honk_flash(invocation_pb2.HONK_AND_FLASH),
    ),
    VolvoButtonEntityDescription(
        key="flash",
        translation_key="flash",
        capabilities=(Capability.FLASH,),
        press_fn=lambda commands: commands.async_honk_flash(invocation_pb2.FLASH),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VolvoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the buttons of each car."""
    async_add_vehicle_entities(
        hass, entry, async_add_entities, BUTTON_DOMAIN, BUTTONS, VolvoButton
    )


class VolvoButton(VolvoEntity, ButtonEntity):
    """Sends one command to the car."""

    entity_description: VolvoButtonEntityDescription

    @property
    def available(self) -> bool:
        """Available while a command can be sent."""
        return super().available and self.coordinator.is_connected

    async def async_press(self) -> None:
        """Send the command and wait for its result."""
        await self.async_run_command(
            lambda: self.entity_description.press_fn(self.coordinator.commands)
        )
