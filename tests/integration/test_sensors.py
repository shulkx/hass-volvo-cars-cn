"""Tests for the binary sensors and sensors."""

from __future__ import annotations

from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.volvo_cars_cn.api.proto import exterior_pb2, fuel_pb2
from custom_components.volvo_cars_cn.api.services import DataSource
from homeassistant.components.binary_sensor import BinarySensorDeviceClass
from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.const import (
    ATTR_DEVICE_CLASS,
    ATTR_UNIT_OF_MEASUREMENT,
    STATE_OFF,
    STATE_ON,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    UnitOfLength,
    UnitOfVolume,
)
from homeassistant.core import HomeAssistant

from .conftest import TEST_VIN, ALL_CLOSED, StreamHub, fuel, locked, setup_integration

OpenStatus = exterior_pb2.Exterior.OpenStatus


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
