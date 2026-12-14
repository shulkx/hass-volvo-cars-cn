"""Tests for diagnostics."""

from __future__ import annotations

import json

from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.components.diagnostics import (
    get_diagnostics_for_config_entry,
)
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator

from custom_components.volvo_cars_cn.api.proto import location_pb2
from custom_components.volvo_cars_cn.api.services import DataSource
from homeassistant.core import HomeAssistant

from .conftest import TEST_PHONE, TEST_VIN, StreamHub, fuel, locked, setup_integration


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
    # A location as it would arrive, to check coordinates are removed.
    mock_api.get(DataSource.FUEL).on_message(
        DataSource.LOCATION,
        location_pb2.LastKnownLocation(vin=TEST_VIN, longitude=1.5, latitude=2.5),
    )
    await hass.async_block_till_done()

    result = await get_diagnostics_for_config_entry(hass, hass_client, mock_config_entry)

    dump = json.dumps(result)
    for secret in (TEST_VIN, TEST_PHONE, "13800138000", "access", "global", "1.5", "2.5"):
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
    assert vehicle["state"]["location"]["longitude"] == "**REDACTED**"
