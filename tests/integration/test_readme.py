"""Test that the automation example in the README works as it is."""

from __future__ import annotations

from pathlib import Path
import re

from freezegun.api import FrozenDateTimeFactory
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
    async_mock_service,
)

from custom_components.volvo_cars_cn.api.services import DataSource
from homeassistant.components.automation import DOMAIN as AUTOMATION_DOMAIN
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from homeassistant.util.yaml import parse_yaml

from .conftest import Exterior, StreamHub, locked, setup_integration

README = Path(__file__).parents[2] / "README.md"
OPEN = Exterior.OpenStatus.OPEN_STATUS_OPEN


async def test_window_left_open(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_api: StreamHub,
    mock_config_entry: MockConfigEntry,
) -> None:
    """One message after five minutes, also with two windows open."""
    await setup_integration(hass, mock_config_entry)
    mock_api.push(DataSource.EXTERIOR, locked())
    await hass.async_block_till_done()
    (example,) = re.findall(
        r"^```yaml\n(.*?)^```", README.read_text(encoding="utf-8"), re.MULTILINE | re.DOTALL
    )
    assert await async_setup_component(
        hass, AUTOMATION_DOMAIN, {AUTOMATION_DOMAIN: [parse_yaml(example)]}
    )
    messages = async_mock_service(hass, "notify", "send_message")

    mock_api.push(
        DataSource.EXTERIOR, locked(front_left_window=OPEN, rear_right_window=OPEN)
    )
    await hass.async_block_till_done()
    for minutes, expected in ((4, 0), (2, 1)):
        freezer.tick(minutes * 60)
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
        assert len(messages) == expected
    assert messages[0].data["entity_id"] == ["notify.my_phone"]
