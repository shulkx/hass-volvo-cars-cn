"""Per-car coordinators: the state streams, and the driving journal.

Like the official app, the integration does not poll. Each subscribed source
has one server stream that sends a snapshot when it opens and a push on every
change; the stream runner in api/streams.py reopens it by the rules in
docs/design.md. Snapshots and pushes both replace the source's state here.

Only the driving journal has no stream; its own coordinator reads it.
"""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime
from functools import partial
import logging
from typing import TYPE_CHECKING

from google.protobuf.message import Message

from homeassistant.core import CALLBACK_TYPE, HassJob, HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.event import async_call_later, async_track_point_in_utc_time
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api.account import Vehicle
from .api.capabilities import Capability, VehicleCapabilities
from .api.client import GrpcClient, mask_vin
from .api.commands import VehicleCommands
from .api.errors import AuthenticationError, VolvoError
from .api.proto import exterior_pb2, odometer_pb2, timestamp_pb2
from .api.rest import VehicleRestClient
from .api.services import STATUS_METHODS, DataSource, Host, state_of
from .api.streams import StatusStream
from .api.trips import Trip, async_get_last_trip
from .const import (
    DEFAULT_ENGINE_RUNTIME_MINUTES,
    DISCONNECT_GRACE,
    DOMAIN,
    READY_TO_UNLOCK_MAX,
    TRIP_REFRESH_DELAY,
    TRIP_UPDATE_INTERVAL,
)

if TYPE_CHECKING:
    from . import VolvoConfigEntry

_LOGGER = logging.getLogger(__name__)

# Sources that only some cars have. Not opened if the car lacks the function.
SOURCE_CAPABILITIES: dict[DataSource, Capability] = {
    DataSource.ENGINE_REMOTE_START: Capability.ENGINE_REMOTE_START,
    DataSource.PRE_CLEANING: Capability.AIR_PURIFICATION,
}

type VehicleData = dict[DataSource, Message]

Exterior = exterior_pb2.Exterior
Odometer = odometer_pb2.Odometer


class VolvoVehicleCoordinator(DataUpdateCoordinator[VehicleData]):
    """Holds one car's latest state, fed by its state streams."""

    config_entry: VolvoConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: VolvoConfigEntry,
        client: GrpcClient,
        rest: VehicleRestClient,
        vehicle: Vehicle,
        device_name: str,
        capabilities: VehicleCapabilities,
        *,
        is_new: bool,
    ) -> None:
        """Initialize.

        ``is_new`` tells whether the car has no device yet; see
        async_add_vehicle_entities.
        """
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=f"{DOMAIN} {mask_vin(vehicle.vin)}",
            always_update=True,
        )
        self.vehicle = vehicle
        self.device_name = device_name
        self.capabilities = capabilities
        self.is_new = is_new
        self.commands = VehicleCommands(client, vehicle.vin)
        # Set and restored by the number entity.
        self.engine_runtime_minutes = DEFAULT_ENGINE_RUNTIME_MINUTES
        self.unsupported: set[DataSource] = set()
        # Sources whose stream stopped because the session was lost. Their
        # state is stale until the user signs in again, which reloads the entry.
        self.auth_failed: set[DataSource] = set()
        # Sources whose stream could not be reopened for DISCONNECT_GRACE, and
        # the timers of those that broke more recently.
        self.disconnected: set[DataSource] = set()
        self._cancel_grace: dict[DataSource, CALLBACK_TYPE] = {}
        self.data = {}
        self.streams = {
            source: StatusStream(
                client,
                source,
                vehicle.vin,
                self._async_on_message,
                on_unsupported=self._async_on_unsupported,
                on_auth_failed=partial(self._async_on_auth_failed, source),
                on_disconnected=self._async_on_disconnected,
            )
            for source in DataSource
            if (capability := SOURCE_CAPABILITIES.get(source)) is None
            or capabilities.supports(capability) is not False
        }
        self.trips = VolvoTripCoordinator(hass, config_entry, rest, vehicle)
        self._cancel_trip_refresh: CALLBACK_TYPE | None = None
        self._tasks: list[asyncio.Task[None]] = []
        # Set while the car waits for the tailgate handle after a remote
        # unlock ("ready to unlock"); see async_start_ready_to_unlock.
        self.ready_to_unlock_until: datetime | None = None
        self._ready_to_unlock_since: datetime | None = None
        self._cancel_ready_to_unlock: CALLBACK_TYPE | None = None

    @callback
    def async_start(self) -> None:
        """Open the state streams and read the driving journal in background tasks."""
        for source, stream in self.streams.items():
            self._tasks.append(
                self.config_entry.async_create_background_task(
                    self.hass,
                    stream.async_run(),
                    f"{self.name} {source} stream",
                )
            )
        if self.capabilities.supports(Capability.DRIVING_JOURNAL) is not False:
            self._tasks.append(
                self.config_entry.async_create_background_task(
                    self.hass, self.trips.async_refresh(), f"{self.trips.name} first read"
                )
            )

    async def async_stop(self) -> None:
        """Cancel the state streams and wait until they are closed."""
        self._async_clear_trip_refresh()
        while self._cancel_grace:
            self._cancel_grace.popitem()[1]()
        tasks, self._tasks = self._tasks, []
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    async def async_shutdown(self) -> None:
        """Stop the streams when Home Assistant or the entry shuts down."""
        self._async_clear_ready_to_unlock()
        await self.async_stop()
        await super().async_shutdown()

    @callback
    def async_start_ready_to_unlock(self, until: datetime, since: datetime) -> None:
        """The car waits for the tailgate handle to be pulled until ``until``.

        Some cars answer a remote unlock with "ready to unlock" instead of
        unlocking: whoever pulls the tailgate handle before the deadline (two
        minutes) unlocks the car; otherwise it stays locked. ``since`` is when
        the server confirmed the unlock.

        The window ends at the deadline, or when the car reports its state
        after ``since``: it reports nothing while it waits, then "unlocked"
        when the handle is pulled, or "locked" a few seconds after its own
        deadline. That also ends a window whose deadline is only known as an
        upper bound, e.g. one another app had opened before.
        """
        self._async_clear_ready_to_unlock()
        now = dt_util.utcnow()
        until = min(until, now + READY_TO_UNLOCK_MAX)
        if until > now:
            self.ready_to_unlock_until = until
            self._ready_to_unlock_since = since
            self._cancel_ready_to_unlock = async_track_point_in_utc_time(
                self.hass, self._async_ready_to_unlock_expired, until
            )
        self.async_update_listeners()

    @callback
    def _async_ready_to_unlock_expired(self, _now: datetime) -> None:
        self._cancel_ready_to_unlock = None
        self._async_clear_ready_to_unlock()
        _LOGGER.debug("%s: ready-to-unlock window ended", self.name)
        self.async_update_listeners()

    @callback
    def _async_clear_ready_to_unlock(self) -> None:
        if self._cancel_ready_to_unlock is not None:
            self._cancel_ready_to_unlock()
            self._cancel_ready_to_unlock = None
        self.ready_to_unlock_until = None
        self._ready_to_unlock_since = None

    def _ends_ready_to_unlock(self, exterior: Exterior) -> bool:
        """Whether this exterior state shows the ready-to-unlock window is over."""
        if exterior.central_lock == Exterior.LockStatus.LOCK_STATUS_UNLOCKED:
            return True  # the tailgate handle was pulled
        # A snapshot of a reopened stream carries the time of an older report.
        return (
            self._ready_to_unlock_since is not None
            and exterior.HasField("timestamp")
            and _car_time(exterior.timestamp) >= self._ready_to_unlock_since
        )

    async def _async_update_data(self) -> VehicleData:
        """Return the pushed state; there is nothing to poll."""
        return self.data

    def has_state(self, source: DataSource) -> bool:
        """Whether current state for this source is available.

        False before the first message, when the car does not support the
        source, after its stream stopped on a lost session, and when it could
        not be reopened for DISCONNECT_GRACE. Until then the last state stays
        available while a stream reconnects.
        """
        return source in self.data and self._is_connected(source)

    def _is_connected(self, source: DataSource) -> bool:
        return (
            source not in self.unsupported
            and source not in self.auth_failed
            and source not in self.disconnected
        )

    @property
    def is_connected(self) -> bool:
        """Whether commands can reach their server: any of its streams works."""
        return any(
            self._is_connected(source)
            for source in self.streams
            if STATUS_METHODS[source].host is Host.STATUS
        )

    def _has_disconnected(self, host: Host) -> bool:
        return any(STATUS_METHODS[source].host is host for source in self.disconnected)

    @callback
    def _async_on_message(self, source: DataSource, message: Message) -> None:
        state = state_of(message)
        self._async_on_connected(source)
        if (
            isinstance(state, Exterior)
            and self.ready_to_unlock_until is not None
            and self._ends_ready_to_unlock(state)
        ):
            self._async_clear_ready_to_unlock()
        if isinstance(state, Odometer):
            self._async_on_odometer(state)
        self.async_set_updated_data({**self.data, source: state})

    @callback
    def _async_on_odometer(self, odometer: Odometer) -> None:
        """Read the driving journal soon after the car reports it has been driven."""
        previous = self.data.get(DataSource.ODOMETER)
        if (
            # The journal is read at startup anyway
            not isinstance(previous, Odometer)
            or previous.odometer_meters == odometer.odometer_meters
            or self.capabilities.supports(Capability.DRIVING_JOURNAL) is False
        ):
            return
        self._async_clear_trip_refresh()
        self._cancel_trip_refresh = async_call_later(
            self.hass,
            TRIP_REFRESH_DELAY,
            HassJob(self._async_refresh_trips, cancel_on_shutdown=True),
        )

    @callback
    def _async_refresh_trips(self, _now: datetime) -> None:
        self._cancel_trip_refresh = None
        # A task of the entry, so that unloading cancels it
        self.config_entry.async_create_background_task(
            self.hass, self.trips.async_refresh(), f"{self.trips.name} after a drive"
        )

    @callback
    def _async_clear_trip_refresh(self) -> None:
        if self._cancel_trip_refresh is not None:
            self._cancel_trip_refresh()
            self._cancel_trip_refresh = None

    @callback
    def _async_on_disconnected(self, source: DataSource) -> None:
        """The stream broke. Give it some time before its state counts as lost."""
        if source not in self.disconnected and source not in self._cancel_grace:
            self._cancel_grace[source] = async_call_later(
                self.hass, DISCONNECT_GRACE, partial(self._async_grace_over, source)
            )

    @callback
    def _async_grace_over(self, source: DataSource, _now: datetime) -> None:
        del self._cancel_grace[source]
        host = STATUS_METHODS[source].host
        if not self._has_disconnected(host):  # log once per server, not per source
            stats = self.streams[source].stats
            _LOGGER.info(
                "%s: no connection to the %s server for %s minutes, entities become"
                " unavailable (%s: %s)",
                self.name,
                host.name.lower(),
                DISCONNECT_GRACE // 60,
                source,
                stats.last_error or stats.last_end,
            )
        self.disconnected.add(source)
        self.async_update_listeners()

    @callback
    def _async_on_connected(self, source: DataSource) -> None:
        """The server answered for this source."""
        if (cancel := self._cancel_grace.pop(source, None)) is not None:
            cancel()
        if source in self.disconnected:
            self.disconnected.remove(source)
            host = STATUS_METHODS[source].host
            if not self._has_disconnected(host):
                _LOGGER.info(
                    "%s: connected to the %s server again", self.name, host.name.lower()
                )

    @callback
    def _async_on_unsupported(self, source: DataSource) -> None:
        self._async_on_connected(source)
        self.unsupported.add(source)
        self.async_update_listeners()

    @callback
    def _async_on_auth_failed(
        self, source: DataSource, err: AuthenticationError
    ) -> None:
        self._async_on_connected(source)
        if not self.auth_failed:  # log once, not for every source
            _LOGGER.warning("%s: the login is no longer valid: %s", self.name, err)
        self.auth_failed.add(source)
        self.async_update_listeners()
        self.config_entry.async_start_reauth(self.hass)


class VolvoTripCoordinator(DataUpdateCoordinator[Trip | None]):
    """Reads one car's last trip from the driving journal.

    The data is None while the journal is empty.
    """

    config_entry: VolvoConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: VolvoConfigEntry,
        rest: VehicleRestClient,
        vehicle: Vehicle,
    ) -> None:
        """Initialize."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=f"{DOMAIN} {mask_vin(vehicle.vin)} driving journal",
            update_interval=TRIP_UPDATE_INTERVAL,
        )
        self._rest = rest
        self._vin = vehicle.vin
        # Whether the journal has been read once; until then the entities are
        # unavailable.
        self.has_read = False

    async def _async_update_data(self) -> Trip | None:
        """Read the trip that ended last."""
        try:
            trip = await async_get_last_trip(self._rest, self._vin)
        except AuthenticationError as err:
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN, translation_key="auth_failed"
            ) from err
        except VolvoError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="cannot_connect",
                translation_placeholders={"error": str(err)},
            ) from err
        self.has_read = True
        return trip


def _car_time(timestamp: timestamp_pb2.Timestamp) -> datetime:
    """A time the car reported."""
    return datetime.fromtimestamp(timestamp.seconds + timestamp.nanos / 1e9, UTC)
