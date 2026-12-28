"""Tests for the buttons."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.volvo_cars_cn.api.capabilities import (
    Capability,
    VehicleCapabilities,
)
from custom_components.volvo_cars_cn.api.errors import CommandError
from custom_components.volvo_cars_cn.api.proto import invocation_pb2
from homeassistant.components.button import DOMAIN as BUTTON_DOMAIN, SERVICE_PRESS
from homeassistant.const import ATTR_ENTITY_ID, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError

from .conftest import TEST_VIN, StreamHub, setup_integration

REFRESH = "button.volvo_xc60_refresh_vehicle_status"
TAILGATE = "button.volvo_xc60_open_tailgate"
HONK_FLASH = "button.volvo_xc60_honk_and_flash"
FLASH = "button.volvo_xc60_flash_lights"

COMMANDS = ("async_update_status", "async_tailgate", "async_honk_flash")


async def _press(hass: HomeAssistant, entity_id: str) -> None:
    await hass.services.async_call(
        BUTTON_DOMAIN, SERVICE_PRESS, {ATTR_ENTITY_ID: entity_id}, blocking=True
    )


@pytest.mark.parametrize(
    ("entity_id", "command", "args", "kwargs"),
    [
        (REFRESH, "async_update_status", (), {}),
        (TAILGATE, "async_tailgate", (), {"open_tailgate": True}),
        (HONK_FLASH, "async_honk_flash", (invocation_pb2.HONK_AND_FLASH,), {}),
        (FLASH, "async_honk_flash", (invocation_pb2.FLASH,), {}),
    ],
)
async def test_press(
    hass: HomeAssistant,
    mock_api: StreamHub,
    mock_commands: MagicMock,
    mock_config_entry: MockConfigEntry,
    entity_id: str,
    command: str,
    args: tuple[int, ...],
    kwargs: dict[str, bool],
) -> None:
    """Pressing sends just that command; a button needs no state."""
    await setup_integration(hass, mock_config_entry)
    assert hass.states.get(entity_id).state == STATE_UNKNOWN

    await _press(hass, entity_id)

    getattr(mock_commands, command).assert_awaited_once_with(*args, **kwargs)
    for other in COMMANDS:
        if other != command:
            getattr(mock_commands, other).assert_not_awaited()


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
        await _press(hass, REFRESH)

    assert exc_info.value.translation_key == "car_offline"


@pytest.mark.parametrize(
    "capabilities",
    [
        {
            TEST_VIN: VehicleCapabilities(
                {
                    Capability.UPDATE_STATUS: True,
                    Capability.TAILGATE: False,
                    Capability.HONK_AND_FLASH: False,
                    Capability.FLASH: True,
                }
            )
        }
    ],
)
async def test_only_what_the_car_can_do(
    hass: HomeAssistant, mock_api: StreamHub, mock_config_entry: MockConfigEntry
) -> None:
    """Each button has its own flag."""
    await setup_integration(hass, mock_config_entry)
    shown = {
        entity_id: hass.states.get(entity_id) is not None
        for entity_id in (REFRESH, TAILGATE, HONK_FLASH, FLASH)
    }
    assert shown == {REFRESH: True, TAILGATE: False, HONK_FLASH: False, FLASH: True}
