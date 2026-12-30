"""Tests for the binary sensors and sensors."""

from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.volvo_cars_cn.api.capabilities import (
    Capability,
    VehicleCapabilities,
    parse_capabilities,
)
from custom_components.volvo_cars_cn.api.errors import ServiceError
from custom_components.volvo_cars_cn.api.proto import (
    engine_remote_start_pb2,
    exterior_pb2,
    fuel_pb2,
    pre_cleaning_pb2,
    timestamp_pb2,
)
from custom_components.volvo_cars_cn.api.services import DataSource
from custom_components.volvo_cars_cn.sensor import (
    FUEL_LEVEL_DESCRIPTION,
    READY_TO_UNLOCK_DESCRIPTION,
    SENSORS,
    end_time_description,
)
from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.components.sensor import (
    ATTR_OPTIONS,
    ATTR_STATE_CLASS,
    SensorDeviceClass,
    SensorStateClass,
)
from homeassistant.const import (
    ATTR_DEVICE_CLASS,
    ATTR_UNIT_OF_MEASUREMENT,
    PERCENTAGE,
    STATE_OFF,
    STATE_ON,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    UnitOfLength,
    UnitOfVolume,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .conftest import TEST_VIN, ALL_CLOSED, StreamHub, fuel, locked, setup_integration

OpenStatus = exterior_pb2.Exterior.OpenStatus
PreCleaning = pre_cleaning_pb2.PreCleaning
RunningStatus = PreCleaning.RunningStatus
ErrorType = PreCleaning.ErrorType
EngineRemoteStart = engine_remote_start_pb2.EngineRemoteStart

STATUS = "sensor.volvo_xc60_air_purification_status"
END_TIME = "sensor.volvo_xc60_air_purification_end_time"
STRINGS = Path(__file__).parents[2] / "custom_components/volvo_cars_cn/strings.json"

# 2026-01-01 08:00:00 UTC, made-up times
STARTED = 1767254400
ENDING = STARTED + 300


def at(seconds: int) -> timestamp_pb2.Timestamp:
    """A car time."""
    return timestamp_pb2.Timestamp(seconds=seconds, nanos=461160417)


def purification(**fields: object) -> pre_cleaning_pb2.GetPreCleaningResponse:
    """A pre-cleaning state response with the given fields."""
    return pre_cleaning_pb2.GetPreCleaningResponse(
        vin=TEST_VIN, pre_cleaning=PreCleaning(**fields)
    )


RUNNING = purification(
    timestamp=at(STARTED),
    started_at=at(STARTED),
    ending_at=at(ENDING),
    running_status=RunningStatus.RUNNING_STATUS_ON,
    start_reason=PreCleaning.StartReason.START_REASON_REMOTE,
    runtime_left_minutes=5,
)
INTERRUPTED = purification(
    timestamp=at(STARTED + 13),
    started_at=at(STARTED),
    running_status=RunningStatus.RUNNING_STATUS_OFF,
    error=ErrorType.ERROR_TYPE_INTERRUPTED,
)
STOPPED = purification(
    timestamp=at(STARTED + 120),
    started_at=at(STARTED),
    running_status=RunningStatus.RUNNING_STATUS_OFF,
)


async def test_openings(
    hass: HomeAssistant, mock_api: StreamHub, mock_config_entry: MockConfigEntry
) -> None:
    """Open and ajar are on, closed is off, not reported is unknown."""
    await setup_integration(hass, mock_config_entry)
    entity_ids = [f"binary_sensor.volvo_xc60_{key}" for key in ALL_CLOSED]
    assert all(hass.states.get(e).state == STATE_UNAVAILABLE for e in entity_ids)

    mock_api.push(DataSource.EXTERIOR, locked())
    await hass.async_block_till_done()
    assert all(hass.states.get(e).state == STATE_OFF for e in entity_ids)

    mock_api.push(
        DataSource.EXTERIOR,
        locked(
            front_left_door=OpenStatus.OPEN_STATUS_OPEN,
            rear_right_window=OpenStatus.OPEN_STATUS_AJAR,
            hood=OpenStatus.OPEN_STATUS_UNSPECIFIED,
        ),
    )
    await hass.async_block_till_done()
    assert hass.states.get("binary_sensor.volvo_xc60_front_left_door").state == STATE_ON
    assert hass.states.get("binary_sensor.volvo_xc60_rear_right_window").state == STATE_ON
    assert hass.states.get("binary_sensor.volvo_xc60_hood").state == STATE_UNKNOWN
    assert hass.states.get("binary_sensor.volvo_xc60_tailgate").state == STATE_OFF

    door = hass.states.get("binary_sensor.volvo_xc60_front_left_door")
    window = hass.states.get("binary_sensor.volvo_xc60_rear_right_window")
    tailgate = hass.states.get("binary_sensor.volvo_xc60_tailgate")
    assert door.attributes[ATTR_DEVICE_CLASS] == BinarySensorDeviceClass.DOOR
    assert window.attributes[ATTR_DEVICE_CLASS] == BinarySensorDeviceClass.WINDOW
    assert tailgate.attributes[ATTR_DEVICE_CLASS] == BinarySensorDeviceClass.OPENING


async def test_last_report(
    hass: HomeAssistant, mock_api: StreamHub, mock_config_entry: MockConfigEntry
) -> None:
    """The time of the car's last report, which other states do not change."""
    await setup_integration(hass, mock_config_entry)
    entity_id = "sensor.volvo_xc60_last_report"
    assert hass.states.get(entity_id).state == STATE_UNAVAILABLE

    mock_api.push(DataSource.EXTERIOR, locked())
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).state == STATE_UNKNOWN

    report = locked()
    report.exterior.timestamp.CopyFrom(at(STARTED))
    mock_api.push(DataSource.EXTERIOR, report)
    await hass.async_block_till_done()
    state = hass.states.get(entity_id)
    assert state.state == "2026-01-01T08:00:00+00:00"
    assert state.attributes[ATTR_DEVICE_CLASS] == SensorDeviceClass.TIMESTAMP

    # Air purification reports on its own: the doors are as old as before
    mock_api.push(DataSource.PRE_CLEANING, INTERRUPTED)
    await hass.async_block_till_done()
    assert hass.states.get(entity_id).state == "2026-01-01T08:00:00+00:00"


async def test_fuel(
    hass: HomeAssistant, mock_api: StreamHub, mock_config_entry: MockConfigEntry
) -> None:
    """Fuel amount and range follow the fuel stream."""
    await setup_integration(hass, mock_config_entry)
    mock_api.push(DataSource.FUEL, fuel(42.5, 610))
    await hass.async_block_till_done()

    amount = hass.states.get("sensor.volvo_xc60_fuel_amount")
    assert amount.state == "42.5"
    assert amount.attributes[ATTR_UNIT_OF_MEASUREMENT] == UnitOfVolume.LITERS
    assert amount.attributes[ATTR_DEVICE_CLASS] == SensorDeviceClass.VOLUME_STORAGE
    distance = hass.states.get("sensor.volvo_xc60_distance_to_empty")
    assert distance.state == "610"
    assert distance.attributes[ATTR_UNIT_OF_MEASUREMENT] == UnitOfLength.KILOMETERS


async def test_fuel_without_data(
    hass: HomeAssistant, mock_api: StreamHub, mock_config_entry: MockConfigEntry
) -> None:
    """Empty fuel data is unknown, not 0 L and 0 km."""
    await setup_integration(hass, mock_config_entry)
    mock_api.push(DataSource.FUEL, fuel_pb2.GetFuelResponse(vin=TEST_VIN))
    await hass.async_block_till_done()

    assert hass.states.get("sensor.volvo_xc60_fuel_amount").state == STATE_UNKNOWN
    assert hass.states.get("sensor.volvo_xc60_distance_to_empty").state == STATE_UNKNOWN

    # The same when only one of them is left out
    mock_api.push(DataSource.FUEL, fuel(0, 610))
    await hass.async_block_till_done()
    assert hass.states.get("sensor.volvo_xc60_fuel_amount").state == STATE_UNKNOWN
    assert hass.states.get("sensor.volvo_xc60_distance_to_empty").state == "610"

    mock_api.push(DataSource.FUEL, fuel(42.5, 0))
    await hass.async_block_till_done()
    assert hass.states.get("sensor.volvo_xc60_fuel_amount").state == "42.5"
    assert hass.states.get("sensor.volvo_xc60_distance_to_empty").state == STATE_UNKNOWN


FUEL_LEVEL = "sensor.volvo_xc60_fuel_level"


async def test_fuel_level(
    hass: HomeAssistant, mock_api: StreamHub, mock_config_entry: MockConfigEntry
) -> None:
    """The fuel amount as a share of the tank, here 60 L."""
    await setup_integration(hass, mock_config_entry)
    assert hass.states.get(FUEL_LEVEL).state == STATE_UNAVAILABLE

    for liters, expected in (
        (30, "50.0"),
        (42.5, "70.8"),
        # Filled to the brim
        (61, "100"),
        # Left out of this report: not an empty tank
        (0, STATE_UNKNOWN),
        (6, "10.0"),
    ):
        mock_api.push(DataSource.FUEL, fuel(liters, 0))
        await hass.async_block_till_done()
        assert hass.states.get(FUEL_LEVEL).state == expected, liters

    attributes = hass.states.get(FUEL_LEVEL).attributes
    assert attributes[ATTR_UNIT_OF_MEASUREMENT] == PERCENTAGE
    assert attributes[ATTR_STATE_CLASS] == SensorStateClass.MEASUREMENT
    assert ATTR_DEVICE_CLASS not in attributes


@pytest.mark.parametrize(
    ("capabilities", "amount_shown", "level_shown"),
    [
        (
            parse_capabilities(
                [{"vin": TEST_VIN, "engineType": engine_type, "fuelTankVolume": volume}]
            ),
            amount_shown,
            level_shown,
        )
        for engine_type, volume, amount_shown, level_shown in (
            ("PETROL", 60, True, True),
            ("PETROL_HYBRID", 60, True, True),
            # The table does not say how large the tank is
            ("PETROL", 0, True, False),
            ("PETROL", None, True, False),
            ("ELECTRIC", 60, False, False),
        )
    ],
)
async def test_fuel_level_needs_the_size_of_the_tank(
    hass: HomeAssistant,
    mock_api: StreamHub,
    mock_config_entry: MockConfigEntry,
    amount_shown: bool,
    level_shown: bool,
) -> None:
    """Without it there is only the amount in liters."""
    await setup_integration(hass, mock_config_entry)
    assert (hass.states.get("sensor.volvo_xc60_fuel_amount") is not None) is amount_shown
    assert (hass.states.get(FUEL_LEVEL) is not None) is level_shown


async def test_fuel_level_without_the_table(
    hass: HomeAssistant,
    mock_api: StreamHub,
    mock_capabilities: AsyncMock,
    mock_config_entry: MockConfigEntry,
    entity_registry: er.EntityRegistry,
) -> None:
    """If the table cannot be read this time, the sensor stays and is unknown."""
    await setup_integration(hass, mock_config_entry)
    mock_capabilities.side_effect = ServiceError("capability table: HTTP 500")
    assert await hass.config_entries.async_reload(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    mock_api.push(DataSource.FUEL, fuel(30, 400))
    await hass.async_block_till_done()
    assert entity_registry.async_get(FUEL_LEVEL) is not None
    assert hass.states.get(FUEL_LEVEL).state == STATE_UNKNOWN
    assert hass.states.get("sensor.volvo_xc60_fuel_amount").state == "30.0"


async def test_pre_cleaning_status(
    hass: HomeAssistant, mock_api: StreamHub, mock_config_entry: MockConfigEntry
) -> None:
    """The status follows the car; an interruption stays until the next state."""
    await setup_integration(hass, mock_config_entry)
    assert hass.states.get(STATUS).state == STATE_UNAVAILABLE

    # Never ran: the car sends an empty state
    mock_api.push(DataSource.PRE_CLEANING, purification())
    await hass.async_block_till_done()
    state = hass.states.get(STATUS)
    assert state.state == "off"
    assert state.attributes[ATTR_DEVICE_CLASS] == SensorDeviceClass.ENUM
    assert state.attributes[ATTR_OPTIONS] == [
        "running",
        "starting",
        "off",
        "interrupted",
        "error",
    ]

    for message, expected in (
        (purification(running_status=RunningStatus.RUNNING_STATUS_PENDING), "starting"),
        (RUNNING, "running"),
        (INTERRUPTED, "interrupted"),
        # The stream reopens and sends the same state again
        (INTERRUPTED, "interrupted"),
        (RUNNING, "running"),
        # Stopped by command: no error
        (STOPPED, "off"),
        (
            purification(
                running_status=RunningStatus.RUNNING_STATUS_OFF,
                error=ErrorType.ERROR_TYPE_GENERIC_ERROR,
            ),
            "error",
        ),
    ):
        mock_api.push(DataSource.PRE_CLEANING, message)
        await hass.async_block_till_done()
        assert hass.states.get(STATUS).state == expected, message


async def test_pre_cleaning_end_time(
    hass: HomeAssistant, mock_api: StreamHub, mock_config_entry: MockConfigEntry
) -> None:
    """The end time shows while running, never the end of an earlier run."""
    await setup_integration(hass, mock_config_entry)
    mock_api.push(DataSource.PRE_CLEANING, RUNNING)
    await hass.async_block_till_done()
    state = hass.states.get(END_TIME)
    assert state.state == "2026-01-01T08:05:00+00:00"
    assert state.attributes[ATTR_DEVICE_CLASS] == SensorDeviceClass.TIMESTAMP

    for message in (
        INTERRUPTED,
        STOPPED,
        purification(),
        # Off, but the car left the end time in the state
        purification(ending_at=at(ENDING), running_status=RunningStatus.RUNNING_STATUS_OFF),
        # Running without an end time
        purification(running_status=RunningStatus.RUNNING_STATUS_ON),
    ):
        mock_api.push(DataSource.PRE_CLEANING, message)
        await hass.async_block_till_done()
        assert hass.states.get(END_TIME).state == STATE_UNKNOWN, message


def test_end_time_sensors_stay_apart() -> None:
    """End time sensors of different functions read only their own state."""
    purifier = end_time_description(
        "pre_cleaning",
        DataSource.PRE_CLEANING,
        lambda s: s.running_status == RunningStatus.RUNNING_STATUS_ON,
    )
    engine = end_time_description(
        "engine_remote_start",
        DataSource.ENGINE_REMOTE_START,
        lambda s: s.running_status == EngineRemoteStart.RunningStatus.RUNNING_STATUS_RUNNING,
    )
    assert (purifier.key, purifier.translation_key) == (
        "pre_cleaning_end_time",
        "pre_cleaning_end_time",
    )
    assert (engine.key, engine.translation_key) == (
        "engine_remote_start_end_time",
        "engine_remote_start_end_time",
    )
    assert (purifier.source, engine.source) == (
        DataSource.PRE_CLEANING,
        DataSource.ENGINE_REMOTE_START,
    )

    engine_running = EngineRemoteStart(
        running_status=EngineRemoteStart.RunningStatus.RUNNING_STATUS_RUNNING,
        ending_at=at(ENDING + 600),
    )
    assert engine.value_fn(engine_running).isoformat() == "2026-01-01T08:15:00+00:00"
    assert purifier.value_fn(RUNNING.pre_cleaning).isoformat() == "2026-01-01T08:05:00+00:00"


def test_sensor_keys_are_unique_and_named() -> None:
    """Every sensor has its own key and a name in the translations."""
    descriptions = (*SENSORS, FUEL_LEVEL_DESCRIPTION, READY_TO_UNLOCK_DESCRIPTION)
    keys = [description.key for description in descriptions]
    assert len(keys) == len(set(keys))
    names = json.loads(STRINGS.read_text(encoding="utf-8"))["entity"]["sensor"]
    for description in descriptions:
        assert "name" in names[description.translation_key], description.key
        if description.options:
            assert set(names[description.translation_key]["state"]) == set(
                description.options
            )
