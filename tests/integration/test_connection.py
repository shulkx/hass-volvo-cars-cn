"""Tests for what the entities show while the server cannot be reached."""

from __future__ import annotations

from datetime import timedelta
import logging

from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.volvo_cars_cn.api.errors import AuthenticationError
from custom_components.volvo_cars_cn.api.services import STATUS_METHODS, DataSource
from custom_components.volvo_cars_cn.const import DISCONNECT_GRACE
from custom_components.volvo_cars_cn.diagnostics import (
    async_get_config_entry_diagnostics,
)
from homeassistant.components.lock import LockState
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant

from .conftest import TEST_VIN, StreamHub, fuel, locked, setup_integration

FUEL = "sensor.volvo_xc60_fuel_amount"
LOCK = "lock.volvo_xc60_lock"
BUTTON = "button.volvo_xc60_refresh_vehicle_status"
DURATION = "number.volvo_xc60_remote_start_duration"


@pytest.fixture
async def loaded(
    hass: HomeAssistant,
    mock_api: StreamHub,
    mock_config_entry: MockConfigEntry,
    caplog: pytest.LogCaptureFixture,
) -> StreamHub:
    """Set up, with a known fuel level and lock."""
    caplog.set_level(logging.INFO, "custom_components.volvo_cars_cn.coordinator")
    await setup_integration(hass, mock_config_entry)
    mock_api.push(DataSource.FUEL, fuel(40, 500))
    mock_api.push(DataSource.EXTERIOR, locked())
    await hass.async_block_till_done()
    return mock_api


def _break(hub: StreamHub, *sources: DataSource) -> None:
    """The streams break; without sources, all of them."""
    for source in sources or tuple(DataSource):
        hub.get(source).stats.last_error = "unreachable"
        hub.get(source).on_disconnected(source)


async def _wait(hass: HomeAssistant, freezer: FrozenDateTimeFactory, seconds: float) -> None:
    freezer.tick(timedelta(seconds=seconds))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


def _recover(hub: StreamHub, *sources: DataSource) -> None:
    """The streams are back with a snapshot; without sources, all of them."""
    for source in sources or tuple(DataSource):
        if source is DataSource.FUEL:
            hub.push(source, fuel(38, 480))
        elif source is DataSource.EXTERIOR:
            hub.push(source, locked())
        else:
            hub.push(source, STATUS_METHODS[source].response_type(vin=TEST_VIN))


def _states(hass: HomeAssistant) -> list[str]:
    return [hass.states.get(entity_id).state for entity_id in (FUEL, LOCK, BUTTON)]


def _log(caplog: pytest.LogCaptureFixture, text: str) -> list[str]:
    return [r.getMessage() for r in caplog.records if text in r.getMessage()]


async def test_short_outage(
    hass: HomeAssistant,
    loaded: StreamHub,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """While a stream reconnects, the last state stays, and nothing is logged."""
    _break(loaded)
    await _wait(hass, freezer, DISCONNECT_GRACE - 10)
    assert _states(hass) == ["40.0", LockState.LOCKED, STATE_UNKNOWN]

    _recover(loaded)
    await _wait(hass, freezer, DISCONNECT_GRACE)
    assert _states(hass) == ["38.0", LockState.LOCKED, STATE_UNKNOWN]
    assert not _log(caplog, "server")

    # The next outage gets the whole grace period again
    _break(loaded)
    await _wait(hass, freezer, DISCONNECT_GRACE - 10)
    assert _states(hass) == ["38.0", LockState.LOCKED, STATE_UNKNOWN]


async def test_long_outage(
    hass: HomeAssistant,
    loaded: StreamHub,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """After the grace period the state counts as lost; logged once each way."""
    _break(loaded)
    await _wait(hass, freezer, DISCONNECT_GRACE - 10)
    _break(loaded)  # another attempt fails; the clock keeps running
    await _wait(hass, freezer, 11)
    assert _states(hass) == [STATE_UNAVAILABLE] * 3
    # A setting of Home Assistant, which works without the server
    assert hass.states.get(DURATION).state == "8"
    _break(loaded)
    await _wait(hass, freezer, DISCONNECT_GRACE + 1)
    (lost,) = _log(caplog, "no connection to the status server for 5 minutes")
    assert "unreachable" in lost
    assert len(_log(caplog, "no connection to the location server for 5 minutes")) == 1
    assert TEST_VIN not in caplog.text

    # The first stream is back: its entities and the buttons work again
    _recover(loaded, DataSource.FUEL)
    await hass.async_block_till_done()
    assert _states(hass) == ["38.0", STATE_UNAVAILABLE, STATE_UNKNOWN]
    assert not _log(caplog, "server again")

    _recover(loaded)
    await hass.async_block_till_done()
    assert _states(hass) == ["38.0", LockState.LOCKED, STATE_UNKNOWN]
    assert len(_log(caplog, "connected to the status server again")) == 1
    assert len(_log(caplog, "connected to the location server again")) == 1


async def test_one_broken_stream(
    hass: HomeAssistant,
    loaded: StreamHub,
    freezer: FrozenDateTimeFactory,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Only the entities of that stream are affected; diagnostics name it."""
    _break(loaded, DataSource.FUEL)
    await _wait(hass, freezer, DISCONNECT_GRACE + 1)
    assert _states(hass) == [STATE_UNAVAILABLE, LockState.LOCKED, STATE_UNKNOWN]
    (car,) = (await async_get_config_entry_diagnostics(hass, mock_config_entry))["vehicles"]
    assert car["disconnected"] == ["fuel"]


async def test_servers_are_separate(
    hass: HomeAssistant,
    loaded: StreamHub,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The location comes from a server of its own, which takes no commands."""
    _break(loaded, DataSource.LOCATION)
    await _wait(hass, freezer, DISCONNECT_GRACE + 1)
    assert _states(hass) == ["40.0", LockState.LOCKED, STATE_UNKNOWN]
    assert len(_log(caplog, "location server")) == 1

    # With the location still down, an outage of the other server is logged
    _break(loaded, *(source for source in DataSource if source is not DataSource.LOCATION))
    await _wait(hass, freezer, DISCONNECT_GRACE + 1)
    assert _states(hass) == [STATE_UNAVAILABLE] * 3
    assert len(_log(caplog, "no connection to the status server")) == 1

    # The location alone does not bring the buttons back
    _recover(loaded, DataSource.LOCATION)
    await hass.async_block_till_done()
    assert _states(hass) == [STATE_UNAVAILABLE] * 3


async def test_session_lost_after_an_outage(
    hass: HomeAssistant,
    loaded: StreamHub,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The server answers again, but wants a new login: still unavailable."""
    _break(loaded)
    await _wait(hass, freezer, DISCONNECT_GRACE + 1)
    for source in DataSource:
        loaded.get(source).on_auth_failed(AuthenticationError(f"signed out {TEST_VIN}"))
    await hass.async_block_till_done()
    assert _states(hass) == [STATE_UNAVAILABLE] * 3
    assert len(_log(caplog, "the login is no longer valid: signed out ***0001")) == 1
    assert TEST_VIN not in caplog.text
    assert not _log(caplog, "server again")


async def test_unload_during_an_outage(
    hass: HomeAssistant,
    loaded: StreamHub,
    freezer: FrozenDateTimeFactory,
    mock_config_entry: MockConfigEntry,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The clock stops with the entry."""
    _break(loaded)
    assert await hass.config_entries.async_unload(mock_config_entry.entry_id)
    await _wait(hass, freezer, DISCONNECT_GRACE + 1)
    assert not _log(caplog, "server")
