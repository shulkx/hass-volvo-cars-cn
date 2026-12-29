"""Remote commands: read the whole response stream, act on the final status.

The server answers a command with a stream: SENT, then DELIVERED, then a
final status, after which it ends the stream (3.5 to 13.5 s in tests). Like
the official app, we read until the stream ends and judge by the last status:
SUCCESS returns a CommandResult, anything else raises CommandError. The whole
command is capped at COMMAND_TIMEOUT, the app's own limit.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
import logging
import time
from typing import Any, Final

import grpc
from google.protobuf.message import Message

from .client import (
    NOT_SUPPORTED_CODES,
    GrpcClient,
    ended_by_close,
    hide_vin,
    mask_vin,
    rpc_details,
)
from .errors import (
    COMMAND_STATUS_KEYS,
    AuthenticationError,
    ClientClosedError,
    CommandError,
    CommandTimeoutError,
    NotSupportedError,
    VolvoError,
)
from .proto import invocation_pb2, parking_climatization_pb2
from .services import Invocation, Method

_LOGGER = logging.getLogger(__name__)

Status = invocation_pb2.Status
ParkingClimatization = parking_climatization_pb2.ParkingClimatization

COMMAND_TIMEOUT: Final = 120.0
# After a final status, wait at most this long for the server to end the
# stream before taking the final status as the result.
FINAL_STATUS_GRACE: Final = 10.0

# What the official app asks for as long as the car has not reported any settings.
DEFAULT_CLIMATE_SETTINGS: Final = ParkingClimatization(
    requested_compartment_temperature_celsius=20,
    requested_front_left_seat=ParkingClimatization.HEATING_INTENSITY_OFF,
    requested_front_right_seat=ParkingClimatization.HEATING_INTENSITY_OFF,
    requested_rear_left_seat=ParkingClimatization.HEATING_INTENSITY_OFF,
    requested_rear_right_seat=ParkingClimatization.HEATING_INTENSITY_OFF,
    requested_steering_wheel_heating=ParkingClimatization.HEATING_INTENSITY_OFF,
)

# Heating settings of the start command and where the climate state has them.
# The levels have the same values in both.
CLIMATE_HEATING: Final = {
    "front_left_seat": "requested_front_left_seat",
    "front_right_seat": "requested_front_right_seat",
    "rear_left_seat": "requested_rear_left_seat",
    "rear_right_seat": "requested_rear_right_seat",
    "steering_wheel": "requested_steering_wheel_heating",
}

IN_PROGRESS: Final = frozenset({Status.SENT, Status.RETRYING, Status.DELIVERED})


@dataclass(frozen=True, slots=True)
class CommandResult:
    """A command that ended in SUCCESS."""

    command_id: str
    message: str
    statuses: tuple[int, ...]
    # The last response message, e.g. UnlockResponse with ready_to_unlock_until.
    response: Message


@dataclass(frozen=True, slots=True)
class CommandRecord:
    """The last command sent to a car, for diagnostics.

    ``outcome`` is "SUCCESS" or the reason it failed (a translation key or
    an error type). ``ready_to_unlock_until`` is the unlock deadline in ms,
    for an unlock the car answered with "ready to unlock".
    """

    name: str
    sent_at: float
    outcome: str
    statuses: tuple[str, ...]
    message: str
    ready_to_unlock_until: int | None = None


def _status_name(status: int) -> str:
    return Status.Name(status) if status in Status.values() else str(status)


def _invocation_response(message: Message) -> invocation_pb2.InvocationResponse:
    # Every command answer has a "response" field
    response: invocation_pb2.InvocationResponse = message.response  # type: ignore[attr-defined]
    return response


async def async_invoke(
    client: GrpcClient,
    method: Method,
    request: Message,
    vin: str,
    *,
    timeout: float = COMMAND_TIMEOUT,
    final_status_grace: float = FINAL_STATUS_GRACE,
    on_status: Callable[[int], None] | None = None,
) -> CommandResult:
    """Send a command and wait for its final status.

    ``on_status`` is called for every status received, e.g. to show
    progress. Raises CommandError (CommandTimeoutError on timeout),
    NotSupportedError or AuthenticationError.
    """
    name = method.name
    loop = asyncio.get_running_loop()
    last: Message | None = None
    statuses: list[int] = []
    # One limit for the whole command, a retry with a new token included
    ends_at = loop.time() + timeout

    for attempt in range(2):
        started = client.monotonic()
        call = None
        try:
            async with asyncio.timeout_at(ends_at) as deadline:
                call = await client.async_open_stream(method, request, vin)
                async for message in call:
                    status = _invocation_response(message).status
                    statuses.append(status)
                    last = message
                    _LOGGER.debug(
                        "%s for %s: %s", name, mask_vin(vin), _status_name(status)
                    )
                    if on_status is not None:
                        on_status(status)
                    if status not in IN_PROGRESS:
                        when = deadline.when()
                        grace_end = loop.time() + final_status_grace
                        if when is None or grace_end < when:
                            deadline.reschedule(grace_end)
        except TimeoutError:
            if not _has_final(last):
                raise CommandTimeoutError(
                    f"{name}: no final status within {timeout:.0f} s",
                    status=_status(last),
                    translation_key="command_timeout",
                    response=last,
                ) from None
            _LOGGER.debug("%s: stream not closed after the final status", name)
        except grpc.aio.AioRpcError as err:
            code = err.code()
            if not _has_final(last):
                if code == grpc.StatusCode.UNAUTHENTICATED and attempt == 0 and not statuses:
                    # Rejected before anything was sent to the car: safe to retry.
                    await client.async_refresh_token(started)
                    continue
                if code == grpc.StatusCode.UNAUTHENTICATED:
                    raise AuthenticationError(f"{name}: {rpc_details(err, vin)}") from err
                if code in NOT_SUPPORTED_CODES:
                    raise NotSupportedError(f"{name}: {rpc_details(err, vin)}") from err
                raise CommandError(
                    f"{name}: {code.name} {rpc_details(err, vin)}",
                    status=_status(last),
                    translation_key="service_error",
                    response=last,
                ) from err
            _LOGGER.debug("%s: stream ended with %s after the final status", name, code.name)
        except asyncio.CancelledError:
            if ended_by_close(client):
                raise ClientClosedError(f"{name}: the client was closed") from None
            raise
        finally:
            if call is not None and not call.done():
                call.cancel()
        break

    return _result(name, vin, last, statuses)


def _status(message: Message | None) -> int | None:
    return None if message is None else _invocation_response(message).status


def _has_final(message: Message | None) -> bool:
    status = _status(message)
    return status is not None and status not in IN_PROGRESS


def _result(
    name: str, vin: str, last: Message | None, statuses: list[int]
) -> CommandResult:
    if last is None:
        raise CommandError(f"{name}: no response", translation_key="no_response")
    response = _invocation_response(last)
    status = response.status
    if status == Status.SUCCESS:
        return CommandResult(response.id, response.message, tuple(statuses), last)
    if status in IN_PROGRESS:
        raise CommandError(
            f"{name}: stream ended while {Status.Name(status)}",
            status=status,
            translation_key="no_final_status",
            response=last,
        )
    status_name = _status_name(status)
    raise CommandError(
        f"{name} failed: {status_name} {hide_vin(response.message, vin)}".rstrip(),
        status=status,
        translation_key=COMMAND_STATUS_KEYS.get(status, "command_failed"),
        response=last,
    )


class VehicleCommands:
    """Commands for one car. Each method waits for the final status."""

    def __init__(self, client: GrpcClient, vin: str) -> None:
        self._client = client
        self._vin = vin
        self.last_command: CommandRecord | None = None

    def _base(self) -> invocation_pb2.InvocationRequest:
        return invocation_pb2.InvocationRequest(vin=self._vin)

    async def _invoke(self, method: Method, request: Message, **kwargs: Any) -> CommandResult:
        sent_at = time.time()
        statuses: list[str] = []

        def record(outcome: str, response: Message | None = None) -> None:
            self.last_command = CommandRecord(
                method.name,
                sent_at,
                outcome,
                tuple(statuses),
                ""
                if response is None
                else hide_vin(_invocation_response(response).message, self._vin),
                getattr(response, "ready_to_unlock_until", 0) or None,
            )

        try:
            result = await async_invoke(
                self._client,
                method,
                request,
                self._vin,
                on_status=lambda status: statuses.append(_status_name(status)),
                **kwargs,
            )
        except CommandError as err:
            record(err.translation_key, err.response)
            raise
        except VolvoError as err:
            record(type(err).__name__)
            raise
        record("SUCCESS", result.response)
        return result

    async def async_lock(self, *, reduced_guard: bool = False, **kwargs: Any) -> CommandResult:
        """Lock.

        A door left open ends in INVOCATION_SPECIFIC_ERROR, or on some cars in
        UNKNOWN_CAR_ERROR without SENT.
        """
        lock_type = invocation_pb2.LOCK_REDUCED_GUARD if reduced_guard else invocation_pb2.LOCK
        request = invocation_pb2.LockRequest(request=self._base(), lock_type=lock_type)
        return await self._invoke(Invocation.LOCK, request, **kwargs)

    async def async_unlock(self, *, trunk_only: bool = False, **kwargs: Any) -> CommandResult:
        """Unlock. On success, response.ready_to_unlock_until may be set."""
        unlock_type = (
            invocation_pb2.UNLOCK_TYPE_TRUNK_ONLY
            if trunk_only
            else invocation_pb2.UNLOCK_TYPE_UNSPECIFIED
        )
        request = invocation_pb2.UnlockRequest(request=self._base(), unlock_type=unlock_type)
        return await self._invoke(Invocation.UNLOCK, request, **kwargs)

    async def async_honk_flash(
        self,
        kind: invocation_pb2.HonkFlashType = invocation_pb2.HONK_AND_FLASH,
        **kwargs: Any,
    ) -> CommandResult:
        """Honk and/or flash."""
        request = invocation_pb2.HonkFlashRequest(request=self._base(), honk_flash_type=kind)
        return await self._invoke(Invocation.HONK_FLASH, request, **kwargs)

    async def async_engine_start(self, runtime_minutes: int, **kwargs: Any) -> CommandResult:
        """Start the engine remotely for the given minutes (the app offers 1 to 15).

        Why the car did not start is in the error field of its remote start
        state, not in the answer to the command.
        """
        request = invocation_pb2.EngineStartRequest(
            request=self._base(), start=True, runtime_minutes=runtime_minutes
        )
        return await self._invoke(Invocation.ENGINE_START, request, **kwargs)

    async def async_engine_stop(self, **kwargs: Any) -> CommandResult:
        """Stop a remote engine start (EngineStart with start=false)."""
        request = invocation_pb2.EngineStartRequest(request=self._base(), start=False)
        return await self._invoke(Invocation.ENGINE_START, request, **kwargs)

    async def async_parking_climate_start(
        self, state: ParkingClimatization, **kwargs: Any
    ) -> CommandResult:
        """Start the climate control with the settings the car last reported.

        Like the official app, which has no settings of its own: it sends the
        requested temperature and heating of the car's climate ``state`` back.
        Why the car did not start is in that state, not in the answer.
        """
        settings = state if state.ListFields() else DEFAULT_CLIMATE_SETTINGS
        heating: dict[str, Any] = {
            name: getattr(settings, reported) for name, reported in CLIMATE_HEATING.items()
        }
        request = invocation_pb2.ClimatizationStartRequest(
            request=self._base(),
            start=True,
            compartment_temperature_celsius=settings.requested_compartment_temperature_celsius,
            **heating,
        )
        return await self._invoke(Invocation.CLIMATIZATION_START, request, **kwargs)

    async def async_parking_climate_stop(self, **kwargs: Any) -> CommandResult:
        """Stop the climate control."""
        request = invocation_pb2.ClimatizationStopRequest(request=self._base())
        return await self._invoke(Invocation.CLIMATIZATION_STOP, request, **kwargs)

    async def async_pre_cleaning(self, start: bool, **kwargs: Any) -> CommandResult:
        """Start or stop air purification."""
        request = invocation_pb2.PreCleaningRequest(request=self._base(), start=start)
        return await self._invoke(Invocation.PRE_CLEANING, request, **kwargs)

    async def async_update_status(self, **kwargs: Any) -> CommandResult:
        """Ask the car to report its state now. Wakes the car: send only on demand."""
        request = invocation_pb2.UpdateStatusRequest(request=self._base())
        return await self._invoke(Invocation.UPDATE_STATUS, request, **kwargs)

    async def async_windows(self, open_all: bool, **kwargs: Any) -> CommandResult:
        """Open or close all windows; the command cannot pick single ones."""
        control = invocation_pb2.OPEN_ALL if open_all else invocation_pb2.CLOSE_ALL
        request = invocation_pb2.WindowControlRequest(request=self._base(), windows_control=control)
        return await self._invoke(Invocation.WINDOW_CONTROL, request, **kwargs)

    async def async_tailgate(self, open_tailgate: bool, **kwargs: Any) -> CommandResult:
        """Open or close the tailgate. The official app only opens it."""
        control = (
            invocation_pb2.OPEN_TAILGATE if open_tailgate else invocation_pb2.CLOSE_TAILGATE
        )
        request = invocation_pb2.TailgateControlRequest(
            request=self._base(), tailgate_control=control
        )
        return await self._invoke(Invocation.TAILGATE_CONTROL, request, **kwargs)
