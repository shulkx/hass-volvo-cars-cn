"""Test that the automation examples in the README work as they are."""

from __future__ import annotations

import asyncio
from pathlib import Path
import re
from unittest.mock import MagicMock

from freezegun.api import FrozenDateTimeFactory
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
    async_mock_service,
)

from custom_components.volvo_cars_cn.api.proto import availability_pb2
from custom_components.volvo_cars_cn.api.services import DataSource
from homeassistant.components.automation import DOMAIN as AUTOMATION_DOMAIN
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from homeassistant.util.yaml import parse_yaml

from .conftest import TEST_VIN, Exterior, StreamHub, locked, setup_integration

README = Path(__file__).parents[2] / "README.md"
OPEN = Exterior.OpenStatus.OPEN_STATUS_OPEN
UNLOCKED = Exterior.LockStatus.LOCK_STATUS_UNLOCKED

Availability = availability_pb2.Availability
AVAILABLE = Availability(availability_status="AVAILABILITY_STATUS_AVAILABLE")
IN_USE = Availability(
    availability_status="AVAILABILITY_STATUS_UNAVAILABLE",
    unavailable_reason="UNAVAILABLE_REASON_CAR_IN_USE",
)


async def set_up_example(hass: HomeAssistant, alias: str) -> None:
    """Set up the automation of the README with this name."""
    examples = [
        parse_yaml(text)
        for text in re.findall(
            r"^```yaml\n(.*?)^```",
            README.read_text(encoding="utf-8"),
            re.MULTILINE | re.DOTALL,
        )
    ]
    (example,) = [example for example in examples if example["alias"] == alias]
    assert await async_setup_component(
        hass, AUTOMATION_DOMAIN, {AUTOMATION_DOMAIN: [example]}
    )


async def go_on() -> None:
    """Let the automation run up to its next delay.

    async_block_till_done would wait for the end of the delay, which never
    comes while the time is frozen.
    """
    for _ in range(50):
        await asyncio.sleep(0)


async def pass_time(hass: HomeAssistant, freezer: FrozenDateTimeFactory, seconds: int) -> None:
    """Let time pass and the automation go on."""
    freezer.tick(seconds)
    async_fire_time_changed(hass)
    await go_on()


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
    await set_up_example(hass, "车窗没关提醒")
    messages = async_mock_service(hass, "notify", "send_message")

    mock_api.push(
        DataSource.EXTERIOR, locked(front_left_window=OPEN, rear_right_window=OPEN)
    )
    await hass.async_block_till_done()
    for minutes, expected in ((4, 0), (2, 1)):
        await pass_time(hass, freezer, minutes * 60)
        assert len(messages) == expected
    assert messages[0].data["entity_id"] == ["notify.my_phone"]


async def test_left_unlocked(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_api: StreamHub,
    mock_commands: MagicMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """The car is asked first: it does not report that it was locked by key."""
    await setup_integration(hass, mock_config_entry)

    async def report(state: Availability, **fields: int) -> None:
        mock_api.push(
            DataSource.AVAILABILITY,
            availability_pb2.GetAvailabilityResponse(vin=TEST_VIN, availability=state),
        )
        mock_api.push(DataSource.EXTERIOR, locked(**fields))
        await go_on()

    await report(AVAILABLE)
    await set_up_example(hass, "离车没锁提醒")
    messages = async_mock_service(hass, "notify", "send_message")
    refresh = mock_commands.async_update_status

    # Parked and locked by key: the answer to the refresh says so
    await report(IN_USE)
    await report(AVAILABLE, central_lock=UNLOCKED)
    await pass_time(hass, freezer, 4 * 60)
    refresh.assert_not_awaited()
    await pass_time(hass, freezer, 2 * 60)
    refresh.assert_awaited_once()
    await report(AVAILABLE)
    await pass_time(hass, freezer, 40)
    assert messages == []

    # Driven on within five minutes: not left yet
    await report(IN_USE)
    await report(AVAILABLE, central_lock=UNLOCKED)
    await pass_time(hass, freezer, 60)
    await report(IN_USE)
    await pass_time(hass, freezer, 10 * 60)
    refresh.assert_awaited_once()

    # Driven on after the refresh
    await report(AVAILABLE, central_lock=UNLOCKED)
    await pass_time(hass, freezer, 6 * 60)
    assert refresh.await_count == 2
    await report(IN_USE, central_lock=UNLOCKED)
    await pass_time(hass, freezer, 40)
    assert messages == []

    # Parked and really left unlocked
    await report(AVAILABLE, central_lock=UNLOCKED)
    await pass_time(hass, freezer, 6 * 60)
    assert refresh.await_count == 3
    await report(AVAILABLE, central_lock=UNLOCKED)
    assert messages == []
    await pass_time(hass, freezer, 40)
    assert len(messages) == 1
    assert messages[0].data["entity_id"] == ["notify.my_phone"]
