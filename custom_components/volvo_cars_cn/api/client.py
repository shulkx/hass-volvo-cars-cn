"""gRPC channels to the vehicle services.

One grpc.aio channel per host; HTTP/2 multiplexes all streams and commands
over it. The bearer token and the VIN go into the metadata of every call, so
a token refresh needs no new channel.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
import logging
from typing import Any, Final, Protocol

import grpc
from google.protobuf.message import Message

from .errors import (
    AuthenticationError,
    ClientClosedError,
    NotSupportedError,
    ServiceError,
)
from .services import Host, Method

_LOGGER = logging.getLogger(__name__)

# The user agent of the official app's gRPC library; gRPC appends its own.
GRPC_USER_AGENT: Final = "dart-grpc/2.0.0"

# Keepalive like the official app: ping every 30 s, give up after 5 s, also
# while no call is active. max_pings_without_data=0 lifts gRPC's default
# limit of two pings between data frames, which would otherwise stop the
# pings on a quiet stream.
CHANNEL_OPTIONS: Final[tuple[tuple[str, Any], ...]] = (
    ("grpc.primary_user_agent", GRPC_USER_AGENT),
    ("grpc.keepalive_time_ms", 30_000),
    ("grpc.keepalive_timeout_ms", 5_000),
    ("grpc.keepalive_permit_without_calls", 1),
    ("grpc.http2.max_pings_without_data", 0),
)

UNARY_TIMEOUT: Final = 30.0

# gRPC codes that mean the car or region lacks the service. Retrying is pointless.
NOT_SUPPORTED_CODES: Final = frozenset(
    {grpc.StatusCode.FAILED_PRECONDITION, grpc.StatusCode.UNIMPLEMENTED}
)


def mask_vin(vin: str) -> str:
    """Mask a VIN for logs: only the last four characters stay."""
    return f"***{vin[-4:]}" if len(vin) > 4 else "***"


def hide_vin(text: str, vin: str) -> str:
    """Mask the VIN in a text from the server, for logs and diagnostics."""
    return text.replace(vin, mask_vin(vin))


def rpc_details(err: grpc.aio.AioRpcError, vin: str) -> str | None:
    """What the server said about a failed call."""
    details = err.details()
    return hide_vin(details, vin) if details else details


class TokenProvider(Protocol):
    """What the client needs from the token manager."""

    async def async_get_grpc_token(self) -> str:
        """Return a valid bearer token."""

    async def async_force_refresh(self, since: float | None = None) -> str | None:
        """Refresh after UNAUTHENTICATED; see TokenManager."""

    def monotonic(self) -> float:
        """Clock for ``since``."""


def _secure_channel(host: Host) -> grpc.aio.Channel:
    return grpc.aio.secure_channel(
        str(host), grpc.ssl_channel_credentials(), options=CHANNEL_OPTIONS
    )


class GrpcClient:
    """Opens calls on the vehicle service channels."""

    def __init__(
        self,
        tokens: TokenProvider,
        *,
        channel_factory: Callable[[Host], grpc.aio.Channel] = _secure_channel,
    ) -> None:
        self._tokens = tokens
        self._channel_factory = channel_factory
        self._channels: dict[Host, grpc.aio.Channel] = {}
        self._callables: dict[str, Any] = {}
        self._closed = False

    @property
    def closed(self) -> bool:
        """Whether async_close was called. A closed client opens no calls."""
        return self._closed

    def _multicallable(self, method: Method) -> Any:
        if self._closed:
            raise ClientClosedError(f"{method.name}: the client is closed")
        if (callable_ := self._callables.get(method.path)) is None:
            channel = self._channels.get(method.host)
            if channel is None:
                channel = self._channels[method.host] = self._channel_factory(method.host)
            factory = channel.unary_stream if method.server_streaming else channel.unary_unary
            callable_ = factory(
                method.path,
                request_serializer=method.request_type.SerializeToString,
                response_deserializer=method.response_type.FromString,
            )
            self._callables[method.path] = callable_
        return callable_

    async def _metadata(self, method: Method, vin: str) -> tuple[tuple[str, str], ...]:
        token = await self._tokens.async_get_grpc_token()
        metadata = (("authorization", f"Bearer {token}"),)
        return (*metadata, ("vin", vin)) if method.vin_metadata else metadata

    def monotonic(self) -> float:
        """Clock for refresh bookkeeping; pass its value to async_refresh_token."""
        return self._tokens.monotonic()

    async def async_refresh_token(self, since: float) -> None:
        """Refresh the token after a call started at ``since`` got UNAUTHENTICATED.

        Raises AuthenticationError if the session is gone.
        """
        await self._tokens.async_force_refresh(since=since)

    async def async_open_stream(
        self, method: Method, request: Message, vin: str, *, timeout: float | None = None
    ) -> grpc.aio.UnaryStreamCall[Message, Message]:
        """Start a server-streaming call. The caller must cancel it when done."""
        if not method.server_streaming:
            raise ValueError(f"{method.path} is not server streaming")
        metadata = await self._metadata(method, vin)
        call: grpc.aio.UnaryStreamCall[Message, Message] = self._multicallable(method)(
            request, metadata=metadata, timeout=timeout
        )
        return call

    async def async_call(
        self, method: Method, request: Message, vin: str, *, timeout: float = UNARY_TIMEOUT
    ) -> Message:
        """Make a unary call; refresh the token and retry once on UNAUTHENTICATED."""
        if method.server_streaming:
            raise ValueError(f"{method.path} is server streaming")
        for attempt in range(2):
            started = self.monotonic()
            metadata = await self._metadata(method, vin)
            try:
                response: Message = await self._multicallable(method)(
                    request, metadata=metadata, timeout=timeout
                )
            except asyncio.CancelledError:
                if ended_by_close(self):
                    raise ClientClosedError(f"{method.name}: the client was closed") from None
                raise
            except grpc.aio.AioRpcError as err:
                code = err.code()
                if code == grpc.StatusCode.UNAUTHENTICATED and attempt == 0:
                    await self.async_refresh_token(started)
                    continue
                if code == grpc.StatusCode.UNAUTHENTICATED:
                    raise AuthenticationError(f"{method.name}: {rpc_details(err, vin)}") from err
                if code in NOT_SUPPORTED_CODES:
                    raise NotSupportedError(f"{method.name}: {rpc_details(err, vin)}") from err
                raise ServiceError(f"{method.name}: {code.name} {rpc_details(err, vin)}", code=code) from err
            return response
        raise AssertionError("unreachable")

    async def async_close(self) -> None:
        """Close all channels. Open calls end with ClientClosedError."""
        self._closed = True
        channels, self._channels = self._channels, {}
        self._callables.clear()
        for channel in channels.values():
            await channel.close()


def ended_by_close(client: GrpcClient) -> bool:
    """Whether a CancelledError came from closing the client.

    grpc.aio ends the open calls of a closed channel with
    asyncio.CancelledError, although the caller's task was not cancelled.
    A real cancellation of the task must still propagate.
    """
    task = asyncio.current_task()
    return client.closed and (task is None or not task.cancelling())
