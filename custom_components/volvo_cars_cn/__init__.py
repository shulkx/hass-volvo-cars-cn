"""The Volvo Cars CN integration."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import logging

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_time_interval

from .api.account import AccountClient, Vehicle
from .api.auth import IamClient, TokenManager, TokenSet
from .api.capabilities import VehicleCapabilities, async_get_capabilities
from .api.client import GrpcClient, mask_vin
from .api.errors import AuthenticationError, ServiceError, VolvoError
from .api.rest import VehicleRestClient
from .const import (
    CONF_TOKENS,
    CONF_VEHICLE_NAMES,
    DOMAIN,
    PLATFORMS,
    VEHICLE_LIST_INTERVAL,
)
from .helpers import async_get_device_id
from .coordinator import VolvoVehicleCoordinator

_LOGGER = logging.getLogger(__name__)


@dataclass
class VolvoRuntimeData:
    """Objects of one account (config entry)."""

    client: GrpcClient
    tokens: TokenManager
    coordinators: dict[str, VolvoVehicleCoordinator]


type VolvoConfigEntry = ConfigEntry[VolvoRuntimeData]


async def async_setup_entry(hass: HomeAssistant, entry: VolvoConfigEntry) -> bool:
    """Set up the cars of one account."""
    session = async_get_clientsession(hass)
    iam = IamClient(session, device_id=await async_get_device_id(hass))

    @callback
    def _async_save_tokens(tokens: TokenSet) -> None:
        hass.config_entries.async_update_entry(
            entry, data={**entry.data, CONF_TOKENS: tokens.as_dict()}
        )

    tokens = TokenManager(
        iam, TokenSet.from_dict(entry.data[CONF_TOKENS]), on_refresh=_async_save_tokens
    )
    client = GrpcClient(tokens)
    rest = VehicleRestClient(session, tokens)
    account = AccountClient(iam, tokens, client)

    try:
        # Like the official app on a cold start: refresh the tokens first,
        # whatever their age.
        await tokens.async_force_refresh()
        vehicles = await account.async_get_vehicles()
        names = {
            vehicle.vin: await _async_device_name(hass, entry, account, vehicle)
            for vehicle in vehicles
        }
        capabilities = await _async_capabilities(rest)
    except AuthenticationError as err:
        await client.async_close()
        raise ConfigEntryAuthFailed(
            translation_domain=DOMAIN, translation_key="auth_failed"
        ) from err
    except VolvoError as err:
        await client.async_close()
        raise ConfigEntryNotReady(
            translation_domain=DOMAIN,
            translation_key="cannot_connect",
            translation_placeholders={"error": str(err)},
        ) from err
    if not vehicles:
        # Possibly a glitch in the car list: keep the devices and try again.
        await client.async_close()
        raise ConfigEntryNotReady(translation_domain=DOMAIN, translation_key="no_vehicles")

    registry = dr.async_get(hass)
    coordinators = {
        vehicle.vin: VolvoVehicleCoordinator(
            hass,
            entry,
            client,
            rest,
            vehicle,
            names[vehicle.vin],
            capabilities.get(vehicle.vin, VehicleCapabilities()),
            is_new=registry.async_get_device_by_identifier(
                (DOMAIN, vehicle.vin), entry.entry_id
            )
            is None,
        )
        for vehicle in vehicles
    }
    entry.runtime_data = VolvoRuntimeData(client, tokens, coordinators)
    _async_remove_stale_devices(hass, entry, set(coordinators))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    for coordinator in coordinators.values():
        coordinator.async_start()
    entry.async_on_unload(_async_watch_vehicle_list(hass, entry, account))
    return True


@callback
def _async_watch_vehicle_list(
    hass: HomeAssistant, entry: VolvoConfigEntry, account: AccountClient
) -> CALLBACK_TYPE:
    """Reload the entry when a car was added to the account or removed from it.

    Setting up again adds the new car and removes the device of the old one.
    That device takes its history and its HomeKit accessory with it, and a
    missing car may be a glitch, so nothing happens until every missing car has
    been missing twice in a row; a new car waits for that, too. If all cars are
    gone, setting up fails and keeps the devices, which the user can delete.
    """
    missing_before: set[str] = set()

    async def _async_check() -> None:
        nonlocal missing_before
        try:
            listed = {vehicle.vin for vehicle in await account.async_get_vehicles()}
        except AuthenticationError:
            entry.async_start_reauth(hass)
            return
        except VolvoError as err:
            _LOGGER.debug("Cannot check for new cars: %s", err)
            return
        known = set(entry.runtime_data.coordinators)
        missing = known - listed
        if listed != known and missing <= missing_before:
            _LOGGER.info("The cars of the account changed, reloading")
            hass.config_entries.async_schedule_reload(entry.entry_id)
        missing_before = missing

    @callback
    def _async_start_check(_now: datetime) -> None:
        entry.async_create_background_task(hass, _async_check(), f"{DOMAIN} car list")

    return async_track_time_interval(
        hass, _async_start_check, VEHICLE_LIST_INTERVAL, cancel_on_shutdown=True
    )


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: VolvoConfigEntry, device: dr.DeviceEntry
) -> bool:
    """Let the user delete a car that is no longer on the account.

    That is only needed for the last car: the device stays while the car list
    is empty, since that may be a glitch.
    """
    if entry.state is ConfigEntryState.LOADED:
        return not any(
            (DOMAIN, vin) in device.identifiers for vin in entry.runtime_data.coordinators
        )
    return entry.error_reason_translation_key == "no_vehicles"


async def async_unload_entry(hass: HomeAssistant, entry: VolvoConfigEntry) -> bool:
    """Unload: stop the streams and close the channels."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        for coordinator in entry.runtime_data.coordinators.values():
            await coordinator.async_stop()
        await entry.runtime_data.client.async_close()
    return unload_ok


async def _async_capabilities(rest: VehicleRestClient) -> dict[str, VehicleCapabilities]:
    """What each car can do, by VIN. Empty if the table cannot be read.

    The state streams and commands work without the table, so a failure must
    not keep the integration from loading.
    """
    try:
        return await async_get_capabilities(rest)
    except AuthenticationError:
        raise
    except VolvoError as err:
        _LOGGER.warning("Cannot read what the cars support, showing the known entities: %s", err)
        return {}


async def _async_device_name(
    hass: HomeAssistant, entry: VolvoConfigEntry, account: AccountClient, vehicle: Vehicle
) -> str:
    """Name chosen in the config flow, else the app nickname, else brand and series.

    If the nickname cannot be read, the device keeps its current name.
    """
    names: dict[str, str] = entry.data.get(CONF_VEHICLE_NAMES, {})
    if name := names.get(vehicle.vin):
        return name
    try:
        nickname = await account.async_get_nickname(vehicle.vin)
    except ServiceError as err:
        _LOGGER.debug("Cannot read the nickname of %s: %s", mask_vin(vehicle.vin), err)
        device = dr.async_get(hass).async_get_device_by_identifier(
            (DOMAIN, vehicle.vin), entry.entry_id
        )
        if device is not None and device.name:
            return device.name
        return vehicle.default_name
    return nickname or vehicle.default_name


@callback
def _async_remove_stale_devices(
    hass: HomeAssistant, entry: VolvoConfigEntry, vins: set[str]
) -> None:
    """Remove the devices of cars no longer bound to the account."""
    registry = dr.async_get(hass)
    for device in dr.async_entries_for_config_entry(registry, entry.entry_id):
        device_vins = {key for domain, key in device.identifiers if domain == DOMAIN}
        if device_vins and device_vins.isdisjoint(vins):
            _LOGGER.debug(
                "Removing device of %s", ", ".join(mask_vin(vin) for vin in device_vins)
            )
            registry.async_remove_device(device.id)
