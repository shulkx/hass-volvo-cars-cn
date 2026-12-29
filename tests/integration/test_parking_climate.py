"""Tests for the remote climate switch and its sensors.

The handling of refused starts is shared with the remote start switch; see
test_engine_remote_start.py for its timing.
"""

from __future__ import annotations

from collections.abc import Generator
from typing import Any
from unittest.mock import DEFAULT, MagicMock, patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.volvo_cars_cn.api.errors import (
    PARKING_CLIMATE_ERROR_KEYS,
    CommandError,
)
from custom_components.volvo_cars_cn.api.proto import parking_climatization_pb2
from custom_components.volvo_cars_cn.api.services import DataSource
from homeassistant.components.switch import DOMAIN as SWITCH_DOMAIN
from homeassistant.const import (
    ATTR_ENTITY_ID,
    SERVICE_TURN_OFF,
    SERVICE_TURN_ON,
    STATE_OFF,
    STATE_ON,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from .conftest import StreamHub, parking_climate, setup_integration

SWITCH = "switch.volvo_xc60_remote_climate"
STATUS = "sensor.volvo_xc60_remote_climate_status"
END_TIME = "sensor.volvo_xc60_remote_climate_end_time"

Climate = parking_climatization_pb2.ParkingClimatization
ON = Climate.RUNNING_STATUS_ON
OFF = Climate.RUNNING_STATUS_OFF
PENDING = Climate.RUNNING_STATUS_PENDING
NOT_NEEDED = Climate.ERROR_TYPE_NO_START_NEEDED

SOURCE = DataSource.PARKING_CLIMATE

# 2026-01-01 08:00:00 UTC, a made-up time
REPORT_TIME = 1767254400


@pytest.fixture(autouse=True)
def short_report_timeout() -> Generator[None]:
    """Do not wait long for a report that never comes."""
    with patch("custom_components.volvo_cars_cn.switch.START_REPORT_TIMEOUT", 0.05):
        yield


@pytest.fixture
async def loaded(
    hass: HomeAssistant, mock_api: StreamHub, mock_config_entry: MockConfigEntry
) -> StreamHub:
    """Set up, with an older refused start in the car's last report."""
    await setup_integration(hass, mock_config_entry)
    await _push(
        hass,
        mock_api,
        OFF,
        Climate.ERROR_TYPE_BATTERY_LOW,
        reported_at=1000,
        requested_compartment_temperature_celsius=22,
    )
    return mock_api


async def _push(hass: HomeAssistant, api: StreamHub, *args: int, **kwargs: float) -> None:
    api.push(SOURCE, parking_climate(*args, **kwargs))
    await hass.async_block_till_done()


async def _call(hass: HomeAssistant, service: str) -> None:
    await hass.services.async_call(
        SWITCH_DOMAIN, service, {ATTR_ENTITY_ID: SWITCH}, blocking=True
    )


def _state(hass: HomeAssistant, entity_id: str) -> str:
    state = hass.states.get(entity_id)
    assert state is not None, entity_id
    return state.state


async def test_states(
    hass: HomeAssistant, mock_api: StreamHub, mock_config_entry: MockConfigEntry
) -> None:
    """On only while the car says it runs; the reason shows once it does not."""
    await setup_integration(hass, mock_config_entry)
    assert _state(hass, SWITCH) == STATE_UNAVAILABLE

    low_battery = Climate.ERROR_TYPE_BATTERY_LOW
    for args, switch, text in (
        ((Climate.RUNNING_STATUS_UNSPECIFIED,), STATE_OFF, "off"),
        ((PENDING, low_battery), STATE_OFF, "starting"),
        ((ON, low_battery), STATE_ON, "running"),
        ((OFF, low_battery), STATE_OFF, "low_battery"),
        ((OFF, NOT_NEEDED), STATE_OFF, "not_needed"),
        ((OFF, 99), STATE_OFF, "other"),
        ((OFF,), STATE_OFF, "off"),
    ):
        await _push(hass, mock_api, *args)
        assert (_state(hass, SWITCH), _state(hass, STATUS)) == (switch, text)


async def test_end_time(
    hass: HomeAssistant, mock_api: StreamHub, mock_config_entry: MockConfigEntry
) -> None:
    """From the end or the minutes left; only cars that report one have it."""
    await setup_integration(hass, mock_config_entry)
    await _push(hass, mock_api, ON, reported_at=REPORT_TIME)
    assert hass.states.get(END_TIME) is None

    await _push(hass, mock_api, ON, reported_at=REPORT_TIME, runtime_left_minutes=30)
    assert _state(hass, END_TIME) == "2026-01-01T08:30:00+00:00"
    await _push(
        hass,
        mock_api,
        ON,
        reported_at=REPORT_TIME,
        runtime_left_minutes=30,
        ending_at=REPORT_TIME + 600,
    )
    assert _state(hass, END_TIME) == "2026-01-01T08:10:00+00:00"
    await _push(hass, mock_api, OFF, reported_at=REPORT_TIME, runtime_left_minutes=30)
    assert _state(hass, END_TIME) == STATE_UNKNOWN


async def test_start_and_stop(
    hass: HomeAssistant, loaded: StreamHub, mock_commands: MagicMock
) -> None:
    """The start uses the car's settings; no second one while it starts or runs."""
    await _call(hass, SERVICE_TURN_ON)
    (settings,) = mock_commands.async_parking_climate_start.await_args.args
    assert settings.requested_compartment_temperature_celsius == 22
    # The old reason is no news, and pending does not end the transition
    assert _state(hass, SWITCH) == STATE_ON
    await _push(hass, loaded, PENDING, reported_at=2000)
    assert _state(hass, SWITCH) == STATE_ON
    await _call(hass, SERVICE_TURN_ON)
    await _push(hass, loaded, ON, reported_at=2001)
    await _call(hass, SERVICE_TURN_ON)
    mock_commands.async_parking_climate_start.assert_awaited_once()

    await _call(hass, SERVICE_TURN_OFF)
    mock_commands.async_parking_climate_stop.assert_awaited_once_with()
    assert _state(hass, SWITCH) == STATE_OFF
    await _push(hass, loaded, OFF, reported_at=2100)
    assert _state(hass, SWITCH) == STATE_OFF


@pytest.mark.parametrize("command_fails", [True, False])
@pytest.mark.parametrize("error", [*PARKING_CLIMATE_ERROR_KEYS, 99])
async def test_start_refused(
    hass: HomeAssistant,
    loaded: StreamHub,
    mock_commands: MagicMock,
    error: int,
    command_fails: bool,
) -> None:
    """The car's reason is shown. A comfortable cabin is no failure."""

    async def start(settings: Climate) -> Any:
        hass.loop.call_later(
            0.01, loaded.push, SOURCE, parking_climate(OFF, error, reported_at=2000)
        )
        if command_fails:
            raise CommandError("refused", status=8, translation_key="unknown_car_error")
        return DEFAULT

    mock_commands.async_parking_climate_start.side_effect = start
    key = PARKING_CLIMATE_ERROR_KEYS.get(error, "other")
    if error == NOT_NEEDED:
        await _call(hass, SERVICE_TURN_ON)
    else:
        with pytest.raises(HomeAssistantError) as exc_info:
            await _call(hass, SERVICE_TURN_ON)
        assert exc_info.value.translation_key == f"climate_start_{key}"
        assert str(exc_info.value) != exc_info.value.translation_key

    assert (_state(hass, SWITCH), _state(hass, STATUS)) == (STATE_OFF, key)


async def test_command_fails_without_a_reason(
    hass: HomeAssistant, loaded: StreamHub, mock_commands: MagicMock
) -> None:
    """Without a new report, the command's own reason is shown."""
    mock_commands.async_parking_climate_start.side_effect = CommandError(
        "offline", status=2, translation_key="car_offline"
    )
    with pytest.raises(HomeAssistantError) as exc_info:
        await _call(hass, SERVICE_TURN_ON)
    assert exc_info.value.translation_key == "car_offline"
    assert _state(hass, SWITCH) == STATE_OFF
