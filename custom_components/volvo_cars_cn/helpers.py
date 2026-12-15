"""Small helpers shared by the config flow and the integration setup."""

from __future__ import annotations

import hashlib
import uuid

from homeassistant.core import HomeAssistant
from homeassistant.helpers import instance_id

from .const import DOMAIN


async def async_get_device_id(hass: HomeAssistant) -> str:
    """Return the device ID this installation sends to the account API.

    The official app sends a stable device ID, a lower-case UUID, with every
    request. Derive one from the Home Assistant instance ID, hashed so the
    instance ID itself never leaves Home Assistant.
    """
    raw = f"{DOMAIN}:{await instance_id.async_get(hass)}"
    return str(uuid.UUID(hex=hashlib.sha256(raw.encode()).hexdigest()[:32], version=4))
