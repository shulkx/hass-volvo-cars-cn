"""Doors, windows, hood, tailgate and sunroof; theft alarm; use; charger; warnings."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import (
    DOMAIN as BINARY_SENSOR_DOMAIN,
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import VolvoConfigEntry
from .api.capabilities import Capability
from .api.proto import availability_pb2, battery_pb2, exterior_pb2, health_pb2
from .api.services import DataSource
from .entity import VolvoEntity, VolvoEntityDescription, async_add_vehicle_entities

PARALLEL_UPDATES = 0

Exterior = exterior_pb2.Exterior
OpenStatus = Exterior.OpenStatus
AlarmStatus = Exterior.AlarmStatus
Battery = battery_pb2.Battery
ConnectionStatus = Battery.ChargerConnectionStatus
Availability = availability_pb2.Availability
AvailabilityStatus = Availability.AvailabilityStatus
Reason = Availability.UnavailableReason
Health = health_pb2.Health
LightWarning = Health.ExteriorLightWarning

# Whether someone uses the car, by the reason it gives for being unavailable.
# It installs updates and saves power only while parked. The other reasons (no
# connection, tracked as stolen, service mode) say nothing about it.
IN_USE_BY_REASON = {
    Reason.UNAVAILABLE_REASON_CAR_IN_USE: True,
    Reason.UNAVAILABLE_REASON_POWER_SAVING_MODE: False,
    Reason.UNAVAILABLE_REASON_OTA_INSTALLATION_IN_PROGRESS: False,
}

# In every warning enum of the health state, 0 is "not reported" and 1 is
# "no warning"; the others say what is wrong.
WARNING_NOT_REPORTED = 0
WARNING_NONE = 1

EXTERIOR_LIGHT_WARNINGS = tuple(
    field.name
    for field in Health.DESCRIPTOR.fields
    if field.enum_type is LightWarning.DESCRIPTOR
)


def _is_open(status: int) -> bool | None:
    """Open or ajar counts as open; unreported is unknown."""
    if status in (OpenStatus.OPEN_STATUS_OPEN, OpenStatus.OPEN_STATUS_AJAR):
        return True
    if status == OpenStatus.OPEN_STATUS_CLOSED:
        return False
    return None


def _alarm_triggered(exterior: Exterior) -> bool | None:
    if exterior.alarm == AlarmStatus.ALARM_STATUS_UNSPECIFIED:
        return None
    return exterior.alarm == AlarmStatus.ALARM_STATUS_TRIGGERED


def _in_use(availability: Availability) -> bool | None:
    """Whether someone uses the car; a remote start does not count."""
    if availability.availability_status == AvailabilityStatus.AVAILABILITY_STATUS_AVAILABLE:
        return False
    if availability.availability_status == AvailabilityStatus.AVAILABILITY_STATUS_UNAVAILABLE:
        return IN_USE_BY_REASON.get(availability.unavailable_reason)
    return None


def _is_warning(status: int) -> bool | None:
    if status == WARNING_NOT_REPORTED:
        return None
    return status != WARNING_NONE


def _light_warning(health: Health) -> bool | None:
    """On if any exterior light failed; unknown if the car reports no light."""
    warnings = [_is_warning(getattr(health, name)) for name in EXTERIOR_LIGHT_WARNINGS]
    if any(warnings):
        return True
    return False if False in warnings else None


@dataclass(frozen=True, kw_only=True)
class VolvoBinarySensorEntityDescription(
    VolvoEntityDescription, BinarySensorEntityDescription
):
    """Describes a Volvo binary sensor."""

    value_fn: Callable[[Any], bool | None]
    source: DataSource | None = DataSource.EXTERIOR


def _opening(
    key: str,
    device_class: BinarySensorDeviceClass,
    reported_fn: Callable[[Any], bool] | None = None,
) -> VolvoBinarySensorEntityDescription:
    return VolvoBinarySensorEntityDescription(
        key=key,
        translation_key=key,
        device_class=device_class,
        reported_fn=reported_fn,
        value_fn=lambda exterior: _is_open(getattr(exterior, key)),
    )


def _warning(
    key: str, value_fn: Callable[[Health], bool | None]
) -> VolvoBinarySensorEntityDescription:
    """Describe a warning of the health state, added once the car reports it."""
    return VolvoBinarySensorEntityDescription(
        key=key,
        translation_key=key,
        source=DataSource.HEALTH,
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_category=EntityCategory.DIAGNOSTIC,
        reported_fn=lambda health: value_fn(health) is not None,
        value_fn=value_fn,
    )


def _single_warning(key: str) -> VolvoBinarySensorEntityDescription:
    return _warning(key, lambda health: _is_warning(getattr(health, key)))


def _charger_connected(battery: Battery) -> bool | None:
    """Unknown while the connection has a fault; the charging status shows that."""
    if battery.charger_connection_status == ConnectionStatus.CHARGER_CONNECTION_STATUS_CONNECTED:
        return True
    if (
        battery.charger_connection_status
        == ConnectionStatus.CHARGER_CONNECTION_STATUS_DISCONNECTED
    ):
        return False
    return None


BINARY_SENSORS: tuple[VolvoBinarySensorEntityDescription, ...] = (
    _opening("front_left_door", BinarySensorDeviceClass.DOOR),
    _opening("front_right_door", BinarySensorDeviceClass.DOOR),
    _opening("rear_left_door", BinarySensorDeviceClass.DOOR),
    _opening("rear_right_door", BinarySensorDeviceClass.DOOR),
    _opening("front_left_window", BinarySensorDeviceClass.WINDOW),
    _opening("front_right_window", BinarySensorDeviceClass.WINDOW),
    _opening("rear_left_window", BinarySensorDeviceClass.WINDOW),
    _opening("rear_right_window", BinarySensorDeviceClass.WINDOW),
    _opening("hood", BinarySensorDeviceClass.OPENING),
    _opening("tailgate", BinarySensorDeviceClass.OPENING),
    _opening(
        "sunroof",
        BinarySensorDeviceClass.WINDOW,
        reported_fn=lambda exterior: exterior.sunroof != OpenStatus.OPEN_STATUS_UNSPECIFIED,
    ),
    VolvoBinarySensorEntityDescription(
        key="alarm",
        translation_key="alarm",
        device_class=BinarySensorDeviceClass.SAFETY,
        reported_fn=lambda exterior: _alarm_triggered(exterior) is not None,
        value_fn=_alarm_triggered,
    ),
    VolvoBinarySensorEntityDescription(
        key="in_use",
        translation_key="in_use",
        source=DataSource.AVAILABILITY,
        device_class=BinarySensorDeviceClass.RUNNING,
        value_fn=_in_use,
    ),
    VolvoBinarySensorEntityDescription(
        key="charger",
        translation_key="charger",
        source=DataSource.BATTERY,
        capabilities=(Capability.TRACTION_BATTERY,),
        device_class=BinarySensorDeviceClass.PLUG,
        reported_fn=lambda battery: _charger_connected(battery) is not None,
        value_fn=_charger_connected,
    ),
    _single_warning("brake_fluid_level_warning"),
    _single_warning("engine_coolant_level_warning"),
    _single_warning("oil_level_warning"),
    _single_warning("washer_fluid_level_warning"),
    _single_warning("front_left_tyre_pressure_warning"),
    _single_warning("front_right_tyre_pressure_warning"),
    _single_warning("rear_left_tyre_pressure_warning"),
    _single_warning("rear_right_tyre_pressure_warning"),
    _single_warning("low_voltage_battery_warning"),
    _warning("exterior_light_warning", _light_warning),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VolvoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up binary sensors for each car."""
    async_add_vehicle_entities(
        hass,
        entry,
        async_add_entities,
        BINARY_SENSOR_DOMAIN,
        BINARY_SENSORS,
        VolvoBinarySensor,
    )


class VolvoBinarySensor(VolvoEntity, BinarySensorEntity):
    """Something that is open, triggered, in use, plugged in or needs attention."""

    entity_description: VolvoBinarySensorEntityDescription

    @property
    def is_on(self) -> bool | None:
        """Open, triggered, in use, plugged in or a warning."""
        return self.entity_description.value_fn(self.state_message)
