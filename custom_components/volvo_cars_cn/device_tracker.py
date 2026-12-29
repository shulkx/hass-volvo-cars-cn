"""Where the car is parked."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.device_tracker import (
    DOMAIN as DEVICE_TRACKER_DOMAIN,
    TrackerEntity,
    TrackerEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import VolvoConfigEntry
from .api.coordinates import gcj02_to_wgs84
from .api.proto import location_pb2
from .api.services import DataSource
from .entity import VolvoEntity, VolvoEntityDescription, async_add_vehicle_entities

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class VolvoTrackerEntityDescription(VolvoEntityDescription, TrackerEntityDescription):
    """Describes the Volvo device tracker."""


LOCATION_DESCRIPTION = VolvoTrackerEntityDescription(
    key="location", translation_key="location", source=DataSource.LOCATION
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VolvoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the tracker of each car."""
    async_add_vehicle_entities(
        hass,
        entry,
        async_add_entities,
        DEVICE_TRACKER_DOMAIN,
        (LOCATION_DESCRIPTION,),
        VolvoTracker,
    )


class VolvoTracker(VolvoEntity, TrackerEntity):
    """The position where the car was last parked."""

    entity_description: VolvoTrackerEntityDescription
    state_message: location_pb2.Location

    @property
    def force_update(self) -> bool:
        """Write only changes.

        Trackers write every update by default, for sources that follow a
        moving device. This entity hears of every state of the car, while the
        position stays the same until the car is parked somewhere else.
        """
        return False

    @property
    def _position(self) -> tuple[float, float] | None:
        """Latitude and longitude, or None if the car reported none."""
        location = self.state_message
        if not location.latitude and not location.longitude:
            return None
        return gcj02_to_wgs84(location.latitude, location.longitude)

    @property
    def latitude(self) -> float | None:
        """Latitude in WGS-84."""
        return position[0] if (position := self._position) else None

    @property
    def longitude(self) -> float | None:
        """Longitude in WGS-84."""
        return position[1] if (position := self._position) else None
