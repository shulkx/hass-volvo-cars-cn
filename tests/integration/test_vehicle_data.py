"""Tests for mileage, service, warnings, connection, location and the last trip."""

from __future__ import annotations

import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta
import logging
from unittest.mock import AsyncMock

from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_capture_events,
    async_fire_time_changed,
)

from custom_components.volvo_cars_cn.api.capabilities import (
    Capability,
    VehicleCapabilities,
)
from custom_components.volvo_cars_cn.api.coordinates import wgs84_to_gcj02
from custom_components.volvo_cars_cn.api.errors import AuthenticationError, ServiceError
from custom_components.volvo_cars_cn.api.proto import (
    availability_pb2,
    exterior_pb2,
    fuel_pb2,
    health_pb2,
    location_pb2,
    odometer_pb2,
)
from custom_components.volvo_cars_cn.api.services import DataSource
from custom_components.volvo_cars_cn.const import (
    TRIP_REFRESH_DELAY,
    TRIP_UPDATE_INTERVAL,
)
from homeassistant.components.sensor import ATTR_STATE_CLASS, SensorStateClass
from homeassistant.config_entries import SOURCE_REAUTH
from homeassistant.const import (
    ATTR_LATITUDE,
    ATTR_LONGITUDE,
    ATTR_UNIT_OF_MEASUREMENT,
    EVENT_STATE_CHANGED,
    STATE_HOME,
    STATE_NOT_HOME,
    STATE_OFF,
    STATE_ON,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .conftest import LAST_TRIP, TEST_VIN, StreamHub, fuel, locked, setup_integration

Availability = availability_pb2.Availability
Health = health_pb2.Health
AlarmStatus = exterior_pb2.Exterior.AlarmStatus

NAME = "volvo_xc60"
CAR = f"sensor.{NAME}"


def odometer(**fields: float) -> odometer_pb2.GetOdometerResponse:
    """An odometer state response."""
    return odometer_pb2.GetOdometerResponse(
        vin=TEST_VIN, odometer=odometer_pb2.Odometer(**fields)
    )


def health(**fields: float) -> health_pb2.GetHealthResponse:
    """A health state response."""
    return health_pb2.GetHealthResponse(vin=TEST_VIN, health=Health(**fields))


async def push(hass: HomeAssistant, hub: StreamHub, source: DataSource, message: object) -> None:
    """Push a message and let the entities update."""
    hub.push(source, message)  # type: ignore[arg-type]
    await hass.async_block_till_done()


async def test_odometer(
    hass: HomeAssistant, mock_api: StreamHub, mock_config_entry: MockConfigEntry
) -> None:
    """Mileage, trip meter and average speed; only what the car reports."""
    await setup_integration(hass, mock_config_entry)
    assert hass.states.get(f"{CAR}_odometer").state == STATE_UNAVAILABLE

    await push(hass, mock_api, DataSource.ODOMETER, odometer())
    assert hass.states.get(f"{CAR}_odometer").state == STATE_UNKNOWN
    assert hass.states.get(f"{CAR}_trip_meter_manual").state == STATE_UNKNOWN

    await push(
        hass,
        mock_api,
        DataSource.ODOMETER,
        odometer(
            # 120.6 is not exact in single precision
            odometer_meters=45_678_900, trip_meter_manual_km=120.6, average_speed_km_per_hour=33
        ),
    )
    total = hass.states.get(f"{CAR}_odometer")
    assert total.state == "45678.9"
    assert total.attributes[ATTR_UNIT_OF_MEASUREMENT] == "km"
    assert total.attributes[ATTR_STATE_CLASS] == SensorStateClass.TOTAL_INCREASING
    assert hass.states.get(f"{CAR}_trip_meter_manual").state == "120.6"
    assert hass.states.get(f"{CAR}_average_speed").state == "33"
    assert hass.states.get(f"{CAR}_trip_meter_automatic") is None

    await push(
        hass,
        mock_api,
        DataSource.ODOMETER,
        odometer(odometer_meters=45_678_900, trip_meter_automatic_km=3.5),
    )
    assert hass.states.get(f"{CAR}_trip_meter_automatic").state == "3.5"
    # Left out of this report. As 0 it would count as a reset, and the
    # statistics would add the whole distance once it is reported again.
    assert hass.states.get(f"{CAR}_trip_meter_manual").state == STATE_UNKNOWN
    assert hass.states.get(f"{CAR}_average_speed").state == STATE_UNKNOWN
    assert hass.states.get(f"{CAR}_odometer").state == "45678.9"


async def test_average_speed_without_decimals(
    hass: HomeAssistant,
    mock_api: StreamHub,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """The car reports whole numbers; Home Assistant would show two decimals."""
    await setup_integration(hass, mock_config_entry)
    await push(
        hass,
        mock_api,
        DataSource.ODOMETER,
        odometer(average_speed_km_per_hour=33, average_speed_km_per_hour_automatic=41),
    )
    for key in ("average_speed", "average_speed_automatic"):
        entry = entity_registry.async_get(f"{CAR}_{key}")
        assert entry.options["sensor"]["suggested_display_precision"] == 0


async def test_average_fuel_consumption(
    hass: HomeAssistant, mock_api: StreamHub, mock_config_entry: MockConfigEntry
) -> None:
    """The average of the trip meter."""
    await setup_integration(hass, mock_config_entry)
    await push(
        hass,
        mock_api,
        DataSource.FUEL,
        fuel_pb2.GetFuelResponse(
            vin=TEST_VIN,
            fuel=fuel_pb2.Fuel(average_fuel_consumption_liters_per_100_km=8.25),
        ),
    )
    state = hass.states.get(f"{CAR}_average_fuel_consumption")
    assert state.state == "8.25"
    assert state.attributes[ATTR_UNIT_OF_MEASUREMENT] == "L/100 km"


@pytest.mark.parametrize(
    ("status", "reason", "expected", "in_use"),
    [
        ("AVAILABLE", "UNSPECIFIED", "online", STATE_OFF),
        ("UNAVAILABLE", "UNSPECIFIED", "offline", STATE_UNKNOWN),
        ("UNAVAILABLE", "NO_INTERNET", "offline", STATE_UNKNOWN),
        ("UNAVAILABLE", "POWER_SAVING_MODE", "power_saving", STATE_OFF),
        ("UNAVAILABLE", "CAR_IN_USE", "in_use", STATE_ON),
        ("UNAVAILABLE", "OTA_INSTALLATION_IN_PROGRESS", "updating", STATE_OFF),
        (
            "UNAVAILABLE",
            "STOLEN_VEHICLE_TRACKING_IN_PROGRESS",
            "stolen_vehicle_tracking",
            STATE_UNKNOWN,
        ),
        ("UNAVAILABLE", "SERVICE_MODE_ACTIVE", "service_mode", STATE_UNKNOWN),
        ("UNSPECIFIED", "UNSPECIFIED", STATE_UNKNOWN, STATE_UNKNOWN),
    ],
)
async def test_connection(
    hass: HomeAssistant,
    mock_api: StreamHub,
    mock_config_entry: MockConfigEntry,
    status: str,
    reason: str,
    expected: str,
    in_use: str,
) -> None:
    """Online, or why not; and whether someone uses the car."""
    await setup_integration(hass, mock_config_entry)
    await push(
        hass,
        mock_api,
        DataSource.AVAILABILITY,
        availability_pb2.GetAvailabilityResponse(
            vin=TEST_VIN,
            availability=Availability(
                availability_status=f"AVAILABILITY_STATUS_{status}",
                unavailable_reason=f"UNAVAILABLE_REASON_{reason}",
                usage_mode="USAGE_MODE_ENGINE_OFF",
            ),
        ),
    )
    assert hass.states.get(f"{CAR}_connection").state == expected
    assert hass.states.get(f"{CAR}_usage_mode").state == "engine_off"
    assert hass.states.get(f"binary_sensor.{NAME}_in_use").state == in_use


async def test_service(
    hass: HomeAssistant,
    mock_api: StreamHub,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """When service is due, by the most urgent reason the car names."""
    await setup_integration(hass, mock_config_entry)
    await push(
        hass,
        mock_api,
        DataSource.HEALTH,
        health(
            service_warning=Health.SERVICE_WARNING_NO_WARNING,
            days_to_service=90,
            distance_to_service_km=6000,
            engine_hours_to_service=300,
        ),
    )
    assert hass.states.get(f"{CAR}_service").state == "ok"
    assert hass.states.get(f"{CAR}_time_to_service").state == "90"
    assert hass.states.get(f"{CAR}_distance_to_service").state == "6000"
    hours = entity_registry.async_get(f"{CAR}_engine_hours_to_service")
    assert hours.disabled_by is er.RegistryEntryDisabler.INTEGRATION

    # Without numbers: 0 left if service is due, else the car did not say
    for warning, expected, left in (
        (Health.SERVICE_WARNING_NO_WARNING, "ok", STATE_UNKNOWN),
        (
            Health.SERVICE_WARNING_DISTANCE_DRIVEN_ALMOST_TIME_FOR_SERVICE,
            "due_soon",
            STATE_UNKNOWN,
        ),
        (Health.SERVICE_WARNING_ENGINE_HOURS_TIME_FOR_SERVICE, "due", "0"),
        (Health.SERVICE_WARNING_REGULAR_MAINTENANCE_OVERDUE_FOR_SERVICE, "overdue", "0"),
        (Health.SERVICE_WARNING_UNKNOWN_WARNING, STATE_UNKNOWN, STATE_UNKNOWN),
    ):
        await push(hass, mock_api, DataSource.HEALTH, health(service_warning=warning))
        assert hass.states.get(f"{CAR}_service").state == expected
        assert hass.states.get(f"{CAR}_time_to_service").state == left
        assert hass.states.get(f"{CAR}_distance_to_service").state == left


async def test_warnings(
    hass: HomeAssistant, mock_api: StreamHub, mock_config_entry: MockConfigEntry
) -> None:
    """Each warning gets an entity once the car reports it."""
    await setup_integration(hass, mock_config_entry)
    await push(
        hass,
        mock_api,
        DataSource.HEALTH,
        health(
            brake_fluid_level_warning=Health.BRAKE_FLUID_LEVEL_WARNING_NO_WARNING,
            oil_level_warning=Health.OIL_LEVEL_WARNING_TOO_HIGH,
            front_left_tyre_pressure_warning=Health.TYRE_PRESSURE_WARNING_LOW_PRESSURE,
        ),
    )
    binary = f"binary_sensor.{NAME}"
    assert hass.states.get(f"{binary}_brake_fluid").state == STATE_OFF
    assert hass.states.get(f"{binary}_engine_oil").state == STATE_ON
    assert hass.states.get(f"{binary}_front_left_tyre_warning").state == STATE_ON
    for missing in ("washer_fluid", "12_v_battery", "exterior_lights", "rear_left_tyre_warning"):
        assert hass.states.get(f"{binary}_{missing}") is None, missing
    assert hass.states.get(f"{CAR}_front_left_tyre_pressure") is None

    # A car that reports lights and tyre pressures
    ok = Health.EXTERIOR_LIGHT_WARNING_NO_WARNING
    await push(
        hass,
        mock_api,
        DataSource.HEALTH,
        health(brake_light_left_warning=ok, front_left_tyre_pressure_kpa=250),
    )
    assert hass.states.get(f"{binary}_exterior_lights").state == STATE_OFF
    assert hass.states.get(f"{CAR}_front_left_tyre_pressure").state == "250.0"
    assert hass.states.get(f"{binary}_brake_fluid").state == STATE_UNKNOWN
    await push(
        hass,
        mock_api,
        DataSource.HEALTH,
        health(
            brake_light_left_warning=ok,
            reverse_lights_warning=Health.EXTERIOR_LIGHT_WARNING_FAILURE,
        ),
    )
    assert hass.states.get(f"{binary}_exterior_lights").state == STATE_ON
    # Left out this time: not a flat tyre
    assert hass.states.get(f"{CAR}_front_left_tyre_pressure").state == STATE_UNKNOWN


async def test_alarm(
    hass: HomeAssistant, mock_api: StreamHub, mock_config_entry: MockConfigEntry
) -> None:
    """The theft alarm follows the exterior state."""
    alarm = f"binary_sensor.{NAME}_theft_alarm"
    await setup_integration(hass, mock_config_entry)
    await push(hass, mock_api, DataSource.EXTERIOR, locked())
    assert hass.states.get(alarm) is None
    for status, expected in (
        (AlarmStatus.ALARM_STATUS_IDLE, STATE_OFF),
        (AlarmStatus.ALARM_STATUS_TRIGGERED, STATE_ON),
        (AlarmStatus.ALARM_STATUS_UNSPECIFIED, STATE_UNKNOWN),
    ):
        await push(hass, mock_api, DataSource.EXTERIOR, locked(alarm=status))
        assert hass.states.get(alarm).state == expected


async def test_location(
    hass: HomeAssistant, mock_api: StreamHub, mock_config_entry: MockConfigEntry
) -> None:
    """The parking position is converted to WGS-84, so zones match."""
    tracker = f"device_tracker.{NAME}_location"
    await hass.config.async_update(latitude=39.9, longitude=116.4)
    await setup_integration(hass, mock_config_entry)
    assert hass.states.get(tracker).state == STATE_UNAVAILABLE

    await push(
        hass, mock_api, DataSource.LOCATION, location_pb2.LastParkedLocation(vin=TEST_VIN)
    )
    assert hass.states.get(tracker).state == STATE_UNKNOWN

    def parked_at(latitude: float, longitude: float) -> location_pb2.LastParkedLocation:
        latitude, longitude = wgs84_to_gcj02(latitude, longitude)
        return location_pb2.LastParkedLocation(
            vin=TEST_VIN,
            location=location_pb2.Location(latitude=latitude, longitude=longitude),
        )

    await push(hass, mock_api, DataSource.LOCATION, parked_at(39.9, 116.4))
    state = hass.states.get(tracker)
    assert state.state == STATE_HOME
    assert state.attributes[ATTR_LATITUDE] == pytest.approx(39.9, abs=1e-6)
    assert state.attributes[ATTR_LONGITUDE] == pytest.approx(116.4, abs=1e-6)

    await push(hass, mock_api, DataSource.LOCATION, parked_at(40.0, 116.4))
    assert hass.states.get(tracker).state == STATE_NOT_HOME


async def test_location_is_only_written_when_it_changes(
    hass: HomeAssistant, mock_api: StreamHub, mock_config_entry: MockConfigEntry
) -> None:
    """Trackers write every update by default, which would fill the database."""
    tracker = f"device_tracker.{NAME}_location"
    await setup_integration(hass, mock_config_entry)
    parked = location_pb2.LastParkedLocation(
        vin=TEST_VIN, location=location_pb2.Location(latitude=40.0, longitude=116.4)
    )
    await push(hass, mock_api, DataSource.LOCATION, parked)

    events = async_capture_events(hass, EVENT_STATE_CHANGED)

    def written() -> int:
        return len([event for event in events if event.data["entity_id"] == tracker])

    # Another state, and the snapshot of the reopened stream
    await push(hass, mock_api, DataSource.FUEL, fuel(40, 500))
    await push(hass, mock_api, DataSource.LOCATION, parked)
    assert written() == 0

    parked.location.latitude = 40.1
    await push(hass, mock_api, DataSource.LOCATION, parked)
    assert written() == 1


async def test_last_trip(
    hass: HomeAssistant, mock_api: StreamHub, mock_config_entry: MockConfigEntry
) -> None:
    """Values of the trip that ended last."""
    await setup_integration(hass, mock_config_entry)
    assert hass.states.get(f"{CAR}_last_trip_distance").state == "12.0"
    assert hass.states.get(f"{CAR}_last_trip_duration").state == "20.0"
    assert hass.states.get(f"{CAR}_last_trip_end_time").state == "2026-01-01T08:00:00+00:00"
    assert hass.states.get(f"{CAR}_last_trip_fuel_consumption").state == "0.9"
    average = hass.states.get(f"{CAR}_last_trip_average_fuel_consumption")
    assert float(average.state) == pytest.approx(7.5)


async def test_empty_journal(
    hass: HomeAssistant,
    mock_api: StreamHub,
    mock_trips: AsyncMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """No trip yet is unknown, not unavailable."""
    mock_trips.return_value = None
    await setup_integration(hass, mock_config_entry)
    assert hass.states.get(f"{CAR}_last_trip_distance").state == STATE_UNKNOWN


async def test_journal_is_read_after_a_drive(
    hass: HomeAssistant,
    mock_api: StreamHub,
    mock_trips: AsyncMock,
    mock_config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A changed odometer means a new trip; the same value does not."""
    await setup_integration(hass, mock_config_entry)
    mock_trips.reset_mock()

    async def wait(delay: timedelta) -> None:
        freezer.tick(delay)
        async_fire_time_changed(hass)
        await hass.async_block_till_done()

    # The snapshot at startup, and again after the stream reopened
    for _ in range(2):
        await push(hass, mock_api, DataSource.ODOMETER, odometer(odometer_meters=1_000_000))
    await wait(TRIP_REFRESH_DELAY)
    mock_trips.assert_not_awaited()

    mock_trips.return_value = replace(LAST_TRIP, distance_meters=30_000)
    await push(hass, mock_api, DataSource.ODOMETER, odometer(odometer_meters=1_020_000))
    await wait(TRIP_REFRESH_DELAY / 2)
    await push(hass, mock_api, DataSource.ODOMETER, odometer(odometer_meters=1_030_000))
    await wait(TRIP_REFRESH_DELAY / 2)
    mock_trips.assert_not_awaited()  # still driving: the wait starts again
    await wait(TRIP_REFRESH_DELAY / 2)
    mock_trips.assert_awaited_once()
    assert hass.states.get(f"{CAR}_last_trip_distance").state == "30.0"

    await wait(TRIP_UPDATE_INTERVAL + timedelta(seconds=1))
    assert mock_trips.await_count == 2

    # Unloading drops a pending read
    await push(hass, mock_api, DataSource.ODOMETER, odometer(odometer_meters=1_040_000))
    assert await hass.config_entries.async_unload(mock_config_entry.entry_id)
    await wait(TRIP_UPDATE_INTERVAL)
    assert mock_trips.await_count == 2


async def test_unload_cancels_a_running_journal_read(
    hass: HomeAssistant,
    mock_api: StreamHub,
    mock_trips: AsyncMock,
    mock_config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
) -> None:
    """A read left behind could refresh the tokens behind the new setup's back."""
    await setup_integration(hass, mock_config_entry)
    outcome: list[str] = []

    async def slow(*args: object) -> None:
        outcome.append("started")
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            outcome.append("cancelled")
            raise

    mock_trips.side_effect = slow
    await push(hass, mock_api, DataSource.ODOMETER, odometer(odometer_meters=1_000_000))
    await push(hass, mock_api, DataSource.ODOMETER, odometer(odometer_meters=1_020_000))
    freezer.tick(TRIP_REFRESH_DELAY)
    async_fire_time_changed(hass)
    await asyncio.sleep(0)
    assert outcome == ["started"]

    assert await hass.config_entries.async_unload(mock_config_entry.entry_id)

    assert outcome == ["started", "cancelled"]


async def test_journal_errors(
    hass: HomeAssistant,
    mock_api: StreamHub,
    mock_trips: AsyncMock,
    mock_config_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """A failed read makes the trip unavailable and is logged once."""
    mock_trips.side_effect = ServiceError("driving journal: HTTP 500")
    await setup_integration(hass, mock_config_entry)
    distance = f"{CAR}_last_trip_distance"
    assert hass.states.get(distance).state == STATE_UNAVAILABLE

    freezer.tick(TRIP_UPDATE_INTERVAL + timedelta(seconds=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    errors = [r for r in caplog.records if r.levelno >= logging.ERROR]
    assert len(errors) == 1
    assert TEST_VIN not in caplog.text.replace("custom_components", "")

    mock_trips.side_effect = AuthenticationError("gone")
    freezer.tick(TRIP_UPDATE_INTERVAL + timedelta(seconds=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    flows = hass.config_entries.flow.async_progress()
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]


@pytest.mark.parametrize(
    "capabilities",
    [{TEST_VIN: VehicleCapabilities({Capability.DRIVING_JOURNAL: False})}],
)
async def test_no_journal(
    hass: HomeAssistant,
    mock_api: StreamHub,
    mock_trips: AsyncMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """A car without a driving journal: nothing is read."""
    await setup_integration(hass, mock_config_entry)
    for meters in (1_000_000, 1_020_000):
        await push(hass, mock_api, DataSource.ODOMETER, odometer(odometer_meters=meters))
    async_fire_time_changed(hass, datetime.now(UTC) + 2 * TRIP_UPDATE_INTERVAL)
    await hass.async_block_till_done()
    assert hass.states.get(f"{CAR}_last_trip_distance") is None
    # Also gone when the table only says no to the journal itself
    assert hass.states.get(f"{CAR}_last_trip_fuel_consumption") is None
    mock_trips.assert_not_awaited()
