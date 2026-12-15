"""Constants for the Volvo Cars CN integration."""

from datetime import timedelta
from typing import Final

from homeassistant.const import Platform

DOMAIN: Final = "volvo_cars_cn"
MANUFACTURER: Final = "Volvo"

# Config entry data.
CONF_PHONE: Final = "phone"
CONF_TOKENS: Final = "tokens"
# Device names the user chose in the config flow, by VIN (only for cars whose
# default names clashed).
CONF_VEHICLE_NAMES: Final = "vehicle_names"

PLATFORMS: Final = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.LOCK,
    Platform.SENSOR,
    Platform.SWITCH,
]

# How long a lock or switch shows the requested state after a successful
# command while waiting for the state push to confirm it, like the official
# app's transition timeout.
CONFIRM_TIMEOUT: Final = 120

# Longest ready-to-unlock window the integration accepts from the server
# (the car gives two minutes), in case the deadline it sends is off.
READY_TO_UNLOCK_MAX: Final = timedelta(minutes=5)
