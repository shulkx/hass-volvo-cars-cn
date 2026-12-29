"""Diagnostics: stream health and the latest state, with personal data removed."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from google.protobuf.json_format import MessageToDict

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from . import VolvoConfigEntry
from .const import CONF_PHONE, CONF_TOKENS, CONF_VEHICLE_NAMES

TO_REDACT = {
    # Config entry
    CONF_PHONE,
    CONF_TOKENS,
    CONF_VEHICLE_NAMES,
    "title",
    "unique_id",
    # State messages
    "id",
    "vin",
    "longitude",
    "latitude",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: VolvoConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    vehicles = []
    for coordinator in entry.runtime_data.account.data.values():
        vehicle = coordinator.vehicle
        vehicles.append(
            {
                "series_name": vehicle.series_name,
                "model_name": vehicle.model_name,
                "model_year": vehicle.model_year,
                "engine_type": coordinator.capabilities.engine_type,
                "fuel_tank_liters": coordinator.capabilities.fuel_tank_liters,
                "capabilities": coordinator.capabilities.supported,
                "unsupported": sorted(coordinator.unsupported),
                "disconnected": sorted(coordinator.disconnected),
                "last_command": (
                    None
                    if (command := coordinator.commands.last_command) is None
                    else asdict(command)
                ),
                "ready_to_unlock_until": (
                    None
                    if coordinator.ready_to_unlock_until is None
                    else coordinator.ready_to_unlock_until.isoformat()
                ),
                "streams": {
                    str(source): {**asdict(stream.stats), "state": str(stream.stats.state)}
                    for source, stream in coordinator.streams.items()
                },
                "driving_journal": {
                    "last_update_success": coordinator.trips.last_update_success,
                    "has_read": coordinator.trips.has_read,
                    # Close to the odometer if this really is the last trip
                    "end_odometer_meters": (
                        None if (trip := coordinator.trips.data) is None
                        else trip.end_odometer_meters
                    ),
                },
                "state": async_redact_data(
                    {
                        str(source): MessageToDict(
                            message, preserving_proto_field_name=True
                        )
                        for source, message in coordinator.data.items()
                    },
                    TO_REDACT,
                ),
            }
        )
    return {
        "entry": async_redact_data(entry.as_dict(), TO_REDACT),
        "vehicles": vehicles,
    }
