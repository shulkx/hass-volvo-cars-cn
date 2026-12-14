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

from custom_components.volvo_cars_cn.api.errors import (
    AuthenticationError,
    ClientClosedError,
    CommandError,
    NotSupportedError,
    ServiceError,
)
from custom_components.volvo_cars_cn.api.proto import exterior_pb2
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

from .conftest import TEST_VIN, StreamHub, locked, setup_integration

ENTITY_ID = "lock.volvo_xc60_lock"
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


async def test_lock_with_door_open(
    hass: HomeAssistant, loaded: StreamHub, mock_commands: MagicMock
) -> None:
    """The command-specific error of Lock means a door is open."""
    mock_commands.async_lock.side_effect = CommandError(
        "door open", status=11, translation_key="invocation_specific_error"
    )
    with pytest.raises(HomeAssistantError) as exc_info:
        await _call(hass, SERVICE_LOCK)

    assert exc_info.value.translation_domain == DOMAIN
    assert exc_info.value.translation_key == "lock_door_open"
    assert hass.states.get(ENTITY_ID).state == LockState.UNLOCKED


@pytest.mark.parametrize(
    ("error", "key"),
    [
        (CommandError("offline", status=2, translation_key="car_offline"), "car_offline"),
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
