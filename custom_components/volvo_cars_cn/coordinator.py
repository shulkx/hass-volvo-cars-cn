"""Per-car coordinator: keeps the state streams open and holds the latest state.

Like the official app, the integration does not poll. Each subscribed source
has one server stream that sends a snapshot when it opens and a push on every
change; the stream runner in api/streams.py reopens it by the rules in
docs/design.md. Snapshots and pushes both replace the source's state here.
"""

from __future__ import annotations

import asyncio
from functools import partial
import logging
from typing import TYPE_CHECKING

from google.protobuf.message import Message

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from .api.account import Vehicle
from .api.client import GrpcClient, mask_vin
from .api.commands import VehicleCommands
from .api.errors import AuthenticationError
from .api.services import DataSource, state_of
from .api.streams import StatusStream
from .const import DOMAIN

if TYPE_CHECKING:
    from . import VolvoConfigEntry

_LOGGER = logging.getLogger(__name__)

# The sources this version's entities use. More follow with more entities.
SUBSCRIBED_SOURCES: tuple[DataSource, ...] = (
    DataSource.EXTERIOR,
    DataSource.FUEL,
    DataSource.PRE_CLEANING,
)

type VehicleData = dict[DataSource, Message]


class VolvoVehicleCoordinator(DataUpdateCoordinator[VehicleData]):
    """Holds one car's latest state, fed by its state streams."""

    config_entry: VolvoConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: VolvoConfigEntry,
        client: GrpcClient,
        vehicle: Vehicle,
        device_name: str,
    ) -> None:
        """Initialize."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=f"{DOMAIN} {mask_vin(vehicle.vin)}",
            always_update=True,
        )
        self.vehicle = vehicle
        self.device_name = device_name
        self.commands = VehicleCommands(client, vehicle.vin)
        self.unsupported: set[DataSource] = set()
        # Sources whose stream stopped because the session was lost. Their
        # state is stale until the user signs in again, which reloads the entry.
        self.auth_failed: set[DataSource] = set()
        self.data = {}
        self.streams = {
            source: StatusStream(
                client,
                source,
                vehicle.vin,
                self._async_on_message,
                on_unsupported=self._async_on_unsupported,
                on_auth_failed=partial(self._async_on_auth_failed, source),
            )
            for source in SUBSCRIBED_SOURCES
        }
        self._tasks: list[asyncio.Task[None]] = []

    @callback
    def async_start(self) -> None:
        """Open the state streams in background tasks."""
        for source, stream in self.streams.items():
            self._tasks.append(
                self.config_entry.async_create_background_task(
                    self.hass,
                    stream.async_run(),
                    f"{self.name} {source} stream",
                )
            )

    async def async_stop(self) -> None:
        """Cancel the state streams and wait until they are closed."""
        tasks, self._tasks = self._tasks, []
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    async def async_shutdown(self) -> None:
        """Stop the streams when Home Assistant or the entry shuts down."""
        await self.async_stop()
        await super().async_shutdown()

    async def _async_update_data(self) -> VehicleData:
        """Return the pushed state; there is nothing to poll."""
        return self.data

    def has_state(self, source: DataSource) -> bool:
        """Whether current state for this source is available.

        False before the first message, when the car does not support the
        source, and after its stream stopped on a lost session. While a
        stream reconnects, the last state stays available.
        """
        return (
            source in self.data
            and source not in self.unsupported
            and source not in self.auth_failed
        )

    @callback
    def _async_on_message(self, source: DataSource, message: Message) -> None:
        self.async_set_updated_data({**self.data, source: state_of(message)})

    @callback
    def _async_on_unsupported(self, source: DataSource) -> None:
        self.unsupported.add(source)
        self.async_update_listeners()

    @callback
    def _async_on_auth_failed(
        self, source: DataSource, err: AuthenticationError
    ) -> None:
        self.auth_failed.add(source)
        self.async_update_listeners()
        self.config_entry.async_start_reauth(self.hass)
