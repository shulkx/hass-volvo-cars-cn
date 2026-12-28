"""Tests for showing only what a car can do."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.volvo_cars_cn.api.account import Vehicle
from custom_components.volvo_cars_cn.api.capabilities import (
    Capability,
    VehicleCapabilities,
)
from custom_components.volvo_cars_cn.api.errors import AuthenticationError, ServiceError
from custom_components.volvo_cars_cn.api.proto import exterior_pb2
from custom_components.volvo_cars_cn.api.services import DataSource
from custom_components.volvo_cars_cn.const import DOMAIN
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.const import STATE_OFF, STATE_ON, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er

from .conftest import TEST_VIN, TEST_VIN_2, StreamHub, locked, setup_integration

SWITCH = "switch.volvo_xc60_air_purification"
STATUS = "sensor.volvo_xc60_air_purification_status"
BUTTON = "button.volvo_xc60_refresh_vehicle_status"
TRIP = "sensor.volvo_xc60_last_trip_distance"
LOCK = "lock.volvo_xc60_lock"
SUNROOF = "binary_sensor.volvo_xc60_sunroof"

OpenStatus = exterior_pb2.Exterior.OpenStatus

NO_AIR_PURIFICATION = {
    TEST_VIN: VehicleCapabilities(
        {Capability.AIR_PURIFICATION: False, Capability.UPDATE_STATUS: True}
    )
}


def add_known_car(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """The car has a device from an earlier setup."""
    entry.add_to_hass(hass)
    dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={(DOMAIN, TEST_VIN)}
    )


@pytest.mark.parametrize("capabilities", [NO_AIR_PURIFICATION])
async def test_unsupported_functions_are_not_shown(
    hass: HomeAssistant,
    mock_api: StreamHub,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """No entities and no stream for a function the car lacks; old entities go."""
    mock_config_entry.add_to_hass(hass)
    old = entity_registry.async_get_or_create(
        Platform.SWITCH,
        DOMAIN,
        f"{TEST_VIN}_pre_cleaning",
        config_entry=mock_config_entry,
    )

    await setup_integration(hass, mock_config_entry)

    assert entity_registry.async_get(old.entity_id) is None
    assert hass.states.get(SWITCH) is None
    assert hass.states.get(STATUS) is None
    assert (TEST_VIN, DataSource.PRE_CLEANING) not in mock_api.streams
    assert hass.states.get(BUTTON) is not None
    assert hass.states.get(LOCK) is not None


@pytest.mark.parametrize(
    ("capabilities", "shown"),
    [
        ({TEST_VIN: VehicleCapabilities({Capability.DIRECT_UNLOCK: True})}, False),
        ({TEST_VIN: VehicleCapabilities({Capability.DIRECT_UNLOCK: False})}, True),
        ({}, True),
    ],
)
async def test_unlock_deadline_only_where_it_is_used(
    hass: HomeAssistant, mock_api: StreamHub, mock_config_entry: MockConfigEntry, shown: bool
) -> None:
    """A car that unlocks at once never has a deadline to show."""
    await setup_integration(hass, mock_config_entry)
    assert (hass.states.get("sensor.volvo_xc60_ready_to_unlock_until") is not None) is shown
    assert hass.states.get(LOCK) is not None


@pytest.mark.parametrize("capabilities", [NO_AIR_PURIFICATION])
async def test_entities_of_another_account_stay(
    hass: HomeAssistant,
    mock_api: StreamHub,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """The same car can be bound to two accounts; each only removes its own."""
    other = MockConfigEntry(domain=DOMAIN, unique_id="account-2")
    other.add_to_hass(hass)
    entity = entity_registry.async_get_or_create(
        Platform.SWITCH, DOMAIN, f"{TEST_VIN}_pre_cleaning", config_entry=other
    )

    await setup_integration(hass, mock_config_entry)

    assert entity_registry.async_get(entity.entity_id) is not None


@pytest.mark.parametrize(
    ("vehicles", "capabilities"),
    [
        (
            [Vehicle(vin=TEST_VIN, series_name="XC60"), Vehicle(vin=TEST_VIN_2, series_name="S90")],
            {
                **NO_AIR_PURIFICATION,
                TEST_VIN_2: VehicleCapabilities({Capability.AIR_PURIFICATION: True}),
            },
        )
    ],
)
async def test_each_car_has_its_own_table(
    hass: HomeAssistant, mock_api: StreamHub, mock_config_entry: MockConfigEntry
) -> None:
    """Two cars of one account that can do different things."""
    await setup_integration(hass, mock_config_entry)
    assert hass.states.get(SWITCH) is None
    assert hass.states.get("switch.volvo_s90_air_purification") is not None
    assert (TEST_VIN, DataSource.PRE_CLEANING) not in mock_api.streams
    assert (TEST_VIN_2, DataSource.PRE_CLEANING) in mock_api.streams


async def test_new_car_without_table_gets_everything(
    hass: HomeAssistant,
    mock_api: StreamHub,
    mock_capabilities: AsyncMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """The integration loads when the table cannot be read."""
    mock_capabilities.side_effect = ServiceError("capability table: HTTP 500")

    await setup_integration(hass, mock_config_entry)

    assert mock_config_entry.state is ConfigEntryState.LOADED
    for entity_id in (SWITCH, STATUS, BUTTON, TRIP, LOCK):
        assert hass.states.get(entity_id) is not None, entity_id
    assert (TEST_VIN, DataSource.PRE_CLEANING) in mock_api.streams


@pytest.mark.parametrize("capabilities", [{}])
async def test_known_car_without_table_keeps_its_entities(
    hass: HomeAssistant,
    mock_api: StreamHub,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """A gap in the table neither removes entities nor adds unsupported ones."""
    add_known_car(hass, mock_config_entry)
    entity_registry.async_get_or_create(
        Platform.BUTTON,
        DOMAIN,
        f"{TEST_VIN}_refresh",
        config_entry=mock_config_entry,
        object_id_base="volvo_xc60_refresh_vehicle_status",
    )

    await setup_integration(hass, mock_config_entry)

    assert hass.states.get(BUTTON) is not None
    assert hass.states.get(SWITCH) is None
    assert hass.states.get(LOCK) is not None


async def test_lost_session_while_reading_the_table(
    hass: HomeAssistant,
    mock_api: StreamHub,
    mock_grpc: MagicMock,
    mock_capabilities: AsyncMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """A lost session asks to log in again, like everywhere else."""
    mock_capabilities.side_effect = AuthenticationError("gone")

    await setup_integration(hass, mock_config_entry)

    assert mock_config_entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress()
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]
    mock_grpc.async_close.assert_awaited_once()


async def test_entity_is_added_once_the_car_reports_it(
    hass: HomeAssistant, mock_api: StreamHub, mock_config_entry: MockConfigEntry
) -> None:
    """A car without a sunroof never gets one; it stays after a restart."""
    await setup_integration(hass, mock_config_entry)
    mock_api.push(DataSource.EXTERIOR, locked())
    await hass.async_block_till_done()
    assert hass.states.get(SUNROOF) is None

    mock_api.push(DataSource.EXTERIOR, locked(sunroof=OpenStatus.OPEN_STATUS_CLOSED))
    await hass.async_block_till_done()
    assert hass.states.get(SUNROOF).state == STATE_OFF
    mock_api.push(DataSource.EXTERIOR, locked(sunroof=OpenStatus.OPEN_STATUS_AJAR))
    await hass.async_block_till_done()
    assert hass.states.get(SUNROOF).state == STATE_ON

    # Known from before: there again without waiting for the car
    assert await hass.config_entries.async_reload(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(SUNROOF) is not None
    mock_api.push(DataSource.EXTERIOR, locked(sunroof=OpenStatus.OPEN_STATUS_CLOSED))
    await hass.async_block_till_done()
    assert hass.states.get(SUNROOF).state == STATE_OFF
