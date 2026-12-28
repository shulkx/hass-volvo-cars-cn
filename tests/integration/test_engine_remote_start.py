"""Tests for the remote start switch, its duration and its sensors."""

from __future__ import annotations

import asyncio
from collections.abc import Generator
from datetime import timedelta
from typing import Any
from unittest.mock import DEFAULT, MagicMock, patch

from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
    mock_restore_cache_with_extra_data,
)

from custom_components.volvo_cars_cn.api.capabilities import (
    Capability,
    VehicleCapabilities,
)
from custom_components.volvo_cars_cn.api.errors import (
    ENGINE_START_ERROR_KEYS,
    AuthenticationError,
    CommandError,
)
from custom_components.volvo_cars_cn.api.proto import engine_remote_start_pb2
from custom_components.volvo_cars_cn.api.services import DataSource
from homeassistant.components.number import (
    ATTR_MAX,
    ATTR_MIN,
    ATTR_VALUE,
    DOMAIN as NUMBER_DOMAIN,
    SERVICE_SET_VALUE,
)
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
from homeassistant.core import HomeAssistant, State
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .conftest import (
    TEST_VIN,
    StreamHub,
    engine_remote_start,
    pre_cleaning,
    setup_integration,
)

SWITCH = "switch.volvo_xc60_remote_start"
STATUS = "sensor.volvo_xc60_remote_start_status"
END_TIME = "sensor.volvo_xc60_remote_start_end_time"
DURATION = "number.volvo_xc60_remote_start_duration"

ERS = engine_remote_start_pb2.EngineRemoteStart
OFF = ERS.RUNNING_STATUS_OFF
STARTING = ERS.RUNNING_STATUS_STARTING
RUNNING = ERS.RUNNING_STATUS_RUNNING
STOPPING = ERS.RUNNING_STATUS_STOPPING

SOURCE = DataSource.ENGINE_REMOTE_START


@pytest.fixture(autouse=True)
def short_report_timeout() -> Generator[None]:
    """Do not wait long for a report that never comes."""
    with patch(
        "custom_components.volvo_cars_cn.switch.ENGINE_START_REPORT_TIMEOUT", 0.05
    ):
        yield


@pytest.fixture
async def loaded(
    hass: HomeAssistant, mock_api: StreamHub, mock_config_entry: MockConfigEntry
) -> StreamHub:
    """Set up, with an older failed start in the car's last report."""
    await setup_integration(hass, mock_config_entry)
    mock_api.push(
        SOURCE, engine_remote_start(OFF, ERS.ERROR_TYPE_KEY_IN_CAR, reported_at=1000)
    )
    await hass.async_block_till_done()
    return mock_api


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
    """Only a running remote start is on; the end time shows only then."""
    await setup_integration(hass, mock_config_entry)
    assert _state(hass, SWITCH) == STATE_UNAVAILABLE

    for status, switch, text in (
        (ERS.RUNNING_STATUS_UNSPECIFIED, STATE_OFF, "off"),
        (STARTING, STATE_OFF, "starting"),
        (RUNNING, STATE_ON, "running"),
        (STOPPING, STATE_OFF, "stopping"),
        (OFF, STATE_OFF, "off"),
    ):
        mock_api.push(SOURCE, engine_remote_start(status, ending_at=1_767_225_600))
        await hass.async_block_till_done()
        assert (_state(hass, SWITCH), _state(hass, STATUS)) == (switch, text)
        assert _state(hass, END_TIME) == (
            "2026-01-01T00:00:00+00:00" if status == RUNNING else STATE_UNKNOWN
        )


async def test_status_shows_an_unknown_error(hass: HomeAssistant, loaded: StreamHub) -> None:
    """An error this version does not know is still a failure."""
    assert _state(hass, STATUS) == "key_in_car"
    loaded.push(SOURCE, engine_remote_start(OFF, 99, reported_at=2000))
    await hass.async_block_till_done()
    assert _state(hass, STATUS) == "other"


async def test_start_and_stop(
    hass: HomeAssistant, loaded: StreamHub, mock_commands: MagicMock
) -> None:
    """The switch shows the requested state until the car reports it."""
    await _call(hass, SERVICE_TURN_ON)
    mock_commands.async_engine_start.assert_awaited_once_with(8)
    # The old error is no news, and starting does not end the transition
    assert _state(hass, SWITCH) == STATE_ON
    loaded.push(
        SOURCE, engine_remote_start(STARTING, ERS.ERROR_TYPE_KEY_IN_CAR, reported_at=2000)
    )
    await hass.async_block_till_done()
    assert _state(hass, SWITCH) == STATE_ON
    loaded.push(SOURCE, engine_remote_start(RUNNING, reported_at=2001))
    await hass.async_block_till_done()
    assert _state(hass, SWITCH) == STATE_ON

    # Running already: no second start
    await _call(hass, SERVICE_TURN_ON)
    mock_commands.async_engine_start.assert_awaited_once()

    await _call(hass, SERVICE_TURN_OFF)
    mock_commands.async_engine_stop.assert_awaited_once_with()
    assert _state(hass, SWITCH) == STATE_OFF
    loaded.push(SOURCE, engine_remote_start(OFF, reported_at=2100))
    await hass.async_block_till_done()
    assert _state(hass, SWITCH) == STATE_OFF


async def test_no_second_start(
    hass: HomeAssistant, loaded: StreamHub, mock_commands: MagicMock
) -> None:
    """The car allows two remote starts in a row, so none may be wasted."""
    sent = asyncio.Event()
    answer = asyncio.Event()

    async def start(minutes: int) -> Any:
        sent.set()
        await answer.wait()
        return DEFAULT

    mock_commands.async_engine_start.side_effect = start
    first = hass.async_create_task(_call(hass, SERVICE_TURN_ON))
    await sent.wait()
    await _call(hass, SERVICE_TURN_ON)  # while the command runs
    answer.set()
    await first
    await _call(hass, SERVICE_TURN_ON)  # sent, not confirmed yet
    assert _state(hass, SWITCH) == STATE_ON
    mock_commands.async_engine_start.assert_awaited_once()


async def test_start_requested_elsewhere(
    hass: HomeAssistant, loaded: StreamHub, mock_commands: MagicMock
) -> None:
    """No start while the phone app's start is under way, unless it is stuck."""
    now = int(dt_util.utcnow().timestamp())
    loaded.push(SOURCE, engine_remote_start(STARTING, reported_at=now))
    await hass.async_block_till_done()
    await _call(hass, SERVICE_TURN_ON)
    mock_commands.async_engine_start.assert_not_awaited()

    loaded.push(SOURCE, engine_remote_start(STARTING, reported_at=now - 600))
    await hass.async_block_till_done()
    await _call(hass, SERVICE_TURN_ON)
    mock_commands.async_engine_start.assert_awaited_once()


async def test_start_right_after_a_stop(
    hass: HomeAssistant, loaded: StreamHub, mock_commands: MagicMock
) -> None:
    """A start is sent although the car still reports the run that was stopped."""
    loaded.push(SOURCE, engine_remote_start(RUNNING, reported_at=2000))
    await hass.async_block_till_done()
    await _call(hass, SERVICE_TURN_OFF)
    assert _state(hass, SWITCH) == STATE_OFF

    await _call(hass, SERVICE_TURN_ON)

    mock_commands.async_engine_start.assert_awaited_once()
    assert _state(hass, SWITCH) == STATE_ON


async def test_two_starts_waiting_for_a_stop(
    hass: HomeAssistant, loaded: StreamHub, mock_commands: MagicMock
) -> None:
    """Of two starts that wait for the stop command, only one is sent."""
    loaded.push(SOURCE, engine_remote_start(RUNNING, reported_at=2000))
    await hass.async_block_till_done()
    stopping = asyncio.Event()
    stopped = asyncio.Event()

    async def stop() -> Any:
        stopping.set()
        await stopped.wait()
        return DEFAULT

    mock_commands.async_engine_stop.side_effect = stop
    calls = [hass.async_create_task(_call(hass, SERVICE_TURN_OFF))]
    await stopping.wait()
    calls += [hass.async_create_task(_call(hass, SERVICE_TURN_ON)) for _ in range(2)]
    await asyncio.sleep(0)
    mock_commands.async_engine_start.assert_not_awaited()
    stopped.set()
    await asyncio.gather(*calls)
    mock_commands.async_engine_start.assert_awaited_once()


async def test_stop_does_not_wait_for_other_functions(
    hass: HomeAssistant, loaded: StreamHub, mock_commands: MagicMock
) -> None:
    """The engine can be stopped while air purification waits for the car."""
    loaded.push(DataSource.PRE_CLEANING, pre_cleaning(0))
    loaded.push(SOURCE, engine_remote_start(RUNNING, reported_at=2000))
    await hass.async_block_till_done()
    waiting = asyncio.Event()
    answer = asyncio.Event()

    async def purify(start: bool) -> Any:
        waiting.set()
        await answer.wait()
        return DEFAULT

    mock_commands.async_pre_cleaning.side_effect = purify
    other = hass.async_create_task(
        hass.services.async_call(
            SWITCH_DOMAIN,
            SERVICE_TURN_ON,
            {ATTR_ENTITY_ID: "switch.volvo_xc60_air_purification"},
            blocking=True,
        )
    )
    await waiting.wait()

    await _call(hass, SERVICE_TURN_OFF)

    mock_commands.async_engine_stop.assert_awaited_once()
    assert not other.done()
    answer.set()
    await other


async def test_stop_right_after_a_refused_start(
    hass: HomeAssistant, loaded: StreamHub, mock_commands: MagicMock
) -> None:
    """The start's error does not end the transition of a later stop."""
    with patch(
        "custom_components.volvo_cars_cn.switch.ENGINE_START_REPORT_TIMEOUT", 5
    ):
        start = hass.async_create_task(_call(hass, SERVICE_TURN_ON))
        while not mock_commands.async_engine_start.await_count:
            await asyncio.sleep(0)
        await asyncio.sleep(0)
        await _call(hass, SERVICE_TURN_OFF)
        mock_commands.async_engine_stop.assert_awaited_once()
        loaded.push(
            SOURCE, engine_remote_start(OFF, ERS.ERROR_TYPE_DOOR_OPEN, reported_at=2000)
        )
        with pytest.raises(HomeAssistantError):
            await start
    assert _state(hass, SWITCH) == STATE_OFF


async def test_start_is_confirmed_while_the_command_runs(
    hass: HomeAssistant, loaded: StreamHub, mock_commands: MagicMock
) -> None:
    """The report may come before the command's result."""

    async def start(minutes: int) -> Any:
        loaded.push(SOURCE, engine_remote_start(RUNNING, reported_at=2000))
        return DEFAULT

    mock_commands.async_engine_start.side_effect = start
    await _call(hass, SERVICE_TURN_ON)
    assert _state(hass, SWITCH) == STATE_ON

    loaded.push(SOURCE, engine_remote_start(OFF, reported_at=2100))
    await hass.async_block_till_done()
    assert _state(hass, SWITCH) == STATE_OFF


@pytest.mark.parametrize(
    ("error", "command_fails"),
    [*((error, True) for error in ENGINE_START_ERROR_KEYS), (ERS.ERROR_TYPE_DOOR_OPEN, False)],
)
async def test_start_refused(
    hass: HomeAssistant,
    loaded: StreamHub,
    mock_commands: MagicMock,
    error: int,
    command_fails: bool,
) -> None:
    """The car's reason is shown, whatever the command itself ends with."""

    async def start(minutes: int) -> Any:
        hass.loop.call_later(
            0.01, loaded.push, SOURCE, engine_remote_start(OFF, error, reported_at=2000)
        )
        if command_fails:
            raise CommandError("refused", status=8, translation_key="unknown_car_error")
        return DEFAULT

    mock_commands.async_engine_start.side_effect = start
    with pytest.raises(HomeAssistantError) as exc_info:
        await _call(hass, SERVICE_TURN_ON)

    key = ENGINE_START_ERROR_KEYS[error]
    assert exc_info.value.translation_key == f"engine_start_{key}"
    assert _state(hass, SWITCH) == STATE_OFF
    assert _state(hass, STATUS) == key


async def test_error_reported_before_the_result(
    hass: HomeAssistant, loaded: StreamHub, mock_commands: MagicMock
) -> None:
    """An error counts once the command has ended, even if it came before."""

    async def start(minutes: int) -> Any:
        loaded.push(
            SOURCE, engine_remote_start(OFF, ERS.ERROR_TYPE_HOOD_OPEN, reported_at=2000)
        )
        assert _state(hass, SWITCH) == STATE_ON
        return DEFAULT

    mock_commands.async_engine_start.side_effect = start
    with pytest.raises(HomeAssistantError) as exc_info:
        await _call(hass, SERVICE_TURN_ON)

    assert exc_info.value.translation_key == "engine_start_hood_open"
    assert _state(hass, SWITCH) == STATE_OFF


async def test_error_reported_late(hass: HomeAssistant, loaded: StreamHub) -> None:
    """A late error ends the transition at once instead of after two minutes."""
    await _call(hass, SERVICE_TURN_ON)
    assert _state(hass, SWITCH) == STATE_ON

    loaded.push(SOURCE, engine_remote_start(OFF, ERS.ERROR_TYPE_LOW_FUEL, reported_at=2000))
    await hass.async_block_till_done()

    assert _state(hass, SWITCH) == STATE_OFF
    assert _state(hass, STATUS) == "low_fuel"


@pytest.mark.parametrize(
    ("raised", "expected"),
    [
        (CommandError("offline", status=2, translation_key="car_offline"), "car_offline"),
        (AuthenticationError("gone"), "auth_failed"),
    ],
)
async def test_start_fails_without_a_report(
    hass: HomeAssistant,
    loaded: StreamHub,
    mock_commands: MagicMock,
    raised: Exception,
    expected: str,
) -> None:
    """Without a new error from the car, the command's own reason is shown."""
    mock_commands.async_engine_start.side_effect = raised
    with pytest.raises(HomeAssistantError) as exc_info:
        await _call(hass, SERVICE_TURN_ON)

    assert exc_info.value.translation_key == expected
    assert _state(hass, SWITCH) == STATE_OFF


async def test_not_confirmed(
    hass: HomeAssistant, loaded: StreamHub, freezer: FrozenDateTimeFactory
) -> None:
    """Without any report the switch falls back after 120 s."""
    # The frozen clock also stops the wait for a report
    with patch(
        "custom_components.volvo_cars_cn.switch.ENGINE_START_REPORT_TIMEOUT", 0
    ):
        await _call(hass, SERVICE_TURN_ON)
    assert _state(hass, SWITCH) == STATE_ON
    freezer.tick(timedelta(seconds=121))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert _state(hass, SWITCH) == STATE_OFF


async def test_duration(
    hass: HomeAssistant,
    loaded: StreamHub,
    mock_commands: MagicMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """The set duration goes with the start command and survives a reload."""
    state = hass.states.get(DURATION)
    assert (state.state, state.attributes[ATTR_MIN], state.attributes[ATTR_MAX]) == ("8", 1, 15)
    # Next to the switch on the device page, not in the configuration section
    assert er.async_get(hass).async_get(DURATION).entity_category is None

    await hass.services.async_call(
        NUMBER_DOMAIN,
        SERVICE_SET_VALUE,
        {ATTR_ENTITY_ID: DURATION, ATTR_VALUE: 12},
        blocking=True,
    )
    assert _state(hass, DURATION) == "12"

    assert await hass.config_entries.async_reload(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert _state(hass, DURATION) == "12"
    loaded.push(SOURCE, engine_remote_start(OFF, reported_at=1000))
    await hass.async_block_till_done()
    await _call(hass, SERVICE_TURN_ON)
    mock_commands.async_engine_start.assert_awaited_once_with(12)


async def test_duration_after_restart(
    hass: HomeAssistant, mock_api: StreamHub, mock_config_entry: MockConfigEntry
) -> None:
    """The duration is restored when Home Assistant starts."""
    mock_restore_cache_with_extra_data(
        hass,
        [
            (
                State(DURATION, "5"),
                {
                    "native_max_value": 15,
                    "native_min_value": 1,
                    "native_step": 1,
                    "native_unit_of_measurement": "min",
                    "native_value": 5,
                },
            )
        ],
    )
    await setup_integration(hass, mock_config_entry)
    assert _state(hass, DURATION) == "5"


@pytest.mark.parametrize(
    "capabilities",
    [{TEST_VIN: VehicleCapabilities({Capability.ENGINE_REMOTE_START: False})}],
)
async def test_car_without_remote_start(
    hass: HomeAssistant, mock_api: StreamHub, mock_config_entry: MockConfigEntry
) -> None:
    """Nothing of it is shown or subscribed."""
    await setup_integration(hass, mock_config_entry)
    for entity_id in (SWITCH, STATUS, END_TIME, DURATION):
        assert hass.states.get(entity_id) is None
    assert (TEST_VIN, SOURCE) not in mock_api.streams
