"""Tests for the brand images that ship with the integration."""

from __future__ import annotations

from http import HTTPStatus
from pathlib import Path
import struct

import pytest
from pytest_homeassistant_custom_component.typing import ClientSessionGenerator

from custom_components.volvo_cars_cn.const import DOMAIN
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

BRAND = Path(__file__).parents[2] / "custom_components" / DOMAIN / "brand"


@pytest.mark.parametrize(("name", "size"), [("icon.png", 256), ("icon@2x.png", 512)])
def test_icon_size(name: str, size: int) -> None:
    """Home Assistant asks for square icons of these sizes."""
    header = (BRAND / name).read_bytes()[:24]
    assert header[:8] == b"\x89PNG\r\n\x1a\n"
    assert struct.unpack(">II", header[16:24]) == (size, size)


@pytest.mark.parametrize(
    ("asked", "served"),
    [("icon.png", "icon.png"), ("icon@2x.png", "icon@2x.png"), ("logo.png", "icon.png")],
)
async def test_home_assistant_serves_the_icon(
    hass: HomeAssistant, hass_client: ClientSessionGenerator, asked: str, served: str
) -> None:
    """The icon comes from the integration itself, also where a logo is asked for."""
    assert await async_setup_component(hass, "brands", {})
    client = await hass_client()

    response = await client.get(f"/api/brands/integration/{DOMAIN}/{asked}")

    assert response.status == HTTPStatus.OK
    assert await response.read() == (BRAND / served).read_bytes()
