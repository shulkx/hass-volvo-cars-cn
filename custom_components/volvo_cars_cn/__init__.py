"""The Volvo Cars CN integration."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api.account import AccountClient
from .api.auth import IamClient, TokenManager, TokenSet
from .api.client import GrpcClient
from .api.rest import VehicleRestClient
from .const import CONF_TOKENS, PLATFORMS
from .coordinator import VolvoAccountCoordinator
from .helpers import async_get_device_id


@dataclass
class VolvoRuntimeData:
    """Objects of one account (config entry)."""

    tokens: TokenManager
    account: VolvoAccountCoordinator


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
    entry.async_on_unload(client.async_close)
    account = VolvoAccountCoordinator(
        hass,
        entry,
        tokens,
        client,
        VehicleRestClient(session, tokens),
        AccountClient(iam, tokens, client),
    )
    await account.async_config_entry_first_refresh()
    entry.runtime_data = VolvoRuntimeData(tokens, account)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    @callback
    def _async_start_vehicles() -> None:
        """Open the streams of new cars, once the platforms have their entities."""
        for vehicle in account.data.values():
            vehicle.async_start()

    _async_start_vehicles()
    entry.async_on_unload(account.async_add_listener(_async_start_vehicles))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: VolvoConfigEntry) -> bool:
    """Unload: stop the streams; the gRPC client closes after that."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        for vehicle in entry.runtime_data.account.data.values():
            await vehicle.async_stop()
    return unload_ok
