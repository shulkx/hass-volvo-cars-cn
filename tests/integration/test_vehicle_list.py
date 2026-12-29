"""Tests for cars that are added to the account or removed from it."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from unittest.mock import MagicMock

from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)
from pytest_homeassistant_custom_component.typing import WebSocketGenerator

from custom_components.volvo_cars_cn import async_remove_config_entry_device
from custom_components.volvo_cars_cn.api.account import Vehicle
from custom_components.volvo_cars_cn.api.errors import (
    AuthenticationError,
    CannotConnectError,
)
from custom_components.volvo_cars_cn.const import DOMAIN, VEHICLE_LIST_INTERVAL
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.setup import async_setup_component

from .conftest import TEST_VIN, TEST_VIN_2, StreamHub, setup_integration

FIRST = Vehicle(vin=TEST_VIN, series_name="XC60")
SECOND = Vehicle(vin=TEST_VIN_2, series_name="S90")
THIRD = Vehicle(vin="TESTVIN0000000003", series_name="XC40")


@pytest.fixture
async def car_list(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_api: StreamHub,
    mock_account: MagicMock,
    mock_config_entry: MockConfigEntry,
    vehicles: list[Vehicle],
) -> MagicMock:
    """Set up; returns the read of the car list.

    With the clock stopped first: stopping it later makes every timer due.
    """
    await setup_integration(hass, mock_config_entry)
    mock_account.async_get_vehicles.reset_mock()
    return mock_account.async_get_vehicles


async def _next_check(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    freezer.tick(VEHICLE_LIST_INTERVAL + timedelta(seconds=1))
    async_fire_time_changed(hass)
    for _ in range(5):  # the check runs in the background
        await asyncio.sleep(0)
    await hass.async_block_till_done()


def _cars(hass: HomeAssistant, entry: MockConfigEntry) -> set[str]:
    return {
        key
        for device in dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
        for domain, key in device.identifiers
        if domain == DOMAIN
    }


async def test_new_car_appears(
    hass: HomeAssistant,
    car_list: MagicMock,
    mock_config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A car bound to the account later needs no reload by the user."""
    await _next_check(hass, freezer)
    car_list.assert_awaited_once()  # no change, no reload

    car_list.return_value = [FIRST, SECOND]
    await _next_check(hass, freezer)

    assert _cars(hass, mock_config_entry) == {TEST_VIN, TEST_VIN_2}
    assert hass.states.get("lock.volvo_s90_lock") is not None
    assert hass.states.get("lock.volvo_xc60_lock") is not None


@pytest.mark.parametrize("vehicles", [[FIRST, SECOND]])
async def test_removed_car_goes_after_two_checks(
    hass: HomeAssistant,
    car_list: MagicMock,
    mock_config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A car that is missing once may be a glitch."""
    car_list.return_value = [FIRST]
    await _next_check(hass, freezer)
    assert _cars(hass, mock_config_entry) == {TEST_VIN, TEST_VIN_2}

    car_list.return_value = [FIRST, SECOND]
    await _next_check(hass, freezer)
    car_list.return_value = [FIRST]
    await _next_check(hass, freezer)
    assert _cars(hass, mock_config_entry) == {TEST_VIN, TEST_VIN_2}

    await _next_check(hass, freezer)
    assert _cars(hass, mock_config_entry) == {TEST_VIN}
    assert hass.states.get("lock.volvo_s90_lock") is None


@pytest.mark.parametrize("vehicles", [[FIRST, SECOND]])
async def test_new_car_does_not_remove_a_missing_one_early(
    hass: HomeAssistant,
    car_list: MagicMock,
    mock_config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Loading the new car would delete one that is missing for the first time."""
    car_list.return_value = [FIRST, THIRD]
    await _next_check(hass, freezer)
    assert _cars(hass, mock_config_entry) == {TEST_VIN, TEST_VIN_2}

    car_list.return_value = [FIRST, SECOND, THIRD]  # it was a glitch
    await _next_check(hass, freezer)
    assert _cars(hass, mock_config_entry) == {TEST_VIN, TEST_VIN_2, THIRD.vin}


async def test_empty_list_once_and_errors_change_nothing(
    hass: HomeAssistant,
    car_list: MagicMock,
    mock_config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Neither says that the car is gone."""
    for answer in ([], [FIRST], CannotConnectError("down"), CannotConnectError("down"), []):
        car_list.side_effect = [answer]
        await _next_check(hass, freezer)
    assert car_list.await_count == 5
    assert mock_config_entry.state is ConfigEntryState.LOADED
    assert _cars(hass, mock_config_entry) == {TEST_VIN}


async def test_last_car_removed(
    hass: HomeAssistant,
    car_list: MagicMock,
    mock_config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Its device stays, but the user can delete it without reloading first."""
    car_list.return_value = []
    await _next_check(hass, freezer)
    assert mock_config_entry.state is ConfigEntryState.LOADED
    await _next_check(hass, freezer)
    assert mock_config_entry.state is ConfigEntryState.SETUP_RETRY
    assert _cars(hass, mock_config_entry) == {TEST_VIN}

    # Asked directly: a websocket connection does not survive the jump in time
    (device,) = dr.async_entries_for_config_entry(dr.async_get(hass), mock_config_entry.entry_id)
    assert await async_remove_config_entry_device(hass, mock_config_entry, device)


async def test_lost_session(
    hass: HomeAssistant, car_list: MagicMock, freezer: FrozenDateTimeFactory
) -> None:
    """A lost session asks for a new login, like everywhere else."""
    car_list.side_effect = AuthenticationError("signed out")
    await _next_check(hass, freezer)
    flows = hass.config_entries.flow.async_progress()
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]


async def test_no_checks_after_unloading(
    hass: HomeAssistant,
    car_list: MagicMock,
    mock_config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """The checks stop with the entry."""
    assert await hass.config_entries.async_unload(mock_config_entry.entry_id)
    await _next_check(hass, freezer)
    car_list.assert_not_awaited()


async def _delete(
    hass: HomeAssistant, hass_ws_client: WebSocketGenerator, entry: MockConfigEntry
) -> bool:
    """Press "delete" on the device page of the car."""
    (device,) = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    client = await hass_ws_client(hass)
    await client.send_json_auto_id(
        {"type": "config/device_registry/remove", "device_id": device.id}
    )
    return (await client.receive_json())["success"]


@pytest.mark.parametrize(
    ("answer", "deletable"),
    [
        ([FIRST], False),
        # The last car was removed from the account
        ([], True),
        # No connection: the car may well be there
        (CannotConnectError("down"), False),
    ],
)
async def test_deleting_the_device(
    hass: HomeAssistant,
    car_list: MagicMock,
    mock_config_entry: MockConfigEntry,
    hass_ws_client: WebSocketGenerator,
    answer: list[Vehicle] | Exception,
    deletable: bool,
) -> None:
    """Only a car that is no longer on the account can be deleted by hand."""
    assert await async_setup_component(hass, "config", {})
    car_list.side_effect = [answer]
    await hass.config_entries.async_reload(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert await _delete(hass, hass_ws_client, mock_config_entry) is deletable

    assert _cars(hass, mock_config_entry) == (set() if deletable else {TEST_VIN})
