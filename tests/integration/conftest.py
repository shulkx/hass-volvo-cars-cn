"""Fixtures for the integration tests.

The API layer (custom_components/volvo_cars_cn/api) is replaced by fakes at
the points where the integration uses it, like a library would be. All data
here is made up.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Generator
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

from google.protobuf.message import Message
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.volvo_cars_cn.api.account import Vehicle
from custom_components.volvo_cars_cn.api.auth import LoginResult, TokenSet
from custom_components.volvo_cars_cn.api.capabilities import (
    Capability,
    VehicleCapabilities,
)
from custom_components.volvo_cars_cn.api.commands import CommandResult
from custom_components.volvo_cars_cn.api.errors import AuthenticationError
from custom_components.volvo_cars_cn.api.proto import (
    battery_pb2,
    engine_remote_start_pb2,
    exterior_pb2,
    fuel_pb2,
    parking_climatization_pb2,
    pre_cleaning_pb2,
    timestamp_pb2,
)
from custom_components.volvo_cars_cn.api.services import DataSource
from custom_components.volvo_cars_cn.api.streams import StreamState, StreamStats
from custom_components.volvo_cars_cn.api.trips import Trip
from custom_components.volvo_cars_cn.const import (
    CONF_PHONE,
    CONF_TOKENS,
    CONF_VEHICLE_NAMES,
    DOMAIN,
)
from homeassistant.core import HomeAssistant

TEST_VIN = "TESTVIN0000000001"
TEST_VIN_2 = "TESTVIN0000000002"
TEST_PHONE = "008613800138000"
TEST_ACCOUNT_ID = "account-1"
TEST_TOKENS = TokenSet("access", "refresh", "global")

Exterior = exterior_pb2.Exterior


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Load custom_components/volvo_cars_cn."""


@pytest.fixture
def mock_config_entry() -> MockConfigEntry:
    """A set-up account."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="138****8000",
        unique_id=TEST_ACCOUNT_ID,
        data={
            CONF_PHONE: TEST_PHONE,
            CONF_TOKENS: TEST_TOKENS.as_dict(),
            CONF_VEHICLE_NAMES: {},
        },
    )


@pytest.fixture
def vehicles() -> list[Vehicle]:
    """Cars bound to the account."""
    return [Vehicle(vin=TEST_VIN, series_name="XC60", model_year="2021")]


@pytest.fixture
def nicknames() -> dict[str, str]:
    """Nicknames set in the official app, by VIN."""
    return {}


@pytest.fixture
def mock_account(
    vehicles: list[Vehicle], nicknames: dict[str, str]
) -> Generator[MagicMock]:
    """The account client (car list and nicknames)."""
    account = MagicMock()
    account.async_get_vehicles = AsyncMock(return_value=vehicles)
    account.async_get_nickname = AsyncMock(side_effect=nicknames.get)
    with (
        patch("custom_components.volvo_cars_cn.AccountClient", return_value=account),
        patch(
            "custom_components.volvo_cars_cn.config_flow.AccountClient",
            return_value=account,
        ),
    ):
        yield account


@pytest.fixture
def mock_iam() -> Generator[MagicMock]:
    """The account API client (login and refresh)."""
    iam = MagicMock()
    iam.async_login = AsyncMock(return_value=LoginResult(TEST_TOKENS, TEST_ACCOUNT_ID))
    iam.async_refresh = AsyncMock(return_value=TokenSet("access2", "refresh2", "global2"))
    with (
        patch("custom_components.volvo_cars_cn.IamClient", return_value=iam),
        patch("custom_components.volvo_cars_cn.config_flow.IamClient", return_value=iam),
    ):
        yield iam


@pytest.fixture
def mock_grpc() -> Generator[MagicMock]:
    """The gRPC client; it is only opened and closed here."""
    client = MagicMock()
    client.async_close = AsyncMock()
    with (
        patch("custom_components.volvo_cars_cn.GrpcClient", return_value=client),
        patch("custom_components.volvo_cars_cn.config_flow.GrpcClient", return_value=client),
    ):
        yield client


@pytest.fixture
def capabilities() -> dict[str, VehicleCapabilities]:
    """The capability table, by VIN: every car can do everything.

    Except unlocking at once: these cars go to "ready to unlock". They have
    both a fuel tank and a traction battery, like a plug-in hybrid.
    """
    flags = VehicleCapabilities(
        {
            str(capability): capability is not Capability.DIRECT_UNLOCK
            for capability in Capability
        },
        fuel_tank_liters=60,
    )
    return {TEST_VIN: flags, TEST_VIN_2: flags}


@pytest.fixture
def mock_capabilities(
    capabilities: dict[str, VehicleCapabilities],
) -> Generator[AsyncMock]:
    """The read of the capability table."""
    with patch(
        "custom_components.volvo_cars_cn.coordinator.async_get_capabilities", return_value=capabilities
    ) as mock:
        yield mock


# Made up: 12 km in 20 minutes with 0.9 L, ended 2026-01-01 08:00:00 UTC
LAST_TRIP = Trip(
    started_at=datetime(2026, 1, 1, 7, 40, tzinfo=UTC),
    ended_at=datetime(2026, 1, 1, 8, 0, tzinfo=UTC),
    distance_meters=12_000,
    fuel_consumption_liters=0.9,
    end_odometer_meters=45_678_900,
    duration=timedelta(minutes=20),
)


@pytest.fixture
def mock_trips() -> Generator[AsyncMock]:
    """The read of the driving journal."""
    with patch(
        "custom_components.volvo_cars_cn.coordinator.async_get_last_trip",
        return_value=LAST_TRIP,
    ) as mock:
        yield mock


class FakeStream:
    """Stands in for StatusStream; tests push messages through it."""

    def __init__(
        self,
        client: object,
        source: DataSource,
        vin: str,
        on_message: Callable[[DataSource, Message], None],
        *,
        on_unsupported: Callable[[DataSource], None],
        on_auth_failed: Callable[[AuthenticationError], None],
        on_disconnected: Callable[[DataSource], None],
    ) -> None:
        self.source = source
        self.vin = vin
        self.on_message = on_message
        self.on_unsupported = on_unsupported
        self.on_auth_failed = on_auth_failed
        self.on_disconnected = on_disconnected
        self.stats = StreamStats()
        self.running = False
        self.runs = 0
        self.cancelled = False

    async def async_run(self) -> None:
        self.running = True
        self.runs += 1
        self.stats.state = StreamState.OPEN
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            self.cancelled = True
            raise
        finally:
            self.running = False


class StreamHub:
    """All fake streams, by VIN and source."""

    def __init__(self) -> None:
        self.streams: dict[tuple[str, DataSource], FakeStream] = {}

    def create(self, *args: object, **kwargs: object) -> FakeStream:
        stream = FakeStream(*args, **kwargs)  # type: ignore[arg-type]
        self.streams[(stream.vin, stream.source)] = stream
        return stream

    def get(self, source: DataSource, vin: str = TEST_VIN) -> FakeStream:
        return self.streams[(vin, source)]

    def push(self, source: DataSource, message: Message, vin: str = TEST_VIN) -> None:
        self.get(source, vin).on_message(source, message)


@pytest.fixture
def mock_streams() -> Generator[StreamHub]:
    """Fake state streams."""
    hub = StreamHub()
    with patch("custom_components.volvo_cars_cn.coordinator.StatusStream", hub.create):
        yield hub


@pytest.fixture
def mock_commands() -> Generator[MagicMock]:
    """Car commands; each succeeds unless a test says otherwise."""
    commands = MagicMock()
    commands.last_command = None
    result = CommandResult(command_id="cmd", message="SUCCESS", statuses=[6], response=None)
    for name in (
        "async_lock",
        "async_unlock",
        "async_pre_cleaning",
        "async_update_status",
        "async_engine_start",
        "async_engine_stop",
        "async_parking_climate_start",
        "async_parking_climate_stop",
        "async_windows",
        "async_tailgate",
        "async_honk_flash",
    ):
        setattr(commands, name, AsyncMock(return_value=result))
    with patch(
        "custom_components.volvo_cars_cn.coordinator.VehicleCommands",
        return_value=commands,
    ):
        yield commands


@pytest.fixture
def mock_api(
    mock_account: MagicMock,
    mock_iam: MagicMock,
    mock_grpc: MagicMock,
    mock_streams: StreamHub,
    mock_commands: MagicMock,
    mock_capabilities: AsyncMock,
    mock_trips: AsyncMock,
) -> StreamHub:
    """Everything the integration talks to."""
    return mock_streams


async def setup_integration(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    """Add the entry and set it up."""
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    # The first read of the driving journal runs in the background, next to the
    # streams, which never end.
    for _ in range(3):
        await asyncio.sleep(0)
    await hass.async_block_till_done()


def exterior(**fields: int) -> exterior_pb2.GetExteriorResponse:
    """An exterior state response."""
    return exterior_pb2.GetExteriorResponse(vin=TEST_VIN, exterior=Exterior(**fields))


ALL_CLOSED = {
    name: Exterior.OpenStatus.OPEN_STATUS_CLOSED
    for name in (
        "front_left_door",
        "front_right_door",
        "rear_left_door",
        "rear_right_door",
        "front_left_window",
        "front_right_window",
        "rear_left_window",
        "rear_right_window",
        "hood",
        "tailgate",
    )
}


def locked(**fields: int) -> exterior_pb2.GetExteriorResponse:
    """Everything closed and locked, with overrides."""
    return exterior(
        **{**ALL_CLOSED, "central_lock": Exterior.LockStatus.LOCK_STATUS_LOCKED, **fields}
    )


def fuel(liters: float, km: int) -> fuel_pb2.GetFuelResponse:
    """A fuel state response."""
    return fuel_pb2.GetFuelResponse(
        vin=TEST_VIN, fuel=fuel_pb2.Fuel(fuel_amount_liters=liters, distance_to_empty_km=km)
    )


def pre_cleaning(status: int) -> pre_cleaning_pb2.GetPreCleaningResponse:
    """A pre-cleaning state response."""
    return pre_cleaning_pb2.GetPreCleaningResponse(
        vin=TEST_VIN, pre_cleaning=pre_cleaning_pb2.PreCleaning(running_status=status)
    )


def engine_remote_start(
    status: int, error: int = 0, *, reported_at: int = 0, ending_at: int = 0
) -> engine_remote_start_pb2.GetEngineRemoteStartResponse:
    """A remote start state response; times are seconds of the car's clock."""
    state = engine_remote_start_pb2.EngineRemoteStart(
        timestamp=timestamp_pb2.Timestamp(seconds=reported_at),
        running_status=status,
        error=error,
    )
    if ending_at:
        state.ending_at.seconds = ending_at
    return engine_remote_start_pb2.GetEngineRemoteStartResponse(
        vin=TEST_VIN, engine_remote_start=state
    )


def battery(*, reported_at: int = 0, **fields: float) -> battery_pb2.GetBatteryResponse:
    """A traction battery state response; a field that is not given is missing."""
    return battery_pb2.GetBatteryResponse(
        vin=TEST_VIN,
        battery=battery_pb2.Battery(
            timestamp=timestamp_pb2.Timestamp(seconds=reported_at), **fields
        ),
    )


def parking_climate(
    status: int, *errors: int, reported_at: int = 0, ending_at: int = 0, **fields: float
) -> parking_climatization_pb2.GetParkingClimatizationResponse:
    """A remote climate state response; times are seconds of the car's clock."""
    state = parking_climatization_pb2.ParkingClimatization(
        timestamp=timestamp_pb2.Timestamp(seconds=reported_at),
        running_status=status,
        errors=errors,
        **fields,
    )
    if ending_at:
        state.ending_at.seconds = ending_at
    return parking_climatization_pb2.GetParkingClimatizationResponse(
        vin=TEST_VIN, parking_climatization=state
    )
