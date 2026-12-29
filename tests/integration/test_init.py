"""Tests for setting up and unloading the integration."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.volvo_cars_cn.api.account import Vehicle
from custom_components.volvo_cars_cn.api.auth import TokenSet
from custom_components.volvo_cars_cn.api.errors import (
    AuthenticationError,
    CannotConnectError,
    ServiceError,
)
from custom_components.volvo_cars_cn.api.services import DataSource
from custom_components.volvo_cars_cn.const import (
    CONF_PHONE,
    CONF_TOKENS,
    CONF_VEHICLE_NAMES,
    DOMAIN,
)
from homeassistant.components.lock import LockState
from homeassistant.config_entries import (
    SOURCE_REAUTH,
    SOURCE_RECONFIGURE,
    ConfigEntryState,
)
from homeassistant.const import ATTR_ENTITY_ID, CONF_PASSWORD, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.setup import async_setup_component

from .conftest import TEST_TOKENS, TEST_VIN, StreamHub, fuel, locked, setup_integration


async def test_setup_and_unload(
    hass: HomeAssistant,
    mock_api: StreamHub,
    mock_grpc: MagicMock,
    mock_config_entry: MockConfigEntry,
    device_registry: dr.DeviceRegistry,
) -> None:
    """Setup opens one stream per source; unload cancels them and closes the channels."""
    await setup_integration(hass, mock_config_entry)

    assert mock_config_entry.state is ConfigEntryState.LOADED
    streams = [mock_api.get(source) for source in DataSource]
    assert len(mock_api.streams) == len(streams)
    assert all(stream.running for stream in streams)
    device = device_registry.async_get_device_by_identifier((DOMAIN, TEST_VIN), mock_config_entry.entry_id)
    assert device is not None
    assert device.name == "Volvo XC60"
    assert device.manufacturer == "Volvo"
    assert device.model == "XC60"
    assert device.serial_number is None

    assert await hass.config_entries.async_unload(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert mock_config_entry.state is ConfigEntryState.NOT_LOADED
    assert all(stream.cancelled and not stream.running for stream in streams)
    mock_grpc.async_close.assert_awaited_once()


@pytest.mark.parametrize("nicknames", [{TEST_VIN: "小白"}])
async def test_device_named_after_nickname(
    hass: HomeAssistant,
    mock_api: StreamHub,
    mock_config_entry: MockConfigEntry,
    device_registry: dr.DeviceRegistry,
    entity_registry: er.EntityRegistry,
) -> None:
    """The nickname from the official app names the device and the entity IDs."""
    await setup_integration(hass, mock_config_entry)

    device = device_registry.async_get_device_by_identifier((DOMAIN, TEST_VIN), mock_config_entry.entry_id)
    assert device is not None
    assert device.name == "小白"
    assert entity_registry.async_get_entity_id("lock", DOMAIN, f"{TEST_VIN}_lock") == (
        "lock.xiao_bai_lock"
    )


@pytest.mark.parametrize("nicknames", [{TEST_VIN: "小白"}])
async def test_device_named_in_config_flow(
    hass: HomeAssistant,
    mock_api: StreamHub,
    mock_account: MagicMock,
    device_registry: dr.DeviceRegistry,
) -> None:
    """A name chosen in the config flow wins over the nickname."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id="account-1",
        data={
            "phone": "008613800138000",
            CONF_TOKENS: {"access_token": "a", "refresh_token": "r"},
            CONF_VEHICLE_NAMES: {TEST_VIN: "Work car"},
        },
    )
    await setup_integration(hass, entry)

    device = device_registry.async_get_device_by_identifier((DOMAIN, TEST_VIN), entry.entry_id)
    assert device is not None
    assert device.name == "Work car"
    mock_account.async_get_nickname.assert_not_awaited()


async def test_setup_auth_failed(
    hass: HomeAssistant,
    mock_api: StreamHub,
    mock_account: MagicMock,
    mock_grpc: MagicMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """A revoked session starts reauthentication."""
    mock_account.async_get_vehicles.side_effect = AuthenticationError("revoked")
    await setup_integration(hass, mock_config_entry)

    assert mock_config_entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress()
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]
    mock_grpc.async_close.assert_awaited_once()


async def test_setup_retry(
    hass: HomeAssistant,
    mock_api: StreamHub,
    mock_account: MagicMock,
    mock_grpc: MagicMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """A network problem retries the setup later."""
    mock_account.async_get_vehicles.side_effect = CannotConnectError("down")
    await setup_integration(hass, mock_config_entry)

    assert mock_config_entry.state is ConfigEntryState.SETUP_RETRY
    mock_grpc.async_close.assert_awaited_once()


async def test_setup_refreshes_the_tokens_first(
    hass: HomeAssistant,
    mock_api: StreamHub,
    mock_iam: MagicMock,
    mock_account: MagicMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Like the app on a cold start: refresh before reading the cars, and save
    the new tokens, so they survive a restart."""
    order: list[str] = []
    refreshed = mock_iam.async_refresh.return_value
    vehicles = mock_account.async_get_vehicles.return_value

    async def refresh(tokens: TokenSet) -> TokenSet:
        order.append("refresh")
        return refreshed

    async def get_vehicles() -> list[Vehicle]:
        order.append("cars")
        return vehicles

    mock_iam.async_refresh.side_effect = refresh
    mock_account.async_get_vehicles.side_effect = get_vehicles

    await setup_integration(hass, mock_config_entry)

    assert mock_config_entry.state is ConfigEntryState.LOADED
    assert order == ["refresh", "cars"]
    mock_iam.async_refresh.assert_awaited_once_with(TEST_TOKENS)
    assert mock_config_entry.data[CONF_TOKENS] == {
        "access_token": "access2",
        "refresh_token": "refresh2",
        "global_access_token": "global2",
        "jwt_token": None,
    }


async def test_setup_with_a_revoked_session_starts_reauth(
    hass: HomeAssistant,
    mock_api: StreamHub,
    mock_iam: MagicMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """The startup refresh answers HTTP 424 when the phone app logged in again."""
    mock_iam.async_refresh.side_effect = AuthenticationError("424")

    await setup_integration(hass, mock_config_entry)

    assert mock_config_entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress()
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]


async def test_refreshed_tokens_are_saved(
    hass: HomeAssistant, mock_api: StreamHub, mock_config_entry: MockConfigEntry
) -> None:
    """New tokens survive a restart."""
    await setup_integration(hass, mock_config_entry)

    await mock_config_entry.runtime_data.tokens.async_force_refresh()

    assert mock_config_entry.data[CONF_TOKENS] == {
        "access_token": "access2",
        "refresh_token": "refresh2",
        "global_access_token": "global2",
        "jwt_token": None,
    }


async def test_stream_auth_failure_starts_reauth(
    hass: HomeAssistant, mock_api: StreamHub, mock_config_entry: MockConfigEntry
) -> None:
    """A stream that loses the session asks the user to log in again.

    Its entities become unavailable, since their state can no longer update;
    other sources keep their state.
    """
    await setup_integration(hass, mock_config_entry)
    mock_api.push(DataSource.FUEL, fuel(40, 500))
    mock_api.push(DataSource.EXTERIOR, locked())
    await hass.async_block_till_done()

    mock_api.get(DataSource.FUEL).on_auth_failed(AuthenticationError("revoked"))
    await hass.async_block_till_done()

    flows = hass.config_entries.flow.async_progress()
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]
    assert hass.states.get("sensor.volvo_xc60_fuel_amount").state == STATE_UNAVAILABLE
    assert hass.states.get("lock.volvo_xc60_lock").state == LockState.LOCKED


async def test_session_lost_while_reconfiguring(
    hass: HomeAssistant, mock_api: StreamHub, mock_config_entry: MockConfigEntry
) -> None:
    """Home Assistant asks for the password once the user closes the dialog."""
    await setup_integration(hass, mock_config_entry)
    flows = hass.config_entries.flow

    # Closing the dialog while all is well asks for nothing
    result = await mock_config_entry.start_reconfigure_flow(hass)
    flows.async_abort(result["flow_id"])
    await hass.async_block_till_done()
    assert flows.async_progress() == []

    result = await mock_config_entry.start_reconfigure_flow(hass)
    mock_api.get(DataSource.FUEL).on_auth_failed(AuthenticationError("revoked"))
    await hass.async_block_till_done()
    assert [flow["context"]["source"] for flow in flows.async_progress()] == [
        SOURCE_RECONFIGURE
    ]

    flows.async_abort(result["flow_id"])
    await hass.async_block_till_done()
    assert [flow["context"]["source"] for flow in flows.async_progress()] == [SOURCE_REAUTH]


async def test_reconfigure_after_the_session_was_lost(
    hass: HomeAssistant, mock_api: StreamHub, mock_config_entry: MockConfigEntry
) -> None:
    """The same phone number with a new password: loaded again, nothing to ask."""
    await setup_integration(hass, mock_config_entry)
    result = await mock_config_entry.start_reconfigure_flow(hass)
    mock_api.get(DataSource.FUEL).on_auth_failed(AuthenticationError("revoked"))

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PHONE: "13800138000", CONF_PASSWORD: "new"}
    )
    await hass.async_block_till_done()

    assert result["reason"] == "reconfigure_successful"
    assert hass.config_entries.flow.async_progress() == []
    assert mock_config_entry.state is ConfigEntryState.LOADED
    mock_api.push(DataSource.FUEL, fuel(40, 500))
    await hass.async_block_till_done()
    assert hass.states.get("sensor.volvo_xc60_fuel_amount").state == "40.0"


async def test_unsupported_source(
    hass: HomeAssistant, mock_api: StreamHub, mock_config_entry: MockConfigEntry
) -> None:
    """Entities of a source the car does not support become unavailable."""
    await setup_integration(hass, mock_config_entry)
    mock_api.push(DataSource.FUEL, fuel(40, 500))
    await hass.async_block_till_done()
    assert hass.states.get("sensor.volvo_xc60_fuel_amount").state == "40.0"

    mock_api.get(DataSource.FUEL).on_unsupported(DataSource.FUEL)
    await hass.async_block_till_done()

    assert hass.states.get("sensor.volvo_xc60_fuel_amount").state == STATE_UNAVAILABLE


async def test_stale_device_removed(
    hass: HomeAssistant,
    mock_api: StreamHub,
    mock_config_entry: MockConfigEntry,
    device_registry: dr.DeviceRegistry,
) -> None:
    """A car no longer bound to the account loses its device."""
    mock_config_entry.add_to_hass(hass)
    old = device_registry.async_get_or_create(
        config_entry_id=mock_config_entry.entry_id,
        identifiers={(DOMAIN, "TESTVIN0000000009")},
    )

    await setup_integration(hass, mock_config_entry)

    assert device_registry.async_get(old.id) is None
    assert device_registry.async_get_device_by_identifier((DOMAIN, TEST_VIN), mock_config_entry.entry_id) is not None


async def test_update_entity_does_not_poll(
    hass: HomeAssistant, mock_api: StreamHub, mock_config_entry: MockConfigEntry
) -> None:
    """homeassistant.update_entity keeps the pushed state; there is nothing to poll."""
    await setup_integration(hass, mock_config_entry)
    await async_setup_component(hass, "homeassistant", {})
    mock_api.push(DataSource.FUEL, fuel(40, 500))
    await hass.async_block_till_done()

    await hass.services.async_call(
        "homeassistant",
        "update_entity",
        {ATTR_ENTITY_ID: "sensor.volvo_xc60_fuel_amount"},
        blocking=True,
    )

    assert hass.states.get("sensor.volvo_xc60_fuel_amount").state == "40.0"


async def test_other_domains_devices_are_kept(
    hass: HomeAssistant,
    mock_api: StreamHub,
    mock_config_entry: MockConfigEntry,
    device_registry: dr.DeviceRegistry,
) -> None:
    """Only devices identified by a VIN of this integration are cleaned up."""
    mock_config_entry.add_to_hass(hass)
    other = device_registry.async_get_or_create(
        config_entry_id=mock_config_entry.entry_id,
        identifiers={("other_domain", "x")},
    )

    await setup_integration(hass, mock_config_entry)

    assert device_registry.async_get(other.id) is not None


@pytest.mark.usefixtures("mock_api")
async def test_empty_car_list_keeps_devices(
    hass: HomeAssistant,
    mock_account: MagicMock,
    mock_grpc: MagicMock,
    mock_config_entry: MockConfigEntry,
    device_registry: dr.DeviceRegistry,
) -> None:
    """An empty car list is retried instead of removing every device."""
    await setup_integration(hass, mock_config_entry)
    mock_account.async_get_vehicles.return_value = []

    await hass.config_entries.async_reload(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert mock_config_entry.state is ConfigEntryState.SETUP_RETRY
    assert mock_config_entry.reason == "No cars are bound to this account. Home Assistant will try again"
    assert device_registry.async_get_device_by_identifier(
        (DOMAIN, TEST_VIN), mock_config_entry.entry_id
    )
    assert mock_grpc.async_close.await_count == 2  # unload, then the failed setup


@pytest.mark.parametrize("nicknames", [{TEST_VIN: "小白"}])
async def test_nickname_failure_keeps_device_name(
    hass: HomeAssistant,
    mock_api: StreamHub,
    mock_account: MagicMock,
    mock_config_entry: MockConfigEntry,
    device_registry: dr.DeviceRegistry,
) -> None:
    """If the nickname cannot be read, the device keeps its name."""
    await setup_integration(hass, mock_config_entry)
    mock_account.async_get_nickname.side_effect = ServiceError("down")

    await hass.config_entries.async_reload(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert mock_config_entry.state is ConfigEntryState.LOADED
    device = device_registry.async_get_device_by_identifier(
        (DOMAIN, TEST_VIN), mock_config_entry.entry_id
    )
    assert device is not None
    assert device.name == "小白"


async def test_nickname_failure_on_first_setup(
    hass: HomeAssistant,
    mock_api: StreamHub,
    mock_account: MagicMock,
    mock_config_entry: MockConfigEntry,
    device_registry: dr.DeviceRegistry,
) -> None:
    """Without a device yet, a failed nickname lookup uses brand and series."""
    mock_account.async_get_nickname.side_effect = ServiceError("down")
    await setup_integration(hass, mock_config_entry)

    device = device_registry.async_get_device_by_identifier(
        (DOMAIN, TEST_VIN), mock_config_entry.entry_id
    )
    assert device is not None
    assert device.name == "Volvo XC60"
