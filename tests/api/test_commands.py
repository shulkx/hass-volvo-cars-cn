"""Tests for remote commands: every final status, timeouts and gRPC errors."""

from __future__ import annotations

import asyncio
import time

import grpc
import pytest

from custom_components.volvo_cars_cn.api.commands import (
    CommandRecord,
    CommandResult,
    VehicleCommands,
    async_invoke,
)
from custom_components.volvo_cars_cn.api.errors import (
    COMMAND_STATUS_KEYS,
    AuthenticationError,
    ClientClosedError,
    CommandError,
    CommandTimeoutError,
    NotSupportedError,
    engine_start_error_key,
    parking_climate_error_key,
)
from custom_components.volvo_cars_cn.api.proto import invocation_pb2 as inv
from custom_components.volvo_cars_cn.api.proto.engine_remote_start_pb2 import EngineRemoteStart
from custom_components.volvo_cars_cn.api.proto.parking_climatization_pb2 import (
    ParkingClimatization,
)
from custom_components.volvo_cars_cn.api.services import Invocation

from .fakes import HANG, TEST_VIN, FakeCall, FakeClient, rpc_error

S = inv.Status
FAILURE_STATUSES = sorted(COMMAND_STATUS_KEYS)


def status(code: int, message: str = "", cls=inv.UpdateStatusResponse, **extra):
    return cls(
        response=inv.InvocationResponse(
            id="cmd-1", vin=TEST_VIN, status=code, message=message, timestamp=1_700_000_000_000
        ),
        **extra,
    )


def update_request() -> inv.UpdateStatusRequest:
    return inv.UpdateStatusRequest(request=inv.InvocationRequest(vin=TEST_VIN))


async def invoke(client: FakeClient, **kwargs) -> CommandResult:
    return await async_invoke(client, Invocation.UPDATE_STATUS, update_request(), TEST_VIN, **kwargs)


async def test_success_after_reading_the_whole_stream() -> None:
    call = FakeCall(
        [status(S.SENT), status(S.DELIVERED, "DELIVERED_TO_VEHICLE"), status(S.SUCCESS)]
    )
    client = FakeClient([call])
    seen: list[int] = []

    result = await invoke(client, on_status=seen.append)

    assert result.statuses == (S.SENT, S.DELIVERED, S.SUCCESS)
    assert seen == [S.SENT, S.DELIVERED, S.SUCCESS]
    assert result.command_id == "cmd-1"
    assert call.finished and not call.cancelled
    method, request, vin = client.opened[0]
    assert method is Invocation.UPDATE_STATUS
    assert request.request.vin == vin == TEST_VIN


@pytest.mark.parametrize("final", FAILURE_STATUSES, ids=[S.Name(s) for s in FAILURE_STATUSES])
async def test_every_failure_status_raises(final: int) -> None:
    client = FakeClient([FakeCall([status(S.SENT), status(S.DELIVERED), status(final)])])

    with pytest.raises(CommandError) as exc_info:
        await invoke(client)

    err = exc_info.value
    assert type(err) is CommandError
    assert err.status == final
    assert err.translation_key == COMMAND_STATUS_KEYS[final]
    assert err.status_name == S.Name(final)


async def test_car_offline_right_after_sent() -> None:
    client = FakeClient([FakeCall([status(S.SENT), status(S.CAR_OFFLINE, "CAR_OFFLINE")])])

    with pytest.raises(CommandError) as exc_info:
        await invoke(client)

    assert exc_info.value.translation_key == "car_offline"


async def test_lock_with_open_door() -> None:
    client = FakeClient(
        [
            FakeCall(
                [
                    status(S.SENT, cls=inv.LockResponse),
                    status(
                        S.INVOCATION_SPECIFIC_ERROR,
                        cls=inv.LockResponse,
                        lock_error=inv.LOCK_ERROR_DOOR_OPEN,
                    ),
                ]
            )
        ]
    )

    with pytest.raises(CommandError) as exc_info:
        await VehicleCommands(client, TEST_VIN).async_lock()

    err = exc_info.value
    assert err.translation_key == "invocation_specific_error"
    assert err.response.lock_error == inv.LOCK_ERROR_DOOR_OPEN


async def test_unlock_returns_ready_to_unlock_until() -> None:
    client = FakeClient(
        [
            FakeCall(
                [
                    status(S.SENT, cls=inv.UnlockResponse),
                    status(S.SUCCESS, cls=inv.UnlockResponse, ready_to_unlock_until=1_700_000_060_000),
                ]
            )
        ]
    )

    commands = VehicleCommands(client, TEST_VIN)
    result = await commands.async_unlock()

    assert result.response.ready_to_unlock_until == 1_700_000_060_000
    record = commands.last_command
    assert isinstance(record, CommandRecord)
    assert (record.name, record.outcome, record.statuses, record.ready_to_unlock_until) == (
        "Unlock",
        "SUCCESS",
        ("SENT", "SUCCESS"),
        1_700_000_060_000,
    )


async def test_last_command_records_failures() -> None:
    client = FakeClient(
        [
            FakeCall([status(S.SENT), status(S.CAR_OFFLINE, "offline")]),
            FakeCall([rpc_error(grpc.StatusCode.UNIMPLEMENTED)]),
        ]
    )
    commands = VehicleCommands(client, TEST_VIN)
    assert commands.last_command is None

    with pytest.raises(CommandError):
        await commands.async_update_status()
    record = commands.last_command
    assert (record.outcome, record.statuses, record.message) == (
        "car_offline",
        ("SENT", "CAR_OFFLINE"),
        "offline",
    )
    assert record.ready_to_unlock_until is None

    with pytest.raises(NotSupportedError):
        await commands.async_update_status()
    assert (commands.last_command.outcome, commands.last_command.statuses) == (
        "NotSupportedError",
        (),
    )


async def test_vin_in_a_command_message_is_masked() -> None:
    """The record goes into the diagnostics, the error may go into the log."""
    client = FakeClient([FakeCall([status(S.CAR_OFFLINE, f"{TEST_VIN} is offline")])])
    commands = VehicleCommands(client, TEST_VIN)
    with pytest.raises(CommandError, match=r"\*\*\*0001 is offline"):
        await commands.async_update_status()
    assert commands.last_command.message == "***0001 is offline"


async def test_stream_ends_without_final_status() -> None:
    client = FakeClient([FakeCall([status(S.SENT), status(S.DELIVERED)])])

    with pytest.raises(CommandError) as exc_info:
        await invoke(client)

    assert exc_info.value.translation_key == "no_final_status"
    assert exc_info.value.status == S.DELIVERED


async def test_empty_stream() -> None:
    client = FakeClient([FakeCall([])])

    with pytest.raises(CommandError) as exc_info:
        await invoke(client)

    assert exc_info.value.translation_key == "no_response"
    assert exc_info.value.status is None


async def test_missing_status_reads_as_unknown_error() -> None:
    """proto3 omits 0, so a response without a status is UNKNOWN_ERROR."""
    client = FakeClient([FakeCall([inv.UpdateStatusResponse(response=inv.InvocationResponse())])])

    with pytest.raises(CommandError) as exc_info:
        await invoke(client)

    assert exc_info.value.status == S.UNKNOWN_ERROR
    assert exc_info.value.translation_key == "unknown_error"


async def test_timeout_without_final_status() -> None:
    call = FakeCall([status(S.SENT), HANG])
    client = FakeClient([call])

    with pytest.raises(CommandTimeoutError) as exc_info:
        await invoke(client, timeout=0.05)

    assert exc_info.value.status == S.SENT
    assert exc_info.value.translation_key == "command_timeout"
    assert call.cancelled


async def test_final_status_wins_if_stream_stays_open() -> None:
    call = FakeCall([status(S.SENT), status(S.SUCCESS), HANG])
    client = FakeClient([call])

    started = time.monotonic()
    result = await invoke(client, timeout=30, final_status_grace=0.05)

    assert time.monotonic() - started < 5
    assert result.statuses == (S.SENT, S.SUCCESS)
    assert call.cancelled


async def test_last_status_counts() -> None:
    """Judge by the last status, like the official app."""
    client = FakeClient([FakeCall([status(S.SENT), status(S.SUCCESS), status(S.CAR_OFFLINE)])])

    with pytest.raises(CommandError) as exc_info:
        await invoke(client)

    assert exc_info.value.status == S.CAR_OFFLINE


async def test_unauthenticated_before_any_status_retries_once() -> None:
    client = FakeClient(
        [
            FakeCall([rpc_error(grpc.StatusCode.UNAUTHENTICATED)]),
            FakeCall([status(S.SENT), status(S.SUCCESS)]),
        ]
    )

    result = await invoke(client)

    assert result.statuses == (S.SENT, S.SUCCESS)
    assert len(client.opened) == 2
    assert client.refreshes == [client.clock()]


async def test_unauthenticated_twice_raises() -> None:
    client = FakeClient(
        [
            FakeCall([rpc_error(grpc.StatusCode.UNAUTHENTICATED)]),
            FakeCall([rpc_error(grpc.StatusCode.UNAUTHENTICATED)]),
        ]
    )

    with pytest.raises(AuthenticationError):
        await invoke(client)

    assert len(client.refreshes) == 1


async def test_unauthenticated_after_a_status_is_not_retried() -> None:
    client = FakeClient([FakeCall([status(S.SENT), rpc_error(grpc.StatusCode.UNAUTHENTICATED)])])

    with pytest.raises(AuthenticationError):
        await invoke(client)

    assert len(client.opened) == 1
    assert client.refreshes == []


async def test_refresh_refused_raises() -> None:
    client = FakeClient([FakeCall([rpc_error(grpc.StatusCode.UNAUTHENTICATED)])])
    client.refresh_error = AuthenticationError("signed in elsewhere")

    with pytest.raises(AuthenticationError):
        await invoke(client)


@pytest.mark.parametrize(
    "code", [grpc.StatusCode.FAILED_PRECONDITION, grpc.StatusCode.UNIMPLEMENTED]
)
async def test_not_supported(code: grpc.StatusCode) -> None:
    client = FakeClient(
        [FakeCall([rpc_error(code, "Remote climate start is not supported by car")])]
    )

    with pytest.raises(NotSupportedError):
        await invoke(client)


async def test_rpc_error_before_final_status() -> None:
    client = FakeClient([FakeCall([status(S.SENT), rpc_error(grpc.StatusCode.UNAVAILABLE)])])

    with pytest.raises(CommandError) as exc_info:
        await invoke(client)

    assert exc_info.value.translation_key == "service_error"
    assert exc_info.value.status == S.SENT


@pytest.mark.parametrize(
    "code",
    [
        grpc.StatusCode.CANCELLED,
        grpc.StatusCode.UNAUTHENTICATED,
        grpc.StatusCode.FAILED_PRECONDITION,
    ],
)
async def test_rpc_error_after_final_status_keeps_result(code: grpc.StatusCode) -> None:
    client = FakeClient([FakeCall([status(S.SENT), status(S.SUCCESS), rpc_error(code)])])

    result = await invoke(client)

    assert result.statuses == (S.SENT, S.SUCCESS)
    assert len(client.opened) == 1


async def test_retry_shares_the_time_limit() -> None:
    """The first attempt and the token refresh use up part of the time."""

    class SlowRefresh(FakeClient):
        async def async_refresh_token(self, since: float) -> None:
            await asyncio.sleep(0.15)

    client = SlowRefresh(
        [FakeCall([rpc_error(grpc.StatusCode.UNAUTHENTICATED)]), FakeCall([HANG])]
    )
    started = time.monotonic()
    with pytest.raises(CommandTimeoutError):
        await invoke(client, timeout=0.2)
    assert time.monotonic() - started < 0.32


async def test_cancelling_the_command_cancels_the_call() -> None:
    call = FakeCall([status(S.SENT), HANG])
    client = FakeClient([call])

    task = asyncio.create_task(invoke(client))
    for _ in range(10):
        await asyncio.sleep(0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert call.cancelled


async def test_closing_the_client_ends_the_command() -> None:
    """Unloading while a command waits for the car ends it with an error."""
    call = FakeCall([status(S.SENT), HANG])
    client = FakeClient([call])

    task = asyncio.create_task(invoke(client))
    for _ in range(10):
        await asyncio.sleep(0)
    client.closed = True
    call.cancel()  # what closing the channel does to its calls
    with pytest.raises(ClientClosedError):
        await task


@pytest.mark.parametrize(
    ("action", "method", "check"),
    [
        ("async_lock", Invocation.LOCK, lambda r: r.lock_type == inv.LOCK),
        (
            "async_unlock",
            Invocation.UNLOCK,
            lambda r: r.unlock_type == inv.UNLOCK_TYPE_UNSPECIFIED,
        ),
        ("async_honk_flash", Invocation.HONK_FLASH, lambda r: r.honk_flash_type == inv.HONK_AND_FLASH),
        ("async_update_status", Invocation.UPDATE_STATUS, lambda r: True),
        ("async_engine_stop", Invocation.ENGINE_START, lambda r: not r.start),
        ("async_parking_climate_stop", Invocation.CLIMATIZATION_STOP, lambda r: True),
    ],
)
async def test_command_requests(action, method, check) -> None:
    client = FakeClient([FakeCall([status(S.SUCCESS)])])

    await getattr(VehicleCommands(client, TEST_VIN), action)()

    sent_method, request, vin = client.opened[0]
    assert sent_method is method
    assert isinstance(request, method.request_type)
    assert request.request.vin == vin == TEST_VIN
    assert check(request)


async def test_command_requests_with_arguments() -> None:
    commands = VehicleCommands(FakeClient([FakeCall([status(S.SUCCESS)]) for _ in range(6)]), TEST_VIN)
    client = commands._client

    await commands.async_pre_cleaning(True)
    await commands.async_engine_start(15)
    await commands.async_windows(False)
    await commands.async_tailgate(True)
    await commands.async_lock(reduced_guard=True)
    await commands.async_honk_flash(inv.FLASH)

    requests = [request for _, request, _ in client.opened]
    assert requests[0].start is True
    assert (requests[1].start, requests[1].runtime_minutes) == (True, 15)
    assert requests[2].windows_control == inv.CLOSE_ALL
    assert requests[3].tailgate_control == inv.OPEN_TAILGATE
    assert requests[4].lock_type == inv.LOCK_REDUCED_GUARD
    assert requests[5].honk_flash_type == inv.FLASH


CLIMATE_SETTINGS = (
    "front_left_seat",
    "front_right_seat",
    "rear_left_seat",
    "rear_right_seat",
    "steering_wheel",
)


@pytest.mark.parametrize(
    ("state", "temperature", "heating"),
    [
        (
            ParkingClimatization(
                requested_compartment_temperature_celsius=22.5,
                requested_front_left_seat=ParkingClimatization.HEATING_INTENSITY_HIGH,
                requested_front_right_seat=ParkingClimatization.HEATING_INTENSITY_LOW,
                requested_rear_left_seat=ParkingClimatization.HEATING_INTENSITY_OFF,
                requested_steering_wheel_heating=ParkingClimatization.HEATING_INTENSITY_MEDIUM,
            ),
            22.5,
            [inv.LEVEL3, inv.LEVEL1, inv.OFF, 0, inv.LEVEL2],
        ),
        # Reports its state, but no settings: sent back as they are
        (
            ParkingClimatization(running_status=ParkingClimatization.RUNNING_STATUS_OFF),
            0,
            [0] * 5,
        ),
        # Nothing reported yet
        (ParkingClimatization(), 20, [inv.OFF] * 5),
    ],
)
async def test_climate_starts_with_the_settings_of_the_car(state, temperature, heating) -> None:
    client = FakeClient([FakeCall([status(S.SUCCESS)])])

    await VehicleCommands(client, TEST_VIN).async_parking_climate_start(state)

    method, request, _ = client.opened[0]
    assert method is Invocation.CLIMATIZATION_START
    assert (request.start, request.request.vin) == (True, TEST_VIN)
    assert request.compartment_temperature_celsius == temperature
    assert [getattr(request, name) for name in CLIMATE_SETTINGS] == heating
    # Sent even if 0, like the official app does
    for name in ("compartment_temperature_celsius", *CLIMATE_SETTINGS):
        assert request.HasField(name), name


def test_status_name_without_status() -> None:
    assert CommandError("no status").status_name is None
    assert CommandError("odd", status=99).status_name == "99"


def test_every_engine_start_error_has_a_reason() -> None:
    """Each error of the car has its own key; 0 is no error."""
    errors = EngineRemoteStart.ErrorType.values()
    keys = [engine_start_error_key(error) for error in errors]
    assert keys[0] is None
    assert len(set(keys)) == len(errors)
    assert engine_start_error_key(99) == "other"


def test_main_parking_climate_error() -> None:
    """Each error has its own key; of several, the most important one counts."""
    errors = [error for error in ParkingClimatization.ErrorType.values() if error]
    assert parking_climate_error_key([]) is None
    assert len({parking_climate_error_key([error]) for error in errors}) == len(errors)
    assert "other" not in {parking_climate_error_key([error]) for error in errors}
    assert parking_climate_error_key(errors) == "low_fuel"
    assert parking_climate_error_key(
        [
            ParkingClimatization.ERROR_TYPE_NO_START_NEEDED,
            ParkingClimatization.ERROR_TYPE_NOT_CONNECTED_TO_POWER,
        ]
    ) == "not_plugged_in"
    assert parking_climate_error_key([0]) == parking_climate_error_key([99]) == "other"
