"""Tests for the traction battery and charging entities."""

from __future__ import annotations

from collections.abc import Iterable
from unittest.mock import AsyncMock

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.volvo_cars_cn.api.capabilities import (
    Capability,
    VehicleCapabilities,
    parse_capabilities,
)
from custom_components.volvo_cars_cn.api.errors import ServiceError
from custom_components.volvo_cars_cn.api.proto import battery_pb2, parking_climatization_pb2
from custom_components.volvo_cars_cn.api.services import DataSource
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .conftest import (
    TEST_VIN,
    StreamHub,
    battery,
    fuel,
    parking_climate,
    setup_integration,
)

Battery = battery_pb2.Battery
CONNECTED = Battery.CHARGER_CONNECTION_STATUS_CONNECTED
DISCONNECTED = Battery.CHARGER_CONNECTION_STATUS_DISCONNECTED
FAULT = Battery.CHARGER_CONNECTION_STATUS_FAULT

BATTERY = "sensor.volvo_xc60_battery_level"
RANGE = "sensor.volvo_xc60_electric_range"
STATUS = "sensor.volvo_xc60_charging_status"
END_TIME = "sensor.volvo_xc60_charging_end_time"
POWER = "sensor.volvo_xc60_charging_power"
CONSUMPTION = "sensor.volvo_xc60_average_electric_consumption"
CONSUMPTION_AUTOMATIC = f"{CONSUMPTION}_automatic"
CONSUMPTION_SINCE_CHARGE = f"{CONSUMPTION}_since_charge"
CHARGER = "binary_sensor.volvo_xc60_charging_cable"
REPORTED = (BATTERY, RANGE, STATUS, END_TIME, POWER, CHARGER)

CLIMATE = "switch.volvo_xc60_remote_climate"
CLIMATE_ENTITIES = (
    CLIMATE,
    "sensor.volvo_xc60_remote_climate_status",
    "sensor.volvo_xc60_remote_climate_end_time",
)

FUEL = "sensor.volvo_xc60_fuel_amount"
FUEL_ENTITIES = (
    FUEL,
    "sensor.volvo_xc60_distance_to_empty",
    "sensor.volvo_xc60_average_fuel_consumption",
)

# 2026-01-01 08:00:00 UTC, a made-up time
REPORT_TIME = 1767254400

FLAGS = (
    "reportsAvgElectricConsumption",
    "reportsAvgElectricConsumptionLastCharge",
    "reportsAvgElectricConsumptionLastTrip",
    "reportsElectricRange",
    "supportsParkingClimatization",
)
FUEL_FLAGS = ("reportsAvgFuelConsumption", "reportsFuelRange")


def table(engine_type: str, *, electric: bool, petrol: bool) -> dict[str, VehicleCapabilities]:
    """The capability table with a car of this type."""
    return parse_capabilities(
        [
            {
                "vin": TEST_VIN,
                "engineType": engine_type,
                **dict.fromkeys(FLAGS, electric),
                **dict.fromkeys(FUEL_FLAGS, petrol),
            }
        ]
    )


PETROL = table("PETROL", electric=False, petrol=True)
ELECTRIC = table("ELECTRIC", electric=True, petrol=False)

CHARGING = {
    "reported_at": REPORT_TIME,
    "battery_charge_level_percentage": 64.4,
    "estimated_distance_to_empty_km": 310,
    "estimated_charging_time_to_full_minutes": 95,
    "charger_connection_status": CONNECTED,
    "charging_status": Battery.CHARGING_STATUS_CHARGING,
    "charging_power_watts": 7200,
    "average_energy_consumption_kwh_per_100_km": 18.456,
    "average_energy_consumption_kwh_per_100_km_automatic": 17.0,
    "average_energy_consumption_kwh_per_100_km_since_charge": 16.0,
}


async def _push(hass: HomeAssistant, api: StreamHub, **fields: float) -> None:
    api.push(DataSource.BATTERY, battery(**fields))
    await hass.async_block_till_done()


def _states(hass: HomeAssistant, entity_ids: Iterable[str]) -> list[str | None]:
    return [
        None if (state := hass.states.get(entity_id)) is None else state.state
        for entity_id in entity_ids
    ]


async def test_charging(
    hass: HomeAssistant, mock_api: StreamHub, mock_config_entry: MockConfigEntry
) -> None:
    """All values of a charging car."""
    await setup_integration(hass, mock_config_entry)
    await _push(hass, mock_api, **CHARGING)

    assert _states(hass, REPORTED) == [
        "64.4",
        "310",
        "charging",
        "2026-01-01T09:35:00+00:00",
        "7.2",
        STATE_ON,
    ]
    assert hass.states.get(POWER).attributes["unit_of_measurement"] == "kW"
    assert hass.states.get(BATTERY).attributes["device_class"] == "battery"
    assert _states(
        hass, (CONSUMPTION, CONSUMPTION_AUTOMATIC, CONSUMPTION_SINCE_CHARGE)
    ) == ["18.46", "17.0", "16.0"]
    assert hass.states.get(CONSUMPTION).attributes["unit_of_measurement"] == "kWh/100km"


@pytest.mark.parametrize(
    ("connection", "charging", "status", "charger"),
    [
        (CONNECTED, Battery.CHARGING_STATUS_IDLE, "plugged_in", STATE_ON),
        (CONNECTED, Battery.CHARGING_STATUS_SCHEDULED, "scheduled", STATE_ON),
        (CONNECTED, Battery.CHARGING_STATUS_DISCHARGING, "discharging", STATE_ON),
        (CONNECTED, Battery.CHARGING_STATUS_ERROR, "interrupted", STATE_ON),
        (CONNECTED, Battery.CHARGING_STATUS_SMART_CHARGING, "smart_charging", STATE_ON),
        (CONNECTED, Battery.CHARGING_STATUS_DONE, "done", STATE_ON),
        (
            CONNECTED,
            Battery.CHARGING_STATUS_SMART_CHARGING_PAUSED,
            "smart_charging_paused",
            STATE_ON,
        ),
        (CONNECTED, Battery.CHARGING_STATUS_UNSPECIFIED, STATE_UNKNOWN, STATE_ON),
        # The connection counts first, as in the app
        (DISCONNECTED, Battery.CHARGING_STATUS_CHARGING, "not_plugged_in", STATE_OFF),
        (FAULT, Battery.CHARGING_STATUS_IDLE, "interrupted", STATE_UNKNOWN),
        (0, Battery.CHARGING_STATUS_CHARGING, STATE_UNKNOWN, STATE_UNKNOWN),
    ],
)
async def test_charging_status(
    hass: HomeAssistant,
    mock_api: StreamHub,
    mock_config_entry: MockConfigEntry,
    connection: int,
    charging: int,
    status: str,
    charger: str,
) -> None:
    """The status also says whether a charger is connected; the end only shows while charging."""
    await setup_integration(hass, mock_config_entry)
    await _push(hass, mock_api, **CHARGING)

    await _push(
        hass,
        mock_api,
        **{
            **CHARGING,
            "charger_connection_status": connection,
            "charging_status": charging,
        },
    )

    assert _states(hass, (STATUS, CHARGER, END_TIME)) == [status, charger, STATE_UNKNOWN]


async def test_zero_is_not_missing(
    hass: HomeAssistant, mock_api: StreamHub, mock_config_entry: MockConfigEntry
) -> None:
    """A reported 0 is a value; a value the car left out is unknown."""
    await setup_integration(hass, mock_config_entry)
    await _push(
        hass,
        mock_api,
        **{
            **CHARGING,
            "battery_charge_level_percentage": 0,
            "estimated_distance_to_empty_km": 0,
            "estimated_charging_time_to_full_minutes": 0,
            "charging_power_watts": 0,
            "average_energy_consumption_kwh_per_100_km": 0,
        },
    )
    assert _states(hass, (BATTERY, RANGE, POWER, CONSUMPTION, END_TIME)) == [
        "0.0",
        "0",
        "0.0",
        "0.0",
        STATE_UNKNOWN,
    ]

    await _push(hass, mock_api, charger_connection_status=DISCONNECTED)
    assert _states(hass, (BATTERY, RANGE, POWER, END_TIME, CONSUMPTION)) == [STATE_UNKNOWN] * 5


async def test_negative_consumption(
    hass: HomeAssistant, mock_api: StreamHub, mock_config_entry: MockConfigEntry
) -> None:
    """A negative consumption is unknown, as in the app."""
    await setup_integration(hass, mock_config_entry)
    await _push(
        hass,
        mock_api,
        **{**CHARGING, "average_energy_consumption_kwh_per_100_km_since_charge": -3.2},
    )
    assert _states(hass, (CONSUMPTION, CONSUMPTION_SINCE_CHARGE)) == ["18.46", STATE_UNKNOWN]


async def test_no_end_without_a_report_time(
    hass: HomeAssistant, mock_api: StreamHub, mock_config_entry: MockConfigEntry
) -> None:
    """The minutes left mean nothing without the time they count from."""
    await setup_integration(hass, mock_config_entry)
    message = battery(**CHARGING)
    message.battery.ClearField("timestamp")
    mock_api.push(DataSource.BATTERY, message)
    await hass.async_block_till_done()
    assert _states(hass, (STATUS, END_TIME)) == ["charging", STATE_UNKNOWN]


async def test_only_what_the_car_reports(
    hass: HomeAssistant, mock_api: StreamHub, mock_config_entry: MockConfigEntry
) -> None:
    """An older hybrid may only report its charge level."""
    await setup_integration(hass, mock_config_entry)
    assert _states(hass, REPORTED) == [None] * 6
    await _push(hass, mock_api, battery_charge_level_percentage=50)
    assert _states(hass, REPORTED) == ["50.0", None, None, None, None, None]


@pytest.mark.parametrize("capabilities", [PETROL])
async def test_petrol_car(
    hass: HomeAssistant, mock_api: StreamHub, mock_config_entry: MockConfigEntry
) -> None:
    """Nothing of an electric car: no entity and no stream."""
    await setup_integration(hass, mock_config_entry)
    mock_api.push(DataSource.FUEL, fuel(40, 500))
    await hass.async_block_till_done()

    assert _states(
        hass,
        (
            *REPORTED,
            CONSUMPTION,
            CONSUMPTION_AUTOMATIC,
            CONSUMPTION_SINCE_CHARGE,
            *CLIMATE_ENTITIES,
        ),
    ) == [None] * 12
    assert {source for _, source in mock_api.streams} == set(DataSource) - {
        DataSource.BATTERY,
        DataSource.PARKING_CLIMATE,
    }
    assert None not in _states(hass, FUEL_ENTITIES)


@pytest.mark.parametrize("capabilities", [ELECTRIC])
async def test_electric_car(
    hass: HomeAssistant,
    mock_api: StreamHub,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """No fuel; the fuel entities of an earlier version go."""
    mock_config_entry.add_to_hass(hass)
    old = entity_registry.async_get_or_create(
        "sensor", "volvo_cars_cn", f"{TEST_VIN}_fuel_amount", config_entry=mock_config_entry
    )
    await setup_integration(hass, mock_config_entry)
    await _push(hass, mock_api, **CHARGING)

    assert entity_registry.async_get(old.entity_id) is None
    assert _states(hass, FUEL_ENTITIES) == [None] * 3
    assert (TEST_VIN, DataSource.FUEL) not in mock_api.streams
    assert None not in _states(hass, (*REPORTED, CONSUMPTION, CLIMATE))


async def test_petrol_car_without_table(
    hass: HomeAssistant,
    mock_api: StreamHub,
    mock_capabilities: AsyncMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Without the table, the empty state of a petrol car adds no battery."""
    mock_capabilities.side_effect = ServiceError("capability table: HTTP 500")
    await setup_integration(hass, mock_config_entry)
    mock_api.push(DataSource.BATTERY, battery_pb2.GetBatteryResponse(vin=TEST_VIN))
    await hass.async_block_till_done()
    assert _states(hass, REPORTED) == [None] * 6


@pytest.mark.parametrize(
    "capabilities",
    [
        {
            TEST_VIN: VehicleCapabilities(
                {
                    Capability.TRACTION_BATTERY: False,
                    Capability.PARKING_CLIMATE: True,
                }
            )
        }
    ],
)
async def test_petrol_car_with_remote_climate(
    hass: HomeAssistant, mock_api: StreamHub, mock_config_entry: MockConfigEntry
) -> None:
    """Remote climate goes by its own flag, not by the engine."""
    await setup_integration(hass, mock_config_entry)
    off = parking_climatization_pb2.ParkingClimatization.RUNNING_STATUS_OFF
    mock_api.push(DataSource.PARKING_CLIMATE, parking_climate(off))
    await hass.async_block_till_done()
    assert _states(hass, (CLIMATE,)) == [STATE_OFF]
    assert (TEST_VIN, DataSource.BATTERY) not in mock_api.streams
