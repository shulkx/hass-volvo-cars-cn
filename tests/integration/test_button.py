"""Tests for the refresh button."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.volvo_cars_cn.api.errors import CommandError
from homeassistant.components.button import DOMAIN as BUTTON_DOMAIN, SERVICE_PRESS
from homeassistant.const import ATTR_ENTITY_ID, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from .conftest import StreamHub, setup_integration

ENTITY_ID = "button.volvo_xc60_refresh_vehicle_status"


async def _press(hass: HomeAssistant) -> None:
    await hass.services.async_call(
        BUTTON_DOMAIN, SERVICE_PRESS, {ATTR_ENTITY_ID: ENTITY_ID}, blocking=True
    )


async def test_press(
    hass: HomeAssistant,
    mock_api: StreamHub,
    mock_commands: MagicMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Pressing asks the car to report its state; it needs no state itself."""
    await setup_integration(hass, mock_config_entry)
    assert hass.states.get(ENTITY_ID).state == STATE_UNKNOWN

    await _press(hass)

    mock_commands.async_update_status.assert_awaited_once()


async def test_press_fails(
    hass: HomeAssistant,
    mock_api: StreamHub,
    mock_commands: MagicMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """The reason is shown when the car is offline."""
    await setup_integration(hass, mock_config_entry)
    mock_commands.async_update_status.side_effect = CommandError(
        "offline", status=2, translation_key="car_offline"
    )

    with pytest.raises(HomeAssistantError) as exc_info:
        await _press(hass)

    assert exc_info.value.translation_key == "car_offline"
