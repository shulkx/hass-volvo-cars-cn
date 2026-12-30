"""Values the car reports, its last trip, and the ready-to-unlock deadline."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
import math
from typing import Any

from homeassistant.components.sensor import (
    DOMAIN as SENSOR_DOMAIN,
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfEnergyDistance,
    UnitOfLength,
    UnitOfPower,
    UnitOfPressure,
    UnitOfSpeed,
    UnitOfTime,
    UnitOfVolume,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import StateType
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import VolvoConfigEntry
from .api.capabilities import Capability
from .api.errors import (
    ENGINE_START_ERROR_KEYS,
    PARKING_CLIMATE_ERROR_KEYS,
    engine_start_error_key,
    parking_climate_error_key,
)
from .api.proto import (
    availability_pb2,
    battery_pb2,
    engine_remote_start_pb2,
    fuel_pb2,
    health_pb2,
    parking_climatization_pb2,
    pre_cleaning_pb2,
    timestamp_pb2,
)
from .api.services import DataSource
from .api.trips import Trip
from .coordinator import VolvoTripCoordinator, VolvoVehicleCoordinator
from .entity import (
    VolvoEntity,
    VolvoEntityDescription,
    async_add_vehicle_entities,
    vehicle_device_info,
    vehicle_unique_id,
)

PARALLEL_UPDATES = 0

PreCleaning = pre_cleaning_pb2.PreCleaning
RunningStatus = PreCleaning.RunningStatus
ErrorType = PreCleaning.ErrorType

PRE_CLEANING_STATES = ["running", "starting", "off", "interrupted", "error"]

EngineRemoteStart = engine_remote_start_pb2.EngineRemoteStart
EngineStatus = EngineRemoteStart.RunningStatus

ENGINE_ACTIVE_STATES = {
    EngineStatus.RUNNING_STATUS_RUNNING: "running",
    EngineStatus.RUNNING_STATUS_STARTING: "starting",
    EngineStatus.RUNNING_STATUS_STOPPING: "stopping",
}

ParkingClimatization = parking_climatization_pb2.ParkingClimatization
ClimateStatus = ParkingClimatization.RunningStatus

CLIMATE_ACTIVE_STATES = {
    ClimateStatus.RUNNING_STATUS_ON: "running",
    ClimateStatus.RUNNING_STATUS_PENDING: "starting",
}

Battery = battery_pb2.Battery
ChargingStatus = Battery.ChargingStatus
ConnectionStatus = Battery.ChargerConnectionStatus

# While the charger is connected. The official app does not tell the two states
# of smart charging apart from an unknown one.
CHARGING_STATES = {
    ChargingStatus.CHARGING_STATUS_CHARGING: "charging",
    ChargingStatus.CHARGING_STATUS_SMART_CHARGING: "smart_charging",
    ChargingStatus.CHARGING_STATUS_SMART_CHARGING_PAUSED: "smart_charging_paused",
    ChargingStatus.CHARGING_STATUS_SCHEDULED: "scheduled",
    ChargingStatus.CHARGING_STATUS_IDLE: "plugged_in",
    ChargingStatus.CHARGING_STATUS_DONE: "done",
    ChargingStatus.CHARGING_STATUS_DISCHARGING: "discharging",
    ChargingStatus.CHARGING_STATUS_ERROR: "interrupted",
}

Availability = availability_pb2.Availability
Reason = Availability.UnavailableReason
UsageMode = Availability.UsageMode

# Why the car cannot be reached. Without a reason it is just offline.
UNAVAILABLE_REASONS = {
    Reason.UNAVAILABLE_REASON_POWER_SAVING_MODE: "power_saving",
    Reason.UNAVAILABLE_REASON_CAR_IN_USE: "in_use",
    Reason.UNAVAILABLE_REASON_OTA_INSTALLATION_IN_PROGRESS: "updating",
    Reason.UNAVAILABLE_REASON_STOLEN_VEHICLE_TRACKING_IN_PROGRESS: "stolen_vehicle_tracking",
    Reason.UNAVAILABLE_REASON_SERVICE_MODE_ACTIVE: "service_mode",
}
CONNECTION_STATES = ["online", "offline", *UNAVAILABLE_REASONS.values()]

USAGE_MODES = {
    UsageMode.USAGE_MODE_ABANDONED: "abandoned",
    UsageMode.USAGE_MODE_INACTIVE: "inactive",
    UsageMode.USAGE_MODE_CONVENIENCE: "convenience",
    UsageMode.USAGE_MODE_ACTIVE: "active",
    UsageMode.USAGE_MODE_DRIVING: "driving",
    UsageMode.USAGE_MODE_ENGINE_ON: "engine_on",
    UsageMode.USAGE_MODE_ENGINE_OFF: "engine_off",
}

Health = health_pb2.Health
ServiceWarning = Health.ServiceWarning

# Service can be due by date, engine hours or distance; the state only says how
# urgent it is.
SERVICE_STATES = {
    ServiceWarning.SERVICE_WARNING_NO_WARNING: "ok",
    ServiceWarning.SERVICE_WARNING_REGULAR_MAINTENANCE_ALMOST_TIME_FOR_SERVICE: "due_soon",
    ServiceWarning.SERVICE_WARNING_ENGINE_HOURS_ALMOST_TIME_FOR_SERVICE: "due_soon",
    ServiceWarning.SERVICE_WARNING_DISTANCE_DRIVEN_ALMOST_TIME_FOR_SERVICE: "due_soon",
    ServiceWarning.SERVICE_WARNING_REGULAR_MAINTENANCE_TIME_FOR_SERVICE: "due",
    ServiceWarning.SERVICE_WARNING_ENGINE_HOURS_TIME_FOR_SERVICE: "due",
    ServiceWarning.SERVICE_WARNING_DISTANCE_DRIVEN_TIME_FOR_SERVICE: "due",
    ServiceWarning.SERVICE_WARNING_REGULAR_MAINTENANCE_OVERDUE_FOR_SERVICE: "overdue",
    ServiceWarning.SERVICE_WARNING_ENGINE_HOURS_OVERDUE_FOR_SERVICE: "overdue",
    ServiceWarning.SERVICE_WARNING_DISTANCE_DRIVEN_OVERDUE_FOR_SERVICE: "overdue",
}

LITERS_PER_100_KM = "L/100 km"


@dataclass(frozen=True, kw_only=True)
class VolvoSensorEntityDescription(VolvoEntityDescription, SensorEntityDescription):
    """Describes a Volvo sensor.

    ``value_fn`` gets the latest state message of ``source``.
    """

    value_fn: Callable[[Any], StateType | datetime]


def _ending_at(state: Any) -> datetime | None:
    """The end the car expects for a function that runs for a set time."""
    return _to_datetime(state.ending_at) if state.HasField("ending_at") else None


def end_time_description(
    key: str,
    source: DataSource,
    is_active: Callable[[Any], bool],
    capabilities: tuple[Capability, ...] = (),
    *,
    end_fn: Callable[[Any], datetime | None] = _ending_at,
    reported_fn: Callable[[Any], bool] | None = None,
) -> VolvoSensorEntityDescription:
    """Describe the end time sensor of a function that runs for a set time.

    The state of such a function (air purification, engine remote start,
    remote climate) has an ``ending_at`` field; ``end_fn`` reads the end if
    there is more to it. The sensor shows it while ``is_active`` says the
    function runs, and is unknown otherwise, so it never shows the end of an
    earlier run. Each function gets its own sensor, named after the function
    by its translation key.
    """
    return VolvoSensorEntityDescription(
        key=f"{key}_end_time",
        translation_key=f"{key}_end_time",
        source=source,
        capabilities=capabilities,
        reported_fn=reported_fn,
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda state: end_fn(state) if is_active(state) else None,
    )


def _to_datetime(timestamp: timestamp_pb2.Timestamp) -> datetime:
    """A car time, to the second."""
    return datetime.fromtimestamp(timestamp.seconds, UTC)


def _pre_cleaning_status(state: PreCleaning) -> str:
    """Running, starting, off, interrupted or error.

    A run that the car ended early stays "interrupted" until the car reports
    the next run, so it shows in the history and can trigger automations. (The
    official app shows it only for 30 seconds.) A run stopped by command ends
    without an error and is "off". Empty state means it never ran: "off".
    """
    if state.running_status == RunningStatus.RUNNING_STATUS_ON:
        return "running"
    if state.running_status == RunningStatus.RUNNING_STATUS_PENDING:
        return "starting"
    if state.error == ErrorType.ERROR_TYPE_INTERRUPTED:
        return "interrupted"
    if state.error == ErrorType.ERROR_TYPE_GENERIC_ERROR:
        return "error"
    return "off"


def _pre_cleaning_active(state: PreCleaning) -> bool:
    return state.running_status in (
        RunningStatus.RUNNING_STATUS_ON,
        RunningStatus.RUNNING_STATUS_PENDING,
    )


def _engine_remote_start_status(state: EngineRemoteStart) -> str:
    """Running, starting, stopping, off, or why the last start failed.

    Like an interrupted air purification, a failure stays until the car
    reports the next start. (The official app shows it for five minutes.)
    """
    if (active := ENGINE_ACTIVE_STATES.get(state.running_status)) is not None:
        return active
    return engine_start_error_key(state.error) or "off"


def _parking_climate_status(state: ParkingClimatization) -> str:
    """Running, starting, off, or why it did not start or stopped early.

    The reason stays until the car reports the next start, like the one of a
    failed remote start.
    """
    if (active := CLIMATE_ACTIVE_STATES.get(state.running_status)) is not None:
        return active
    return parking_climate_error_key(state.errors) or "off"


def _parking_climate_end(state: ParkingClimatization) -> datetime | None:
    """The end of the run, or the time it was reported plus the minutes left.

    The official app only uses the minutes left. A car without a time limit
    reports neither.
    """
    if (end := _ending_at(state)) is not None:
        return end
    if state.runtime_left_minutes <= 0 or not state.HasField("timestamp"):
        return None
    return _to_datetime(state.timestamp) + timedelta(minutes=state.runtime_left_minutes)


def _charging_status(battery: Battery) -> str | None:
    """What the battery does, or that no charger is connected, as in the app."""
    match battery.charger_connection_status:
        case ConnectionStatus.CHARGER_CONNECTION_STATUS_CONNECTED:
            return CHARGING_STATES.get(battery.charging_status)
        case ConnectionStatus.CHARGER_CONNECTION_STATUS_DISCONNECTED:
            return "not_plugged_in"
        case ConnectionStatus.CHARGER_CONNECTION_STATUS_FAULT:
            return "interrupted"
    return None


def _charging_end(battery: Battery) -> datetime | None:
    """When charging is expected to be done; only while the car charges.

    The app adds the minutes left to the current time. Here they count from the
    car's report, so the end does not move until the car reports again.
    """
    minutes = battery.estimated_charging_time_to_full_minutes
    if (
        _charging_status(battery) != "charging"
        or not minutes
        or not battery.HasField("timestamp")
    ):
        return None
    return _to_datetime(battery.timestamp) + timedelta(minutes=minutes)


def _connection_state(availability: Availability) -> str | None:
    status = availability.availability_status
    if status == Availability.AvailabilityStatus.AVAILABILITY_STATUS_AVAILABLE:
        return "online"
    if status == Availability.AvailabilityStatus.AVAILABILITY_STATUS_UNAVAILABLE:
        return UNAVAILABLE_REASONS.get(availability.unavailable_reason, "offline")
    return None


def _number(
    key: str, source: DataSource, field: str | None = None, **kwargs: Any
) -> VolvoSensorEntityDescription:
    """Describe a number the car reports.

    A missing number and 0 look the same on the wire, and the car sometimes
    leaves numbers out of a report. So 0 is unknown: none of these is 0 for
    long, and statistics would take it for a reset or a real value. Some
    numbers are sent in single precision; rounding hides the digits that adds.
    """
    name = field or key
    return VolvoSensorEntityDescription(
        key=key,
        translation_key=key,
        source=source,
        value_fn=lambda state: round(getattr(state, name), 2) or None,
        **kwargs,
    )


def _reported(field: str) -> Callable[[Any], bool]:
    """For numbers only some cars report: true once the number is not 0."""
    return lambda state: bool(getattr(state, field))


def _battery_number(
    key: str,
    field: str,
    *capabilities: Capability,
    minimum: float = -math.inf,
    **kwargs: Any,
) -> VolvoSensorEntityDescription:
    """Describe a number of the traction battery.

    Unlike other sources, it tells a missing value from 0. So 0 counts, as in
    the official app: a plug-in hybrid can have no electric range for days.
    """
    return VolvoSensorEntityDescription(
        key=key,
        translation_key=key,
        source=DataSource.BATTERY,
        capabilities=(Capability.TRACTION_BATTERY, *capabilities),
        value_fn=lambda battery: (
            round(value, 2)
            if battery.HasField(field) and (value := getattr(battery, field)) >= minimum
            else None
        ),
        state_class=SensorStateClass.MEASUREMENT,
        **kwargs,
    )


def _reported_field(field: str) -> Callable[[Any], bool]:
    """For values of the traction battery that only some cars report."""
    return lambda battery: bool(battery.HasField(field))


def _electric_consumption(
    key: str, field: str, capability: Capability
) -> VolvoSensorEntityDescription:
    return _battery_number(
        key,
        field,
        capability,
        # The official app shows no negative consumption either
        minimum=0,
        device_class=SensorDeviceClass.ENERGY_DISTANCE,
        native_unit_of_measurement=UnitOfEnergyDistance.KILO_WATT_HOUR_PER_100_KM,
        suggested_display_precision=1,
    )


def _until_service(field: str) -> Callable[[Any], StateType]:
    """Time or distance left until service; 0 only counts once service is due."""

    def value(health: Health) -> StateType:
        left = getattr(health, field)
        due = SERVICE_STATES.get(health.service_warning) in ("due", "overdue")
        return left if left or due else None

    return value


def _tyre_pressure(wheel: str) -> VolvoSensorEntityDescription:
    key = f"{wheel}_tyre_pressure"
    return VolvoSensorEntityDescription(
        key=key,
        translation_key=key,
        source=DataSource.HEALTH,
        reported_fn=_reported(f"{key}_kpa"),
        # 0 is a missing value, not an empty tyre
        value_fn=lambda health: round(getattr(health, f"{key}_kpa"), 2) or None,
        device_class=SensorDeviceClass.PRESSURE,
        native_unit_of_measurement=UnitOfPressure.KPA,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
    )


SENSORS: tuple[VolvoSensorEntityDescription, ...] = (
    _number(
        "fuel_amount",
        DataSource.FUEL,
        "fuel_amount_liters",
        capabilities=(Capability.FUEL_TANK,),
        device_class=SensorDeviceClass.VOLUME_STORAGE,
        native_unit_of_measurement=UnitOfVolume.LITERS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
    ),
    VolvoSensorEntityDescription(
        key="distance_to_empty",
        translation_key="distance_to_empty",
        source=DataSource.FUEL,
        capabilities=(Capability.FUEL_TANK, Capability.FUEL_RANGE),
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        # The official app shows no range for 0 either
        value_fn=lambda fuel: fuel.distance_to_empty_km or None,
    ),
    _battery_number(
        "battery_level",
        "battery_charge_level_percentage",
        reported_fn=_reported_field("battery_charge_level_percentage"),
        device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=0,
    ),
    _battery_number(
        "electric_range",
        "estimated_distance_to_empty_km",
        Capability.ELECTRIC_RANGE,
        reported_fn=_reported_field("estimated_distance_to_empty_km"),
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        suggested_display_precision=0,
    ),
    VolvoSensorEntityDescription(
        key="charging_status",
        translation_key="charging_status",
        source=DataSource.BATTERY,
        capabilities=(Capability.TRACTION_BATTERY,),
        reported_fn=lambda battery: _charging_status(battery) is not None,
        device_class=SensorDeviceClass.ENUM,
        options=["not_plugged_in", *CHARGING_STATES.values()],
        value_fn=_charging_status,
    ),
    VolvoSensorEntityDescription(
        key="charging_end_time",
        translation_key="charging_end_time",
        source=DataSource.BATTERY,
        capabilities=(Capability.TRACTION_BATTERY,),
        reported_fn=_reported_field("estimated_charging_time_to_full_minutes"),
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=_charging_end,
    ),
    # The official app receives the power but does not show it
    _battery_number(
        "charging_power",
        "charging_power_watts",
        reported_fn=_reported_field("charging_power_watts"),
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        suggested_unit_of_measurement=UnitOfPower.KILO_WATT,
        suggested_display_precision=1,
    ),
    _electric_consumption(
        "average_electric_consumption",
        "average_energy_consumption_kwh_per_100_km",
        Capability.AVERAGE_ELECTRIC_CONSUMPTION,
    ),
    _electric_consumption(
        "average_electric_consumption_automatic",
        "average_energy_consumption_kwh_per_100_km_automatic",
        Capability.AVERAGE_ELECTRIC_CONSUMPTION_LAST_TRIP,
    ),
    _electric_consumption(
        "average_electric_consumption_since_charge",
        "average_energy_consumption_kwh_per_100_km_since_charge",
        Capability.AVERAGE_ELECTRIC_CONSUMPTION_SINCE_CHARGE,
    ),
    VolvoSensorEntityDescription(
        key="parking_climate_status",
        translation_key="parking_climate_status",
        source=DataSource.PARKING_CLIMATE,
        capabilities=(Capability.PARKING_CLIMATE,),
        device_class=SensorDeviceClass.ENUM,
        options=[
            *CLIMATE_ACTIVE_STATES.values(),
            "off",
            *PARKING_CLIMATE_ERROR_KEYS.values(),
            "other",
        ],
        value_fn=_parking_climate_status,
    ),
    end_time_description(
        "parking_climate",
        DataSource.PARKING_CLIMATE,
        lambda state: state.running_status == ClimateStatus.RUNNING_STATUS_ON,
        (Capability.PARKING_CLIMATE,),
        end_fn=_parking_climate_end,
        reported_fn=lambda state: _parking_climate_end(state) is not None,
    ),
    VolvoSensorEntityDescription(
        key="pre_cleaning_status",
        translation_key="pre_cleaning_status",
        source=DataSource.PRE_CLEANING,
        capabilities=(Capability.AIR_PURIFICATION,),
        device_class=SensorDeviceClass.ENUM,
        options=PRE_CLEANING_STATES,
        value_fn=_pre_cleaning_status,
    ),
    end_time_description(
        "pre_cleaning",
        DataSource.PRE_CLEANING,
        _pre_cleaning_active,
        (Capability.AIR_PURIFICATION,),
    ),
    VolvoSensorEntityDescription(
        key="engine_remote_start_status",
        translation_key="engine_remote_start_status",
        source=DataSource.ENGINE_REMOTE_START,
        capabilities=(Capability.ENGINE_REMOTE_START,),
        device_class=SensorDeviceClass.ENUM,
        options=[*ENGINE_ACTIVE_STATES.values(), "off", *ENGINE_START_ERROR_KEYS.values()],
        value_fn=_engine_remote_start_status,
    ),
    end_time_description(
        "engine_remote_start",
        DataSource.ENGINE_REMOTE_START,
        lambda state: state.running_status == EngineStatus.RUNNING_STATUS_RUNNING,
        (Capability.ENGINE_REMOTE_START,),
    ),
    _number(
        "average_fuel_consumption",
        DataSource.FUEL,
        "average_fuel_consumption_liters_per_100_km",
        capabilities=(Capability.FUEL_TANK, Capability.AVERAGE_FUEL_CONSUMPTION),
        native_unit_of_measurement=LITERS_PER_100_KM,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
    ),
    _number(
        "average_fuel_consumption_automatic",
        DataSource.FUEL,
        "average_fuel_consumption_liters_per_100_km_automatic",
        capabilities=(Capability.FUEL_TANK,),
        reported_fn=_reported("average_fuel_consumption_liters_per_100_km_automatic"),
        native_unit_of_measurement=LITERS_PER_100_KM,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
    ),
    VolvoSensorEntityDescription(
        key="odometer",
        translation_key="odometer",
        source=DataSource.ODOMETER,
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=0,
        # A 0 would count as a reset in the statistics
        value_fn=lambda odometer: (odometer.odometer_meters / 1000) or None,
    ),
    _number(
        "trip_meter_manual",
        DataSource.ODOMETER,
        "trip_meter_manual_km",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=1,
    ),
    _number(
        "trip_meter_automatic",
        DataSource.ODOMETER,
        "trip_meter_automatic_km",
        reported_fn=_reported("trip_meter_automatic_km"),
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=1,
    ),
    _number(
        "average_speed",
        DataSource.ODOMETER,
        "average_speed_km_per_hour",
        capabilities=(Capability.AVERAGE_SPEED,),
        device_class=SensorDeviceClass.SPEED,
        native_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
    ),
    _number(
        "average_speed_automatic",
        DataSource.ODOMETER,
        "average_speed_km_per_hour_automatic",
        reported_fn=_reported("average_speed_km_per_hour_automatic"),
        device_class=SensorDeviceClass.SPEED,
        native_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
    ),
    VolvoSensorEntityDescription(
        key="connection",
        translation_key="connection",
        source=DataSource.AVAILABILITY,
        device_class=SensorDeviceClass.ENUM,
        entity_category=EntityCategory.DIAGNOSTIC,
        options=CONNECTION_STATES,
        value_fn=_connection_state,
    ),
    VolvoSensorEntityDescription(
        key="last_report",
        translation_key="last_report",
        # The lock, doors, fuel, odometer, service and connection come in one
        # report. The other states have times of their own, which say nothing
        # about the age of these.
        source=DataSource.EXTERIOR,
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda exterior: (
            _to_datetime(exterior.timestamp) if exterior.HasField("timestamp") else None
        ),
    ),
    VolvoSensorEntityDescription(
        key="usage_mode",
        translation_key="usage_mode",
        source=DataSource.AVAILABILITY,
        device_class=SensorDeviceClass.ENUM,
        options=list(USAGE_MODES.values()),
        value_fn=lambda availability: USAGE_MODES.get(availability.usage_mode),
    ),
    VolvoSensorEntityDescription(
        key="service_status",
        translation_key="service_status",
        source=DataSource.HEALTH,
        device_class=SensorDeviceClass.ENUM,
        entity_category=EntityCategory.DIAGNOSTIC,
        options=list(dict.fromkeys(SERVICE_STATES.values())),
        value_fn=lambda health: SERVICE_STATES.get(health.service_warning),
    ),
    VolvoSensorEntityDescription(
        key="days_to_service",
        translation_key="days_to_service",
        source=DataSource.HEALTH,
        value_fn=_until_service("days_to_service"),
        device_class=SensorDeviceClass.DURATION,
        entity_category=EntityCategory.DIAGNOSTIC,
        native_unit_of_measurement=UnitOfTime.DAYS,
    ),
    VolvoSensorEntityDescription(
        key="distance_to_service",
        translation_key="distance_to_service",
        source=DataSource.HEALTH,
        value_fn=_until_service("distance_to_service_km"),
        device_class=SensorDeviceClass.DISTANCE,
        entity_category=EntityCategory.DIAGNOSTIC,
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        suggested_display_precision=0,
    ),
    VolvoSensorEntityDescription(
        key="engine_hours_to_service",
        translation_key="engine_hours_to_service",
        source=DataSource.HEALTH,
        value_fn=_until_service("engine_hours_to_service"),
        device_class=SensorDeviceClass.DURATION,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        native_unit_of_measurement=UnitOfTime.HOURS,
    ),
    _tyre_pressure("front_left"),
    _tyre_pressure("front_right"),
    _tyre_pressure("rear_left"),
    _tyre_pressure("rear_right"),
)


@dataclass(frozen=True, kw_only=True)
class VolvoTripSensorEntityDescription(VolvoEntityDescription, SensorEntityDescription):
    """Describes a value of the last trip in the driving journal."""

    capabilities: tuple[Capability, ...] = (Capability.DRIVING_JOURNAL,)
    value_fn: Callable[[Trip], StateType | datetime]


TRIP_SENSORS: tuple[VolvoTripSensorEntityDescription, ...] = (
    VolvoTripSensorEntityDescription(
        key="last_trip_distance",
        translation_key="last_trip_distance",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        suggested_display_precision=1,
        value_fn=lambda trip: trip.distance_meters / 1000,
    ),
    VolvoTripSensorEntityDescription(
        key="last_trip_duration",
        translation_key="last_trip_duration",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        suggested_display_precision=0,
        value_fn=lambda trip: round(trip.duration.total_seconds() / 60, 1),
    ),
    VolvoTripSensorEntityDescription(
        key="last_trip_end_time",
        translation_key="last_trip_end_time",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda trip: trip.ended_at,
    ),
    VolvoTripSensorEntityDescription(
        key="last_trip_fuel_consumption",
        translation_key="last_trip_fuel_consumption",
        capabilities=(Capability.DRIVING_JOURNAL, Capability.TRIP_FUEL_CONSUMPTION),
        device_class=SensorDeviceClass.VOLUME,
        native_unit_of_measurement=UnitOfVolume.LITERS,
        suggested_display_precision=2,
        value_fn=lambda trip: round(trip.fuel_consumption_liters, 2),
    ),
    VolvoTripSensorEntityDescription(
        key="last_trip_average_fuel_consumption",
        translation_key="last_trip_average_fuel_consumption",
        capabilities=(Capability.DRIVING_JOURNAL, Capability.TRIP_FUEL_CONSUMPTION),
        native_unit_of_measurement=LITERS_PER_100_KM,
        suggested_display_precision=1,
        value_fn=lambda trip: (
            None if (average := trip.average_fuel_consumption) is None else round(average, 1)
        ),
    ),
)


@dataclass(frozen=True, kw_only=True)
class VolvoFuelLevelSensorEntityDescription(VolvoEntityDescription, SensorEntityDescription):
    """Describes the fuel level sensor; it also needs the size of the tank."""


FUEL_LEVEL_DESCRIPTION = VolvoFuelLevelSensorEntityDescription(
    key="fuel_level",
    translation_key="fuel_level",
    source=DataSource.FUEL,
    capabilities=(Capability.FUEL_TANK, Capability.FUEL_TANK_VOLUME),
    native_unit_of_measurement=PERCENTAGE,
    state_class=SensorStateClass.MEASUREMENT,
    suggested_display_precision=0,
)


@dataclass(frozen=True, kw_only=True)
class VolvoReadyToUnlockSensorEntityDescription(
    VolvoEntityDescription, SensorEntityDescription
):
    """Describes the unlock deadline sensor; its value is in the coordinator."""


READY_TO_UNLOCK_DESCRIPTION = VolvoReadyToUnlockSensorEntityDescription(
    key="ready_to_unlock_until",
    translation_key="ready_to_unlock_until",
    source=DataSource.EXTERIOR,
    not_with=Capability.DIRECT_UNLOCK,
    device_class=SensorDeviceClass.TIMESTAMP,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VolvoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up sensors for each car."""
    async_add_vehicle_entities(
        hass, entry, async_add_entities, SENSOR_DOMAIN, SENSORS, VolvoSensor
    )
    async_add_vehicle_entities(
        hass,
        entry,
        async_add_entities,
        SENSOR_DOMAIN,
        (FUEL_LEVEL_DESCRIPTION,),
        VolvoFuelLevelSensor,
    )
    async_add_vehicle_entities(
        hass,
        entry,
        async_add_entities,
        SENSOR_DOMAIN,
        (READY_TO_UNLOCK_DESCRIPTION,),
        VolvoReadyToUnlockSensor,
    )
    async_add_vehicle_entities(
        hass, entry, async_add_entities, SENSOR_DOMAIN, TRIP_SENSORS, VolvoTripSensor
    )


class VolvoSensor(VolvoEntity, SensorEntity):
    """A value from one of the car's states."""

    entity_description: VolvoSensorEntityDescription

    @property
    def native_value(self) -> StateType | datetime:
        """Current value, from the latest state of the sensor's source."""
        return self.entity_description.value_fn(self.state_message)


class VolvoFuelLevelSensor(VolvoEntity, SensorEntity):
    """How full the tank is.

    Like the fuel bar of the official app: the fuel amount the car reports,
    divided by the size of the tank in the capability table.
    """

    entity_description: VolvoFuelLevelSensorEntityDescription

    @property
    def native_value(self) -> float | None:
        """Percentage of the tank; unknown while one of the two is missing."""
        fuel = self.state_message
        assert isinstance(fuel, fuel_pb2.Fuel)
        volume = self.coordinator.capabilities.fuel_tank_liters
        # 0 is a missing value, as for the fuel amount
        if volume is None or not fuel.fuel_amount_liters:
            return None
        # A tank filled to the brim can hold more than its nominal size
        return round(min(fuel.fuel_amount_liters / volume, 1) * 100, 1)


class VolvoReadyToUnlockSensor(VolvoEntity, SensorEntity):
    """Until when pulling the tailgate handle unlocks the car.

    Set for the two minutes after a remote unlock that the car answered with
    "ready to unlock"; unknown otherwise.
    """

    entity_description: VolvoReadyToUnlockSensorEntityDescription

    @property
    def native_value(self) -> datetime | None:
        """The deadline of the current ready-to-unlock window."""
        return self.coordinator.ready_to_unlock_until


class VolvoTripSensor(CoordinatorEntity[VolvoTripCoordinator], SensorEntity):
    """A value of the last trip in the driving journal."""

    _attr_has_entity_name = True
    entity_description: VolvoTripSensorEntityDescription

    def __init__(
        self, vehicle: VolvoVehicleCoordinator, description: VolvoTripSensorEntityDescription
    ) -> None:
        """Initialize."""
        super().__init__(vehicle.trips)
        self.entity_description = description
        self._attr_unique_id = vehicle_unique_id(vehicle.vehicle, description)
        self._attr_device_info = vehicle_device_info(vehicle)

    @property
    def available(self) -> bool:
        """Available once the driving journal has been read."""
        return super().available and self.coordinator.has_read

    @property
    def native_value(self) -> StateType | datetime:
        """Value of the last trip; unknown while the journal is empty."""
        if (trip := self.coordinator.data) is None:
            return None
        return self.entity_description.value_fn(trip)
