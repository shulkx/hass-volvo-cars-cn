"""All windows together."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.components.cover import (
    DOMAIN as COVER_DOMAIN,
    CoverDeviceClass,
    CoverEntity,
    CoverEntityDescription,
    CoverEntityFeature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import VolvoConfigEntry
from .api.capabilities import Capability
from .api.proto import exterior_pb2
from .api.services import DataSource
from .entity import (
    VolvoEntityDescription,
    VolvoTargetEntity,
    async_add_vehicle_entities,
)

PARALLEL_UPDATES = 1

OpenStatus = exterior_pb2.Exterior.OpenStatus

WINDOWS = ("front_left_window", "front_right_window", "rear_left_window", "rear_right_window")


@dataclass(frozen=True, kw_only=True)
class VolvoCoverEntityDescription(VolvoEntityDescription, CoverEntityDescription):
    """Describes a Volvo cover."""


WINDOWS_DESCRIPTION = VolvoCoverEntityDescription(
    key="windows",
    translation_key="windows",
    source=DataSource.EXTERIOR,
    capabilities=(Capability.WINDOWS,),
    device_class=CoverDeviceClass.WINDOW,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VolvoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the windows of each car."""
    async_add_vehicle_entities(
        hass,
        entry,
        async_add_entities,
        COVER_DOMAIN,
        (WINDOWS_DESCRIPTION,),
        VolvoWindows,
    )


class VolvoWindows(VolvoTargetEntity, CoverEntity):
    """Opens or closes all windows; the car takes no command for single ones.

    Open means that at least one window is open, as in the official app,
    which then only offers to close them.
    """

    entity_description: VolvoCoverEntityDescription
    _attr_supported_features = CoverEntityFeature.OPEN | CoverEntityFeature.CLOSE

    @property
    def reported_state(self) -> bool | None:
        """Whether any window is open; None if the car reports no window."""
        states = {getattr(self.state_message, window) for window in WINDOWS}
        if states & {OpenStatus.OPEN_STATUS_OPEN, OpenStatus.OPEN_STATUS_AJAR}:
            return True
        return False if OpenStatus.OPEN_STATUS_CLOSED in states else None

    @property
    def is_closed(self) -> bool | None:
        """Whether all windows are closed."""
        return None if (is_open := self.reported_state) is None else not is_open

    @property
    def is_opening(self) -> bool:
        """Open command sent, not yet confirmed."""
        return self._target is True

    @property
    def is_closing(self) -> bool:
        """Close command sent, not yet confirmed."""
        return self._target is False

    async def async_open_cover(self, **kwargs: Any) -> None:
        """Open all windows."""
        await self.async_request_state(
            True, lambda: self.coordinator.commands.async_windows(open_all=True)
        )

    async def async_toggle(self, **kwargs: Any) -> None:
        """Open the windows only if all are closed, otherwise close them.

        Home Assistant's own toggle may open the others when one is open.
        """
        if self.is_closed and not self.is_opening:
            await self.async_open_cover(**kwargs)
        else:
            await self.async_close_cover(**kwargs)

    async def async_close_cover(self, **kwargs: Any) -> None:
        """Close all windows."""
        await self.async_request_state(
            False, lambda: self.coordinator.commands.async_windows(open_all=False)
        )
