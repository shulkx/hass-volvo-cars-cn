"""What each car can do, from the capability table the official app uses.

The app shows a function only if the table says the car supports it. The table
lists every car linked to the account with about 120 ``supports…`` and
``reports…`` flags; Capability names the ones used here.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Final

from .errors import ServiceError
from .rest import VehicleRestClient
from .services import Host

CAPABILITIES_PATH: Final = "/car-information/car"


class Capability(StrEnum):
    """Flags of the capability table."""

    AIR_PURIFICATION = "supportsAirPurification"
    AVERAGE_FUEL_CONSUMPTION = "reportsAvgFuelConsumption"
    AVERAGE_SPEED = "reportsAvgSpeed"
    # A remote unlock opens the car at once, without "ready to unlock"
    DIRECT_UNLOCK = "supportsDirectUnlock"
    DRIVING_JOURNAL = "supportsDrivingJournal"
    ENGINE_REMOTE_START = "supportsEngineRemoteStart"
    FLASH = "supportsFlash"
    FUEL_RANGE = "reportsFuelRange"
    HONK_AND_FLASH = "supportsHonkAndFlash"
    TAILGATE = "supportsRemoteTrunkControl"
    TRIP_FUEL_CONSUMPTION = "reportsTripsFuelConsumption"
    UPDATE_STATUS = "supportsUpdateStatus"
    WINDOWS = "supportsRemoteWindowControl"


@dataclass(frozen=True, slots=True)
class VehicleCapabilities:
    """The flags of one car. Empty when the table could not be read."""

    flags: Mapping[str, bool] = field(default_factory=dict)

    def supports(self, *capabilities: Capability) -> bool | None:
        """Whether the car can do all of these; None if the table does not say."""
        answers = [self.flags.get(capability) for capability in capabilities]
        if False in answers:
            return False
        return None if None in answers else True

    @property
    def supported(self) -> list[str]:
        """Names of the set flags, for diagnostics."""
        return sorted(name for name, value in self.flags.items() if value)


def parse_capabilities(data: Any) -> dict[str, VehicleCapabilities]:
    """Parse the table into flags by VIN. Entries without a VIN are skipped."""
    if not isinstance(data, list):
        raise ServiceError("capability table: the answer is not a list")
    return {
        str(item["vin"]): VehicleCapabilities(
            {
                key: value
                for key, value in item.items()
                if isinstance(value, bool) and key.startswith(("supports", "reports"))
            }
        )
        for item in data
        if isinstance(item, dict) and item.get("vin")
    }


async def async_get_capabilities(rest: VehicleRestClient) -> dict[str, VehicleCapabilities]:
    """Read the capability table of all cars of the account."""
    return parse_capabilities(
        await rest.async_get(Host.STATUS, CAPABILITIES_PATH, name="capability table")
    )
