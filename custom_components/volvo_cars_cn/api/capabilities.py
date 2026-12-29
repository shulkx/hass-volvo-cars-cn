"""What each car can do, from the capability table the official app uses.

The app shows a function only if the table says the car supports it. The table
lists every car linked to the account with about 120 ``supports…`` and
``reports…`` flags; Capability names the ones used here.

Whether a car has a fuel tank or a traction battery is not a flag. The app
goes by the table's ``engineType``, so that is turned into flags here. So is
whether the table has the size of the tank.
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
    AVERAGE_ELECTRIC_CONSUMPTION = "reportsAvgElectricConsumption"
    AVERAGE_ELECTRIC_CONSUMPTION_LAST_TRIP = "reportsAvgElectricConsumptionLastTrip"
    AVERAGE_ELECTRIC_CONSUMPTION_SINCE_CHARGE = "reportsAvgElectricConsumptionLastCharge"
    AVERAGE_FUEL_CONSUMPTION = "reportsAvgFuelConsumption"
    AVERAGE_SPEED = "reportsAvgSpeed"
    # A remote unlock opens the car at once, without "ready to unlock"
    DIRECT_UNLOCK = "supportsDirectUnlock"
    DRIVING_JOURNAL = "supportsDrivingJournal"
    ELECTRIC_RANGE = "reportsElectricRange"
    ENGINE_REMOTE_START = "supportsEngineRemoteStart"
    FLASH = "supportsFlash"
    FUEL_RANGE = "reportsFuelRange"
    HONK_AND_FLASH = "supportsHonkAndFlash"
    PARKING_CLIMATE = "supportsParkingClimatization"
    TAILGATE = "supportsRemoteTrunkControl"
    TRIP_FUEL_CONSUMPTION = "reportsTripsFuelConsumption"
    UPDATE_STATUS = "supportsUpdateStatus"
    WINDOWS = "supportsRemoteWindowControl"

    # Made from fuelTankVolume, not in the table
    FUEL_TANK_VOLUME = "hasFuelTankVolume"

    # Made from engineType, not in the table
    FUEL_TANK = "hasFuelTank"
    TRACTION_BATTERY = "hasTractionBattery"


# engineType: whether the car has a fuel tank and a traction battery
ENGINE_TYPES: Final[dict[str, tuple[bool, bool]]] = {
    "PETROL": (True, False),
    "PETROL_HYBRID": (True, True),
    "ELECTRIC": (False, True),
}


@dataclass(frozen=True, slots=True)
class VehicleCapabilities:
    """What the table says of one car. Empty when it could not be read."""

    flags: Mapping[str, bool] = field(default_factory=dict)
    engine_type: str | None = None
    fuel_tank_liters: float | None = None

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


def _parse_volume(value: Any) -> float | None:
    """A tank size; an electric car may have 0 or nothing here."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return value if value > 0 else None


def _parse_vehicle(item: Mapping[str, Any]) -> VehicleCapabilities:
    flags = {
        key: value
        for key, value in item.items()
        if isinstance(value, bool) and key.startswith(("supports", "reports"))
    }
    volume = _parse_volume(item.get("fuelTankVolume"))
    flags[Capability.FUEL_TANK_VOLUME] = volume is not None
    if not isinstance(engine_type := item.get("engineType"), str):
        return VehicleCapabilities(flags, fuel_tank_liters=volume)
    # The app takes a type it does not know for an electric car. Here such a car
    # may have both; the battery's values are still only shown once reported.
    fuel_tank, battery = ENGINE_TYPES.get(engine_type, (True, True))
    flags[Capability.FUEL_TANK] = fuel_tank
    flags[Capability.TRACTION_BATTERY] = battery
    return VehicleCapabilities(flags, engine_type, volume)


def parse_capabilities(data: Any) -> dict[str, VehicleCapabilities]:
    """Parse the table into flags by VIN. Entries without a VIN are skipped."""
    if not isinstance(data, list):
        raise ServiceError("capability table: the answer is not a list")
    return {
        str(item["vin"]): _parse_vehicle(item)
        for item in data
        if isinstance(item, dict) and item.get("vin")
    }


async def async_get_capabilities(rest: VehicleRestClient) -> dict[str, VehicleCapabilities]:
    """Read the capability table of all cars of the account."""
    return parse_capabilities(
        await rest.async_get(Host.STATUS, CAPABILITIES_PATH, name="capability table")
    )
