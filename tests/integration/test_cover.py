"""Tests for the windows cover."""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import MagicMock

from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.volvo_cars_cn.api.capabilities import (
    Capability,
    VehicleCapabilities,
)
from custom_components.volvo_cars_cn.api.errors import CommandError
from custom_components.volvo_cars_cn.api.proto import exterior_pb2
from custom_components.volvo_cars_cn.api.services import DataSource
from homeassistant.components.cover import DOMAIN as COVER_DOMAIN, CoverState
from homeassistant.const import (
    ATTR_ENTITY_ID,
    SERVICE_CLOSE_COVER,
    SERVICE_OPEN_COVER,
    SERVICE_TOGGLE,
    STATE_UNKNOWN,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from .conftest import TEST_VIN, StreamHub, exterior, locked, setup_integration

ENTITY_ID = "cover.volvo_xc60_windows"
OpenStatus = exterior_pb2.Exterior.OpenStatus

ALL_OPEN = dict.fromkeys(
    ("front_left_window", "front_right_window", "rear_left_window", "rear_right_window"),
    OpenStatus.OPEN_STATUS_OPEN,
)


@pytest.fixture
async def loaded(
    hass: HomeAssistant, mock_api: StreamHub, mock_config_entry: MockConfigEntry
) -> StreamHub:
    """Set up, with everything closed."""
    await setup_integration(hass, mock_config_entry)
    mock_api.push(DataSource.EXTERIOR, locked())
    await hass.async_block_till_done()
    return mock_api


async def _call(hass: HomeAssistant, service: str) -> None:
    await hass.services.async_call(
        COVER_DOMAIN, service, {ATTR_ENTITY_ID: ENTITY_ID}, blocking=True
    )


@pytest.mark.parametrize(
    ("message", "state"),
    [
        (locked(), CoverState.CLOSED),
        (locked(rear_left_window=OpenStatus.OPEN_STATUS_AJAR), CoverState.OPEN),
        (exterior(front_left_window=OpenStatus.OPEN_STATUS_CLOSED), CoverState.CLOSED),
        (exterior(front_left_door=OpenStatus.OPEN_STATUS_OPEN), STATE_UNKNOWN),
    ],
)
async def test_state(
    hass: HomeAssistant, loaded: StreamHub, message: object, state: str
) -> None:
    """Open as soon as one window is; unknown if the car reports none."""
    loaded.push(DataSource.EXTERIOR, message)  # type: ignore[arg-type]
    await hass.async_block_till_done()
    assert hass.states.get(ENTITY_ID).state == state


async def test_open_and_close(
    hass: HomeAssistant, loaded: StreamHub, mock_commands: MagicMock
) -> None:
    """Opening and closing show until the car reports the windows."""
    await _call(hass, SERVICE_OPEN_COVER)
    mock_commands.async_windows.assert_awaited_once_with(open_all=True)
    assert hass.states.get(ENTITY_ID).state == CoverState.OPENING
    loaded.push(DataSource.EXTERIOR, locked(**ALL_OPEN))
    await hass.async_block_till_done()
    assert hass.states.get(ENTITY_ID).state == CoverState.OPEN

    mock_commands.async_windows.reset_mock()
    await _call(hass, SERVICE_CLOSE_COVER)
    mock_commands.async_windows.assert_awaited_once_with(open_all=False)
    loaded.push(
        DataSource.EXTERIOR, locked(rear_left_window=OpenStatus.OPEN_STATUS_OPEN)
    )
    await hass.async_block_till_done()
    assert hass.states.get(ENTITY_ID).state == CoverState.CLOSING
    loaded.push(DataSource.EXTERIOR, locked())
    await hass.async_block_till_done()
    assert hass.states.get(ENTITY_ID).state == CoverState.CLOSED


async def test_toggle_opens_only_closed_windows(
    hass: HomeAssistant, loaded: StreamHub, mock_commands: MagicMock
) -> None:
    """With any window open, or while they move, toggling closes them."""

    async def toggled() -> bool:
        mock_commands.async_windows.reset_mock()
        await _call(hass, SERVICE_TOGGLE)
        return mock_commands.async_windows.await_args.kwargs["open_all"]

    assert await toggled()
    assert not await toggled()  # still opening
    # The car leaves one open: Home Assistant's own toggle would open the rest
    loaded.push(DataSource.EXTERIOR, locked())
    loaded.push(
        DataSource.EXTERIOR, locked(rear_left_window=OpenStatus.OPEN_STATUS_OPEN)
    )
    await hass.async_block_till_done()
    assert hass.states.get(ENTITY_ID).state == CoverState.OPEN
    assert not await toggled()


async def test_not_confirmed(
    hass: HomeAssistant, loaded: StreamHub, freezer: FrozenDateTimeFactory
) -> None:
    """Without confirmation the reported state returns after 120 s."""
    await _call(hass, SERVICE_OPEN_COVER)
    freezer.tick(timedelta(seconds=121))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get(ENTITY_ID).state == CoverState.CLOSED


async def test_open_fails(
    hass: HomeAssistant, loaded: StreamHub, mock_commands: MagicMock
) -> None:
    """A failed command restores the reported state and says why."""
    mock_commands.async_windows.side_effect = CommandError(
        "offline", status=2, translation_key="car_offline"
    )
    with pytest.raises(HomeAssistantError) as exc_info:
        await _call(hass, SERVICE_OPEN_COVER)
    assert exc_info.value.translation_key == "car_offline"
    assert hass.states.get(ENTITY_ID).state == CoverState.CLOSED


@pytest.mark.parametrize(
    "capabilities", [{TEST_VIN: VehicleCapabilities({Capability.WINDOWS: False})}]
)
async def test_car_without_window_control(hass: HomeAssistant, loaded: StreamHub) -> None:
    """The window states stay; the control is not shown."""
    assert hass.states.get(ENTITY_ID) is None
    assert hass.states.get("binary_sensor.volvo_xc60_front_left_window") is not None
