"""Tests for the lock."""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import MagicMock

from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.volvo_cars_cn.api.commands import CommandResult
from custom_components.volvo_cars_cn.api.errors import (
    AuthenticationError,
    ClientClosedError,
    CommandError,
    NotSupportedError,
    ServiceError,
)
from custom_components.volvo_cars_cn.api.proto import exterior_pb2, invocation_pb2
from custom_components.volvo_cars_cn.api.services import DataSource
from custom_components.volvo_cars_cn.const import DOMAIN
from homeassistant.components.lock import DOMAIN as LOCK_DOMAIN, LockState
from homeassistant.config_entries import SOURCE_REAUTH
from homeassistant.const import (
    ATTR_ENTITY_ID,
    SERVICE_LOCK,
    SERVICE_UNLOCK,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .conftest import TEST_VIN, StreamHub, locked, setup_integration

ENTITY_ID = "lock.volvo_xc60_lock"
DEADLINE = "sensor.volvo_xc60_ready_to_unlock_until"
LockStatus = exterior_pb2.Exterior.LockStatus
UNLOCKED = LockStatus.LOCK_STATUS_UNLOCKED


@pytest.fixture
async def loaded(
    hass: HomeAssistant, mock_api: StreamHub, mock_config_entry: MockConfigEntry
) -> StreamHub:
    """Set up, with the car reported unlocked."""
    await setup_integration(hass, mock_config_entry)
    mock_api.push(DataSource.EXTERIOR, locked(central_lock=UNLOCKED))
    await hass.async_block_till_done()
    return mock_api


async def _call(hass: HomeAssistant, service: str) -> None:
    await hass.services.async_call(
        LOCK_DOMAIN, service, {ATTR_ENTITY_ID: ENTITY_ID}, blocking=True
    )


async def test_state(
    hass: HomeAssistant,
    mock_api: StreamHub,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """The lock follows the pushed central lock state."""
    await setup_integration(hass, mock_config_entry)
    assert hass.states.get(ENTITY_ID).state == STATE_UNAVAILABLE
    assert entity_registry.async_get(ENTITY_ID).unique_id == f"{TEST_VIN}_lock"

    for status, state in (
        (LockStatus.LOCK_STATUS_LOCKED, LockState.LOCKED),
        (UNLOCKED, LockState.UNLOCKED),
        (LockStatus.LOCK_STATUS_UNSPECIFIED, STATE_UNKNOWN),
    ):
        mock_api.push(DataSource.EXTERIOR, locked(central_lock=status))
        await hass.async_block_till_done()
        assert hass.states.get(ENTITY_ID).state == state


async def test_lock_confirmed_by_push(
    hass: HomeAssistant, loaded: StreamHub, mock_commands: MagicMock
) -> None:
    """The push that arrives with the command result ends the transition."""

    async def lock() -> None:
        assert hass.states.get(ENTITY_ID).state == LockState.LOCKING
        loaded.push(DataSource.EXTERIOR, locked())

    mock_commands.async_lock.side_effect = lock
    await _call(hass, SERVICE_LOCK)

    assert hass.states.get(ENTITY_ID).state == LockState.LOCKED


async def test_lock_waits_for_push(
    hass: HomeAssistant, loaded: StreamHub, mock_commands: MagicMock
) -> None:
    """After success the lock shows locking until the push arrives."""
    await _call(hass, SERVICE_LOCK)
    mock_commands.async_lock.assert_awaited_once()
    assert hass.states.get(ENTITY_ID).state == LockState.LOCKING

    loaded.push(DataSource.EXTERIOR, locked())
    await hass.async_block_till_done()
    assert hass.states.get(ENTITY_ID).state == LockState.LOCKED


async def test_unlock_not_confirmed(
    hass: HomeAssistant,
    loaded: StreamHub,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Without a push, the lock goes back to the reported state after 120 s."""
    loaded.push(DataSource.EXTERIOR, locked())
    await hass.async_block_till_done()

    await _call(hass, SERVICE_UNLOCK)
    assert hass.states.get(ENTITY_ID).state == LockState.UNLOCKING

    freezer.tick(timedelta(seconds=119))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get(ENTITY_ID).state == LockState.UNLOCKING

    freezer.tick(timedelta(seconds=2))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get(ENTITY_ID).state == LockState.LOCKED
    assert "did not report the new state" in caplog.text


@pytest.mark.parametrize(
    ("status", "reason", "key"),
    [
        # The official app explains this one as an open door.
        (11, "invocation_specific_error", "lock_door_open"),
        # Seen with the driver's door open; the message says what to check.
        (8, "unknown_car_error", "lock_failed"),
        (2, "car_offline", "car_offline"),
    ],
)
async def test_lock_errors(
    hass: HomeAssistant,
    loaded: StreamHub,
    mock_commands: MagicMock,
    status: int,
    reason: str,
    key: str,
) -> None:
    """Failed locks get messages of their own where the car's reason is vague."""
    mock_commands.async_lock.side_effect = CommandError(
        "failed", status=status, translation_key=reason
    )
    with pytest.raises(HomeAssistantError) as exc_info:
        await _call(hass, SERVICE_LOCK)

    assert exc_info.value.translation_domain == DOMAIN
    assert exc_info.value.translation_key == key
    assert hass.states.get(ENTITY_ID).state == LockState.UNLOCKED


@pytest.mark.parametrize(
    ("error", "key"),
    [
        (CommandError("offline", status=2, translation_key="car_offline"), "car_offline"),
        (
            CommandError("car error", status=8, translation_key="unknown_car_error"),
            "unknown_car_error",
        ),
        (NotSupportedError("no"), "not_supported"),
        (ServiceError("broken"), "command_failed"),
        (ClientClosedError("closed"), "client_closed"),
    ],
)
async def test_unlock_errors(
    hass: HomeAssistant,
    loaded: StreamHub,
    mock_commands: MagicMock,
    error: Exception,
    key: str,
) -> None:
    """Failures are reported with their reason and the state is restored."""
    loaded.push(DataSource.EXTERIOR, locked())
    await hass.async_block_till_done()
    mock_commands.async_unlock.side_effect = error

    with pytest.raises(HomeAssistantError) as exc_info:
        await _call(hass, SERVICE_UNLOCK)

    assert exc_info.value.translation_key == key
    assert hass.states.get(ENTITY_ID).state == LockState.LOCKED


async def test_auth_error_starts_reauth(
    hass: HomeAssistant, loaded: StreamHub, mock_commands: MagicMock
) -> None:
    """A lost session asks the user to log in again."""
    mock_commands.async_lock.side_effect = AuthenticationError("revoked")

    with pytest.raises(HomeAssistantError) as exc_info:
        await _call(hass, SERVICE_LOCK)
    await hass.async_block_till_done()

    assert exc_info.value.translation_key == "auth_failed"
    flows = hass.config_entries.flow.async_progress()
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]


async def test_lock_when_already_locked(
    hass: HomeAssistant, loaded: StreamHub, mock_commands: MagicMock
) -> None:
    """No transition is left behind when the car already reports the target."""
    loaded.push(DataSource.EXTERIOR, locked())
    await hass.async_block_till_done()

    await _call(hass, SERVICE_LOCK)

    mock_commands.async_lock.assert_awaited_once()
    assert hass.states.get(ENTITY_ID).state == LockState.LOCKED



def _ready_to_unlock(
    seconds: float,
    message: str = "WAITING_FOR_PULL_TRUNK_HANDLE",
    *,
    confirmed: bool = True,
) -> CommandResult:
    """An unlock result: the car waits for the tailgate handle for ``seconds``.

    The deadline is the confirmation time plus ``seconds``, as the server
    sends it; ``confirmed=False`` leaves out the confirmation time.
    """
    now = dt_util.utcnow()
    until = now + timedelta(seconds=seconds)
    response = invocation_pb2.UnlockResponse(
        response=invocation_pb2.InvocationResponse(
            status=invocation_pb2.SUCCESS,
            message=message,
            timestamp=int(now.timestamp() * 1000) if confirmed else 0,
        ),
        ready_to_unlock_until=int(until.timestamp() * 1000),
    )
    return CommandResult("cmd", message, (1, 6), response)


def _reported(seconds_from_now: float, **fields: int) -> exterior_pb2.GetExteriorResponse:
    """A locked exterior state the car reported ``seconds_from_now`` from now."""
    at = dt_util.utcnow() + timedelta(seconds=seconds_from_now)
    message = locked(**fields)
    message.exterior.timestamp.seconds = int(at.timestamp())
    return message


async def _tick(hass: HomeAssistant, freezer: FrozenDateTimeFactory, seconds: float) -> None:
    freezer.tick(timedelta(seconds=seconds))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


@pytest.fixture
async def ready(
    hass: HomeAssistant,
    loaded: StreamHub,
    mock_commands: MagicMock,
    freezer: FrozenDateTimeFactory,
) -> StreamHub:
    """The car is locked and was just unlocked into a two-minute window."""
    loaded.push(DataSource.EXTERIOR, _reported(-600))
    await hass.async_block_till_done()

    async def unlock() -> CommandResult:
        # Until the server answers, the lock shows that it is working on it.
        assert hass.states.get(ENTITY_ID).state == LockState.UNLOCKING
        return _ready_to_unlock(120)

    mock_commands.async_unlock.side_effect = unlock
    await _call(hass, SERVICE_UNLOCK)
    return loaded


async def test_ready_to_unlock_shows_unlocked_for_two_minutes(
    hass: HomeAssistant,
    ready: StreamHub,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """While the tailgate handle unlocks the car, the lock shows unlocked."""
    assert hass.states.get(ENTITY_ID).state == LockState.UNLOCKED
    deadline = dt_util.utcnow() + timedelta(seconds=120)
    assert hass.states.get(DEADLINE).state == deadline.isoformat(timespec="seconds")

    # The snapshot a reopened stream sends still says locked, with the time
    # of an older report: no change.
    ready.push(DataSource.EXTERIOR, _reported(-600))
    await hass.async_block_till_done()
    await _tick(hass, freezer, 119)
    assert hass.states.get(ENTITY_ID).state == LockState.UNLOCKED

    # Nobody pulled the handle: the car stays locked.
    await _tick(hass, freezer, 2)
    assert hass.states.get(ENTITY_ID).state == LockState.LOCKED
    assert hass.states.get(DEADLINE).state == STATE_UNKNOWN
    assert "did not report the new state" not in caplog.text


async def test_ready_to_unlock_ends_when_the_car_unlocks(
    hass: HomeAssistant, ready: StreamHub, freezer: FrozenDateTimeFactory
) -> None:
    """Pulling the handle unlocks the car; the lock then follows the car."""
    ready.push(DataSource.EXTERIOR, locked(central_lock=UNLOCKED))
    await hass.async_block_till_done()
    assert hass.states.get(ENTITY_ID).state == LockState.UNLOCKED
    assert hass.states.get(DEADLINE).state == STATE_UNKNOWN

    await _tick(hass, freezer, 121)
    assert hass.states.get(ENTITY_ID).state == LockState.UNLOCKED


async def test_ready_to_unlock_ends_when_the_car_reports(
    hass: HomeAssistant, ready: StreamHub, freezer: FrozenDateTimeFactory
) -> None:
    """A state the car reports after the window began ends it."""
    await _tick(hass, freezer, 30)
    ready.push(DataSource.EXTERIOR, _reported(-1))
    await hass.async_block_till_done()

    assert hass.states.get(ENTITY_ID).state == LockState.LOCKED
    assert hass.states.get(DEADLINE).state == STATE_UNKNOWN


async def test_lock_refused_during_ready_to_unlock(
    hass: HomeAssistant, ready: StreamHub, mock_commands: MagicMock
) -> None:
    """The car never carries out a lock in the window, so none is sent."""
    with pytest.raises(HomeAssistantError) as exc_info:
        await _call(hass, SERVICE_LOCK)

    assert exc_info.value.translation_key == "lock_ready_to_unlock"
    mock_commands.async_lock.assert_not_awaited()
    assert hass.states.get(ENTITY_ID).state == LockState.UNLOCKED

    # The snapshot of a reopened stream changes nothing either (it once
    # ended a pending lock and the lock showed unlocked again).
    ready.push(DataSource.EXTERIOR, _reported(-600))
    await hass.async_block_till_done()
    assert hass.states.get(ENTITY_ID).state == LockState.UNLOCKED


async def test_unlock_again_keeps_the_window(
    hass: HomeAssistant,
    ready: StreamHub,
    mock_commands: MagicMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Unlocking again does not extend the window the car keeps."""
    deadline = hass.states.get(DEADLINE).state
    await _tick(hass, freezer, 60)
    mock_commands.async_unlock.side_effect = None
    mock_commands.async_unlock.return_value = _ready_to_unlock(120, "SERVICE_ALREADY_ONGOING")

    await _call(hass, SERVICE_UNLOCK)

    assert hass.states.get(ENTITY_ID).state == LockState.UNLOCKED
    assert hass.states.get(DEADLINE).state == deadline
    await _tick(hass, freezer, 61)
    assert hass.states.get(ENTITY_ID).state == LockState.LOCKED


async def test_window_opened_elsewhere_ends_with_the_car_report(
    hass: HomeAssistant,
    loaded: StreamHub,
    mock_commands: MagicMock,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A window another app opened ends when the car reports, not later."""
    loaded.push(DataSource.EXTERIOR, _reported(-600))
    await hass.async_block_till_done()
    mock_commands.async_unlock.return_value = _ready_to_unlock(120, "SERVICE_ALREADY_ONGOING")

    await _call(hass, SERVICE_UNLOCK)
    assert hass.states.get(ENTITY_ID).state == LockState.UNLOCKED

    # The app's window ends 40 s later; the car reports a few seconds after.
    await _tick(hass, freezer, 45)
    loaded.push(DataSource.EXTERIOR, _reported(-1))
    await hass.async_block_till_done()
    assert hass.states.get(ENTITY_ID).state == LockState.LOCKED
    assert hass.states.get(DEADLINE).state == STATE_UNKNOWN


@pytest.mark.parametrize(("seconds", "window"), [(-5, None), (3600, 300)])
async def test_ready_to_unlock_odd_deadlines(
    hass: HomeAssistant,
    loaded: StreamHub,
    mock_commands: MagicMock,
    freezer: FrozenDateTimeFactory,
    seconds: float,
    window: float | None,
) -> None:
    """A deadline in the past gives no window; a far one is cut to 5 minutes."""
    loaded.push(DataSource.EXTERIOR, locked())
    await hass.async_block_till_done()
    mock_commands.async_unlock.return_value = _ready_to_unlock(seconds, confirmed=False)

    await _call(hass, SERVICE_UNLOCK)

    if window is None:
        assert hass.states.get(ENTITY_ID).state == LockState.LOCKED
        assert hass.states.get(DEADLINE).state == STATE_UNKNOWN
        return
    assert hass.states.get(ENTITY_ID).state == LockState.UNLOCKED
    await _tick(hass, freezer, window + 1)
    assert hass.states.get(ENTITY_ID).state == LockState.LOCKED
