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
    Platform.COVER,
    Platform.DEVICE_TRACKER,
    Platform.LOCK,
    Platform.NUMBER,
    Platform.SENSOR,
    Platform.SWITCH,
]

# How long a lock or switch shows the requested state after a successful
# command while waiting for the state push to confirm it, like the official
# app's transition timeout.
CONFIRM_TIMEOUT: Final = 120

# How often to look whether cars were added to the account or removed from it.
VEHICLE_LIST_INTERVAL: Final = timedelta(hours=6)

# How long the entities keep the last state while their stream cannot be
# reopened, in seconds. Covers a restarting router, but not a real outage.
DISCONNECT_GRACE: Final = 300

# How long the engine runs after a remote start unless the user changes it, as
# in the official app.
DEFAULT_ENGINE_RUNTIME_MINUTES: Final = 8

# How long to wait, in seconds, after a command that starts the engine or the
# climate control for the car to report why it did not start. Reports normally
# follow within a second.
START_REPORT_TIMEOUT: Final = 5

# Longest ready-to-unlock window the integration accepts from the server
# (the car gives two minutes), in case the deadline it sends is off.
READY_TO_UNLOCK_MAX: Final = timedelta(minutes=5)

# The driving journal has no stream. It is read every hour, and a while after
# the odometer changed: the car reports its state when the engine stops, and
# the server then still has to add the trip.
TRIP_UPDATE_INTERVAL: Final = timedelta(hours=1)
TRIP_REFRESH_DELAY: Final = timedelta(minutes=2)
