"""Tests for diagnostics."""

from __future__ import annotations

from datetime import timedelta
import json
from unittest.mock import MagicMock

from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.diagnostics import (
    get_diagnostics_for_config_entry,
)
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator

from custom_components.volvo_cars_cn.api.commands import CommandRecord
from custom_components.volvo_cars_cn.api.proto import location_pb2
from custom_components.volvo_cars_cn.api.services import DataSource
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .conftest import (
    TEST_PHONE,
    TEST_VIN,
    StreamHub,
    battery,
    fuel,
    locked,
    setup_integration,
)


async def test_diagnostics(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    mock_api: StreamHub,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Diagnostics show stream health and state, without personal data."""
    await setup_integration(hass, mock_config_entry)
    message = locked()
    message.id = "push-id"
    mock_api.push(DataSource.EXTERIOR, message)
    mock_api.push(DataSource.FUEL, fuel(40, 500))
    mock_api.push(DataSource.BATTERY, battery(charging_power_watts=0))
    # A location as it would arrive, to check coordinates are removed. Negative,
    # so that the check below cannot match a timestamp by chance.
    mock_api.push(
        DataSource.LOCATION,
        location_pb2.LastParkedLocation(
            vin=TEST_VIN,
            location=location_pb2.Location(longitude=-123.25, latitude=-45.75),
        ),
    )
    await hass.async_block_till_done()

    result = await get_diagnostics_for_config_entry(hass, hass_client, mock_config_entry)

    dump = json.dumps(result)
    for secret in (TEST_VIN, TEST_PHONE, "13800138000", "access", "global", "-123.25", "-45.75"):
        assert secret not in dump
    assert result["entry"]["data"] == {
        "phone": "**REDACTED**",
        "tokens": "**REDACTED**",
        "vehicle_names": "**REDACTED**",
    }
    vehicle = result["vehicles"][0]
    assert vehicle["series_name"] == "XC60"
    assert vehicle["streams"]["exterior"]["state"] == "open"
    assert vehicle["state"]["fuel"]["fuel_amount_liters"] == 40.0
    # A reported 0 shows up, a missing value does not
    assert vehicle["state"]["battery"]["charging_power_watts"] == 0
    assert "battery_charge_level_percentage" not in vehicle["state"]["battery"]
    assert vehicle["engine_type"] is None
    assert vehicle["fuel_tank_liters"] == 60
    assert vehicle["state"]["location"]["longitude"] == "**REDACTED**"
    assert vehicle["last_command"] is None
    assert vehicle["ready_to_unlock_until"] is None
    assert "supportsAirPurification" in vehicle["capabilities"]
    assert vehicle["driving_journal"] == {
        "last_update_success": True,
        "has_read": True,
        "end_odometer_meters": 45_678_900,
    }


async def test_diagnostics_last_command(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    mock_api: StreamHub,
    mock_commands: MagicMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """The last command and a ready-to-unlock window show up."""
    await setup_integration(hass, mock_config_entry)
    mock_commands.last_command = CommandRecord(
        "Unlock", 1_700_000_000.0, "SUCCESS", ("SENT", "SUCCESS"),
        "WAITING_FOR_PULL_TRUNK_HANDLE", 1_700_000_120_000,
    )
    coordinator = mock_config_entry.runtime_data.account.data[TEST_VIN]
    now = dt_util.utcnow()
    coordinator.async_start_ready_to_unlock(now + timedelta(minutes=2), since=now)

    result = await get_diagnostics_for_config_entry(hass, hass_client, mock_config_entry)

    vehicle = result["vehicles"][0]
    assert vehicle["last_command"]["outcome"] == "SUCCESS"
    assert vehicle["last_command"]["message"] == "WAITING_FOR_PULL_TRUNK_HANDLE"
    assert vehicle["last_command"]["ready_to_unlock_until"] == 1_700_000_120_000
    assert vehicle["ready_to_unlock_until"] is not None
