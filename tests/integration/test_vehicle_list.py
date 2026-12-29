"""Tests for cars that are added to the account or removed from it."""

from __future__ import annotations

import asyncio
from datetime import timedelta
import logging
from unittest.mock import MagicMock

from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.volvo_cars_cn.api.account import Vehicle
from custom_components.volvo_cars_cn.api.errors import (
    AuthenticationError,
    CannotConnectError,
)
from custom_components.volvo_cars_cn.api.services import DataSource
from custom_components.volvo_cars_cn.const import DOMAIN, VEHICLE_LIST_INTERVAL
from homeassistant.components.lock import LockState
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.util import dt as dt_util

from .conftest import TEST_VIN, TEST_VIN_2, StreamHub, locked, setup_integration

FIRST = Vehicle(vin=TEST_VIN, series_name="XC60")
SECOND = Vehicle(vin=TEST_VIN_2, series_name="S90")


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
    mock_api: StreamHub,
    mock_config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A car bound to the account later is added next to the others.

    They are not set up again: the first car stays ready to unlock.
    """
    mock_api.push(DataSource.EXTERIOR, locked())
    first = mock_config_entry.runtime_data.account.data[TEST_VIN]
    stream = mock_api.get(DataSource.EXTERIOR)

    def answer() -> list[Vehicle]:
        now = dt_util.utcnow()
        first.async_start_ready_to_unlock(now + timedelta(minutes=2), now)
        return [FIRST, SECOND]

    car_list.side_effect = answer
    await _next_check(hass, freezer)

    assert _cars(hass, mock_config_entry) == {TEST_VIN, TEST_VIN_2}
    assert mock_api.get(DataSource.EXTERIOR) is stream
    assert not stream.cancelled
    assert stream.runs == 1
    assert hass.states.get("lock.volvo_xc60_lock").state == LockState.UNLOCKED

    assert mock_api.get(DataSource.EXTERIOR, TEST_VIN_2).running
    mock_api.push(DataSource.EXTERIOR, locked(), TEST_VIN_2)
    await hass.async_block_till_done()
    assert hass.states.get("lock.volvo_s90_lock").state == LockState.LOCKED


@pytest.mark.parametrize("vehicles", [[FIRST, SECOND]])
async def test_removed_car_goes_and_comes_back(
    hass: HomeAssistant,
    car_list: MagicMock,
    mock_api: StreamHub,
    mock_config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    entity_registry: er.EntityRegistry,
) -> None:
    """A car that left the account loses its device; the others are not touched.

    When it comes back, Home Assistant restores what the user changed.
    """
    entity_registry.async_update_entity(
        "lock.volvo_s90_lock", new_entity_id="lock.family_car"
    )
    await hass.async_block_till_done()

    car_list.return_value = [FIRST]
    await _next_check(hass, freezer)
    assert _cars(hass, mock_config_entry) == {TEST_VIN}
    assert hass.states.get("lock.family_car") is None
    assert all(mock_api.get(source, TEST_VIN_2).cancelled for source in DataSource)
    assert all(mock_api.get(source).running for source in DataSource)

    car_list.return_value = [FIRST, SECOND]
    await _next_check(hass, freezer)
    assert _cars(hass, mock_config_entry) == {TEST_VIN, TEST_VIN_2}
    assert hass.states.get("lock.family_car") is not None
    assert all(mock_api.get(source, TEST_VIN_2).running for source in DataSource)


async def test_last_car_removed(
    hass: HomeAssistant,
    car_list: MagicMock,
    mock_config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """The account stays set up and waits for a new car."""
    car_list.return_value = []
    await _next_check(hass, freezer)
    assert _cars(hass, mock_config_entry) == set()
    assert mock_config_entry.state is ConfigEntryState.LOADED

    car_list.return_value = [SECOND]
    await _next_check(hass, freezer)
    assert _cars(hass, mock_config_entry) == {TEST_VIN_2}


async def test_errors_change_nothing(
    hass: HomeAssistant,
    car_list: MagicMock,
    mock_config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A failed read says nothing about the cars; it is logged once."""
    caplog.set_level(logging.INFO)
    car_list.side_effect = CannotConnectError("down")
    await _next_check(hass, freezer)
    await _next_check(hass, freezer)
    assert car_list.await_count == 2
    assert _cars(hass, mock_config_entry) == {TEST_VIN}
    assert caplog.text.count("Error fetching volvo_cars_cn car list data") == 1

    car_list.side_effect = None
    await _next_check(hass, freezer)
    assert car_list.await_count == 3
    assert caplog.text.count("Fetching volvo_cars_cn car list data recovered") == 1
    assert _cars(hass, mock_config_entry) == {TEST_VIN}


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


async def test_unload_while_the_list_is_read(
    hass: HomeAssistant,
    car_list: MagicMock,
    mock_api: StreamHub,
    mock_config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """The answer comes too late: nothing is added, removed or opened."""
    answer = asyncio.Event()

    async def slow() -> list[Vehicle]:
        await answer.wait()
        return [SECOND]

    car_list.side_effect = slow
    await _next_check(hass, freezer)
    car_list.assert_awaited_once()

    assert await hass.config_entries.async_unload(mock_config_entry.entry_id)
    answer.set()
    await hass.async_block_till_done()

    assert _cars(hass, mock_config_entry) == {TEST_VIN}
    assert {vin for vin, _source in mock_api.streams} == {TEST_VIN}
    assert not any(stream.running for stream in mock_api.streams.values())
