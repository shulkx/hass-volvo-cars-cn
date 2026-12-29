"""Field numbers of the generated code against docs/api.md.

Each test builds raw protobuf bytes by hand from the field numbers in
docs/api.md (made-up values) and decodes them with the generated classes.
"""

from __future__ import annotations

import struct

from custom_components.volvo_cars_cn.api.proto import (
    availability_pb2,
    battery_pb2,
    engine_remote_start_pb2,
    exterior_pb2,
    fuel_pb2,
    health_pb2,
    invocation_pb2,
    location_pb2,
    odometer_pb2,
    parking_climatization_pb2,
    pre_cleaning_pb2,
)
from custom_components.volvo_cars_cn.api.services import state_of

from .fakes import TEST_VIN


def varint(n: int) -> bytes:
    out = bytearray()
    while True:
        byte = n & 0x7F
        n >>= 7
        if n:
            out.append(byte | 0x80)
        else:
            out.append(byte)
            return bytes(out)


def f_varint(field: int, value: int) -> bytes:
    return varint(field << 3) + varint(value)


def f_bytes(field: int, value: bytes | str) -> bytes:
    data = value.encode() if isinstance(value, str) else value
    return varint(field << 3 | 2) + varint(len(data)) + data


def f_double(field: int, value: float) -> bytes:
    return varint(field << 3 | 1) + struct.pack("<d", value)


def f_float(field: int, value: float) -> bytes:
    return varint(field << 3 | 5) + struct.pack("<f", value)


def stamp(seconds: int) -> bytes:
    return f_bytes(1, f_varint(1, seconds) + f_varint(2, 500))


def state_response(data: bytes, push_id: str = "") -> bytes:
    """{1: push ID, 2: VIN, 3: data}."""
    head = f_bytes(1, push_id) if push_id else b""
    return head + f_bytes(2, TEST_VIN) + f_bytes(3, data)


def test_state_request_is_vin_at_field_2() -> None:
    raw = exterior_pb2.GetExteriorRequest(vin=TEST_VIN).SerializeToString()
    assert raw == f_bytes(2, TEST_VIN)


def test_location_request_is_vin_at_field_1() -> None:
    raw = location_pb2.LastParkedLocationRequest(vin=TEST_VIN).SerializeToString()
    assert raw == f_bytes(1, TEST_VIN)


def test_exterior() -> None:
    data = stamp(1_700_000_000) + f_varint(2, 2)  # central lock: locked
    data += f_varint(3, 1) + f_varint(4, 2) + f_varint(5, 3) + f_varint(6, 2)  # doors
    data += f_varint(7, 2) + f_varint(8, 2) + f_varint(9, 1) + f_varint(10, 2)  # windows
    data += f_varint(11, 2) + f_varint(12, 1) + f_varint(14, 2) + f_varint(15, 2)
    msg = exterior_pb2.GetExteriorResponse.FromString(state_response(data, push_id="push-1"))

    ext = exterior_pb2.Exterior
    assert msg.id == "push-1"
    assert msg.vin == TEST_VIN
    e = msg.exterior
    assert (e.timestamp.seconds, e.timestamp.nanos) == (1_700_000_000, 500)
    assert e.central_lock == ext.LOCK_STATUS_LOCKED
    assert [e.front_left_door, e.front_right_door, e.rear_left_door, e.rear_right_door] == [
        ext.OPEN_STATUS_OPEN, ext.OPEN_STATUS_CLOSED, ext.OPEN_STATUS_AJAR, ext.OPEN_STATUS_CLOSED,
    ]
    assert e.rear_left_window == ext.OPEN_STATUS_OPEN
    assert e.hood == ext.OPEN_STATUS_CLOSED
    assert e.tailgate == ext.OPEN_STATUS_OPEN
    assert e.tank_lid == ext.OPEN_STATUS_UNSPECIFIED  # not sent by the test car
    assert e.sunroof == ext.OPEN_STATUS_CLOSED
    assert e.alarm == ext.ALARM_STATUS_TRIGGERED


def test_fuel() -> None:
    data = stamp(1) + f_varint(2, 520) + f_double(3, 8.25) + f_float(4, 31.5) + f_varint(5, 323)
    f = fuel_pb2.GetFuelResponse.FromString(state_response(data)).fuel
    assert f.distance_to_empty_km == 520
    assert f.average_fuel_consumption_liters_per_100_km == 8.25
    assert f.fuel_amount_liters == 31.5
    assert f.distance_to_empty_miles == 323


def test_state_of() -> None:
    """The state is field 3; without it the state is empty."""
    response = fuel_pb2.GetFuelResponse.FromString(state_response(f_float(4, 31.5)))
    assert state_of(response) == fuel_pb2.Fuel(fuel_amount_liters=31.5)
    assert state_of(fuel_pb2.GetFuelResponse(vin=TEST_VIN)) == fuel_pb2.Fuel()
    location = location_pb2.Location(longitude=121.5, latitude=31.25)
    assert state_of(location_pb2.LastParkedLocation(vin=TEST_VIN, location=location)) == location
    assert state_of(location_pb2.LastParkedLocation(vin=TEST_VIN)) == location_pb2.Location()


def test_odometer() -> None:
    data = stamp(1) + f_varint(2, 12_345_678) + f_float(3, 12.5) + f_float(4, 3.0) + f_varint(5, 42)
    o = odometer_pb2.GetOdometerResponse.FromString(state_response(data)).odometer
    assert o.odometer_meters == 12_345_678
    assert (o.trip_meter_manual_km, o.trip_meter_automatic_km) == (12.5, 3.0)
    assert o.average_speed_km_per_hour == 42


def test_availability() -> None:
    data = stamp(1) + f_varint(3, 2) + f_varint(4, 2) + f_varint(5, 7)
    a = availability_pb2.GetAvailabilityResponse.FromString(state_response(data)).availability
    av = availability_pb2.Availability
    assert a.availability_status == av.AVAILABILITY_STATUS_UNAVAILABLE
    assert a.unavailable_reason == av.UNAVAILABLE_REASON_POWER_SAVING_MODE
    assert a.usage_mode == av.USAGE_MODE_ENGINE_OFF


def test_engine_remote_start() -> None:
    data = stamp(1) + f_varint(2, 3) + f_varint(3, 4) + f_bytes(4, f_varint(1, 10)) + f_bytes(5, f_varint(1, 20))
    r = engine_remote_start_pb2.GetEngineRemoteStartResponse.FromString(
        state_response(data)
    ).engine_remote_start
    ers = engine_remote_start_pb2.EngineRemoteStart
    assert r.running_status == ers.RUNNING_STATUS_RUNNING
    assert r.error == ers.ERROR_TYPE_DOOR_OPEN
    assert (r.started_at.seconds, r.ending_at.seconds) == (10, 20)


def test_pre_cleaning() -> None:
    data = stamp(1) + f_bytes(4, f_varint(1, 100)) + f_bytes(5, f_varint(1, 400))
    data += f_varint(6, 1) + f_varint(7, 1) + f_varint(11, 5) + f_varint(13, 2)
    p = pre_cleaning_pb2.GetPreCleaningResponse.FromString(state_response(data)).pre_cleaning
    pc = pre_cleaning_pb2.PreCleaning
    assert p.running_status == pc.RUNNING_STATUS_ON
    assert p.start_reason == pc.START_REASON_REMOTE
    assert (p.started_at.seconds, p.ending_at.seconds) == (100, 400)
    assert p.runtime_left_minutes == 5
    assert p.error == pc.ERROR_TYPE_INTERRUPTED


def test_battery() -> None:
    data = stamp(1) + f_double(2, 64.0) + f_double(3, 18.5) + f_varint(4, 310) + f_varint(5, 95)
    data += f_varint(6, 1) + f_varint(7, 1) + f_varint(10, 7200) + f_varint(11, 0)
    data += f_double(12, 17.25) + f_double(13, 16.0) + f_varint(17, 2) + f_varint(26, 4)
    b = battery_pb2.GetBatteryResponse.FromString(state_response(data)).battery
    battery = battery_pb2.Battery
    assert b.battery_charge_level_percentage == 64.0
    assert (b.estimated_distance_to_empty_km, b.estimated_charging_time_to_full_minutes) == (310, 95)
    assert b.charger_connection_status == battery.CHARGER_CONNECTION_STATUS_CONNECTED
    assert b.charging_status == battery.CHARGING_STATUS_CHARGING
    assert b.charging_power_watts == 7200
    assert (
        b.average_energy_consumption_kwh_per_100_km,
        b.average_energy_consumption_kwh_per_100_km_automatic,
        b.average_energy_consumption_kwh_per_100_km_since_charge,
    ) == (18.5, 17.25, 16.0)
    assert b.charging_type == battery.CHARGING_TYPE_AC
    assert b.charger_power_status == battery.CHARGER_POWER_STATUS_PROVIDING_POWER
    # A 0 the server sent is not a missing value
    assert b.HasField("charging_current_amps")
    assert not b.HasField("charging_voltage_volts")


def test_parking_climatization() -> None:
    data = stamp(1) + f_varint(2, 1) + f_varint(3, 25) + f_bytes(4, varint(3) + varint(2))
    data += f_bytes(5, varint(2)) + f_varint(6, 2) + f_float(7, 8.5) + f_float(8, 21.0)
    data += f_varint(9, 4) + f_varint(10, 3) + f_varint(11, 2) + f_varint(12, 1) + f_varint(13, 0)
    data += f_bytes(14, f_varint(1, 10)) + f_varint(15, 2) + f_bytes(16, f_varint(1, 20))
    p = parking_climatization_pb2.GetParkingClimatizationResponse.FromString(
        state_response(data)
    ).parking_climatization
    pc = parking_climatization_pb2.ParkingClimatization
    assert p.running_status == pc.RUNNING_STATUS_ON
    assert p.runtime_left_minutes == 25
    assert list(p.errors) == [pc.ERROR_TYPE_NOT_CONNECTED_TO_POWER, pc.ERROR_TYPE_BATTERY_LOW]
    assert list(p.warnings) == [pc.WARNING_TYPE_RUN_TIME_NEARING_LIMIT]
    assert p.ventilation == pc.VENTILATION_HEATING
    assert (
        p.current_compartment_temperature_celsius,
        p.requested_compartment_temperature_celsius,
    ) == (8.5, 21.0)
    assert [
        p.requested_front_left_seat,
        p.requested_front_right_seat,
        p.requested_rear_left_seat,
        p.requested_rear_right_seat,
        p.requested_steering_wheel_heating,
    ] == [4, 3, 2, 1, 0]
    assert p.start_reason == pc.START_REASON_REMOTE
    assert (p.started_at.seconds, p.ending_at.seconds) == (10, 20)


def test_health() -> None:
    data = stamp(1) + f_varint(2, 300) + f_varint(3, 90) + f_varint(4, 5000)
    data += f_varint(5, 1) + f_varint(8, 3) + f_varint(9, 3) + f_varint(13, 2)
    data += f_varint(38, 2) + f_float(39, 250.0)
    h = health_pb2.GetHealthResponse.FromString(state_response(data)).health
    hw = health_pb2.Health
    assert (h.engine_hours_to_service, h.days_to_service, h.distance_to_service_km) == (300, 90, 5000)
    assert h.service_warning == hw.SERVICE_WARNING_NO_WARNING
    assert h.oil_level_warning == hw.OIL_LEVEL_WARNING_TOO_LOW
    assert h.front_left_tyre_pressure_warning == hw.TYRE_PRESSURE_WARNING_LOW_PRESSURE
    assert h.washer_fluid_level_warning == hw.WASHER_FLUID_LEVEL_WARNING_TOO_LOW
    assert h.low_voltage_battery_warning == hw.LOW_VOLTAGE_BATTERY_WARNING_TOO_LOW
    assert h.front_left_tyre_pressure_kpa == 250.0


def test_location() -> None:
    position = f_double(1, 121.5) + f_double(2, 31.25) + f_bytes(3, f_varint(1, 100))
    raw = f_bytes(1, TEST_VIN) + f_bytes(2, position)
    loc = location_pb2.LastParkedLocation.FromString(raw).location
    assert (loc.longitude, loc.latitude, loc.timestamp.seconds) == (121.5, 31.25, 100)


def test_invocation_request() -> None:
    req = invocation_pb2.PreCleaningRequest(
        request=invocation_pb2.InvocationRequest(vin=TEST_VIN), start=True
    )
    assert req.SerializeToString() == f_bytes(1, f_bytes(1, TEST_VIN)) + f_varint(2, 1)
    update = invocation_pb2.UpdateStatusRequest(request=invocation_pb2.InvocationRequest(vin=TEST_VIN))
    assert update.SerializeToString() == f_bytes(1, f_bytes(1, TEST_VIN))


def test_climatization_start_request() -> None:
    """Every setting is on the wire, also a 0."""
    req = invocation_pb2.ClimatizationStartRequest(
        request=invocation_pb2.InvocationRequest(vin=TEST_VIN),
        start=True,
        compartment_temperature_celsius=21.0,
        front_right_seat=invocation_pb2.OFF,
        front_left_seat=invocation_pb2.LEVEL3,
        rear_right_seat=invocation_pb2.HEATING_INTENSITY_UNSPECIFIED,
        rear_left_seat=invocation_pb2.LEVEL1,
        steering_wheel=invocation_pb2.LEVEL2,
    )
    raw = f_bytes(1, f_bytes(1, TEST_VIN)) + f_varint(2, 1) + f_float(3, 21.0)
    raw += f_varint(4, 1) + f_varint(5, 4) + f_varint(6, 0) + f_varint(7, 2) + f_varint(8, 3)
    assert req.SerializeToString() == raw


def test_invocation_response() -> None:
    raw = f_bytes(
        1,
        f_bytes(1, "cmd-1")
        + f_bytes(2, TEST_VIN)
        + f_varint(3, 4)
        + f_bytes(4, "DELIVERED_TO_VEHICLE")
        + f_varint(5, 1_700_000_000_123),
    )
    r = invocation_pb2.PreCleaningResponse.FromString(raw).response
    assert r.id == "cmd-1"
    assert r.vin == TEST_VIN
    assert r.status == invocation_pb2.DELIVERED
    assert r.message == "DELIVERED_TO_VEHICLE"
    assert r.timestamp == 1_700_000_000_123


def test_invocation_status_values() -> None:
    s = invocation_pb2.Status
    assert {name: s.Value(name) for name in s.keys()} == {
        "UNKNOWN_ERROR": 0,
        "SENT": 1,
        "CAR_OFFLINE": 2,
        "RETRYING": 3,
        "DELIVERED": 4,
        "DELIVERY_TIMEOUT": 5,
        "SUCCESS": 6,
        "RESPONSE_TIMEOUT": 7,
        "UNKNOWN_CAR_ERROR": 8,
        "NOT_ALLOWED_PRIVACY_ENABLED": 9,
        "NOT_ALLOWED_WRONG_USAGE_MODE": 10,
        "INVOCATION_SPECIFIC_ERROR": 11,
        "NOT_ALLOWED_CONFLICTING_INVOCATION": 12,
    }
