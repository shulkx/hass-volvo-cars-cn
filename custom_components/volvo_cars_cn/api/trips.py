"""The driving journal: finished trips, newest first.

Trips come with their start and end address. Nothing here reads them.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
import logging
from typing import Any, Final

from .errors import ServiceError
from .rest import VehicleRestClient
from .services import Host

_LOGGER = logging.getLogger(__name__)

# How many trips to ask for when looking for the last one.
RECENT_TRIPS: Final = 5


@dataclass(frozen=True, slots=True)
class Trip:
    """One trip of the driving journal."""

    started_at: datetime
    ended_at: datetime
    distance_meters: int
    fuel_consumption_liters: float
    end_odometer_meters: int
    # Time spent driving. Shorter than from start to end for a merged trip.
    duration: timedelta

    @property
    def average_fuel_consumption(self) -> float | None:
        """Litres per 100 km; None for a trip without distance."""
        if self.distance_meters <= 0:
            return None
        return self.fuel_consumption_liters / (self.distance_meters / 100_000)

    @classmethod
    def from_api(cls, data: Mapping[str, Any]) -> Trip:
        """Build from one item of the journal.

        The first detail describes the whole trip. If the user merged trips in
        the app, the trips it was made from follow it.
        """
        whole, *parts = data["tripDetails"]
        return cls(
            started_at=_from_millis(whole["startTime"]),
            ended_at=_from_millis(whole["endTime"]),
            distance_meters=int(whole["distance"]),
            fuel_consumption_liters=float(whole.get("fuelConsumption") or 0),
            end_odometer_meters=int(whole["endOdometer"]),
            duration=sum(
                (
                    _from_millis(part["endTime"]) - _from_millis(part["startTime"])
                    for part in parts or [whole]
                ),
                timedelta(),
            ),
        )


def _from_millis(value: Any) -> datetime:
    return datetime.fromtimestamp(int(value) / 1000, UTC)


def parse_last_trip(data: Any) -> Trip | None:
    """The trip that ended last, or None if the journal is empty.

    Trips with missing values are skipped.
    """
    items = data.get("trips") if isinstance(data, dict) else None
    if not isinstance(items, list):
        raise ServiceError("driving journal: the answer has no list of trips")
    trips = []
    for item in items:
        try:
            trips.append(Trip.from_api(item))
        except (KeyError, TypeError, ValueError) as err:
            # Name only the error; its text may contain an address.
            _LOGGER.debug("Skipping a trip: %s", type(err).__name__)
    return max(trips, key=lambda trip: trip.ended_at, default=None)


async def async_get_last_trip(rest: VehicleRestClient, vin: str) -> Trip | None:
    """Read the trip that ended last, or None if the journal is empty."""
    return parse_last_trip(
        await rest.async_get(
            Host.LOCATION,
            f"/journallog-trip-api/vehicles/{vin}/trips",
            name="driving journal",
            vin=vin,
            params={"quantity": str(RECENT_TRIPS), "tripsWithoutLocations": "INCLUDE"},
        )
    )
