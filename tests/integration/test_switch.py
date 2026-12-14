"""Tests for the air purification switch."""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import MagicMock

from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from custom_components.volvo_cars_cn.api.errors import CommandError
from custom_components.volvo_cars_cn.api.proto import pre_cleaning_pb2
from custom_components.volvo_cars_cn.api.services import DataSource
from homeassistant.components.switch import DOMAIN as SWITCH_DOMAIN
from homeassistant.const import (
    ATTR_ENTITY_ID,
    SERVICE_TURN_OFF,
    SERVICE_TURN_ON,
    STATE_OFF,
    STATE_ON,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from .conftest import TEST_VIN, StreamHub, pre_cleaning, setup_integration

ENTITY_ID = "switch.volvo_xc60_air_purification"
RunningStatus = pre_cleaning_pb2.PreCleaning.RunningStatus


@pytest.fixture
async def loaded(
    hass: HomeAssistant, mock_api: StreamHub, mock_config_entry: MockConfigEntry
) -> StreamHub:
    """Set up, with air purification reported off."""
    await setup_integration(hass, mock_config_entry)
    mock_api.push(DataSource.PRE_CLEANING, pre_cleaning(RunningStatus.RUNNING_STATUS_OFF))
    await hass.async_block_till_done()
    return mock_api


async def _call(hass: HomeAssistant, service: str) -> None:
    await hass.services.async_call(
        SWITCH_DOMAIN, service, {ATTR_ENTITY_ID: ENTITY_ID}, blocking=True
    )


async def test_state(
    hass: HomeAssistant, mock_api: StreamHub, mock_config_entry: MockConfigEntry
) -> None:
    """Running or pending is on; never having run is off."""
    await setup_integration(hass, mock_config_entry)
    mock_api.push(
        DataSource.PRE_CLEANING,
        pre_cleaning_pb2.GetPreCleaningResponse(vin=TEST_VIN),
    )
    await hass.async_block_till_done()
    assert hass.states.get(ENTITY_ID).state == STATE_OFF

    for status, state in (
        (RunningStatus.RUNNING_STATUS_ON, STATE_ON),
        (RunningStatus.RUNNING_STATUS_PENDING, STATE_ON),
        (RunningStatus.RUNNING_STATUS_OFF, STATE_OFF),
    ):
        mock_api.push(DataSource.PRE_CLEANING, pre_cleaning(status))
        await hass.async_block_till_done()
        assert hass.states.get(ENTITY_ID).state == state


async def test_turn_on_and_off(
    hass: HomeAssistant, loaded: StreamHub, mock_commands: MagicMock
) -> None:
    """The switch shows the requested state until the car reports it."""
    await _call(hass, SERVICE_TURN_ON)
    mock_commands.async_pre_cleaning.assert_awaited_once_with(start=True)
    assert hass.states.get(ENTITY_ID).state == STATE_ON

    loaded.push(DataSource.PRE_CLEANING, pre_cleaning(RunningStatus.RUNNING_STATUS_ON))
    await hass.async_block_till_done()
    assert hass.states.get(ENTITY_ID).state == STATE_ON

    async def stop(start: bool) -> None:
        loaded.push(DataSource.PRE_CLEANING, pre_cleaning(RunningStatus.RUNNING_STATUS_OFF))

    mock_commands.async_pre_cleaning.side_effect = stop
    await _call(hass, SERVICE_TURN_OFF)
    assert hass.states.get(ENTITY_ID).state == STATE_OFF


async def test_not_confirmed(
    hass: HomeAssistant, loaded: StreamHub, freezer: FrozenDateTimeFactory
) -> None:
    """Without confirmation the switch falls back after 120 s."""
    await _call(hass, SERVICE_TURN_ON)
    assert hass.states.get(ENTITY_ID).state == STATE_ON

    freezer.tick(timedelta(seconds=121))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()

    assert hass.states.get(ENTITY_ID).state == STATE_OFF


async def test_turn_on_fails(
    hass: HomeAssistant, loaded: StreamHub, mock_commands: MagicMock
) -> None:
    """A failed command restores the reported state."""
    mock_commands.async_pre_cleaning.side_effect = CommandError(
        "busy", status=12, translation_key="conflicting_invocation"
    )
    with pytest.raises(HomeAssistantError) as exc_info:
        await _call(hass, SERVICE_TURN_ON)

    assert exc_info.value.translation_key == "conflicting_invocation"
    assert hass.states.get(ENTITY_ID).state == STATE_OFF
