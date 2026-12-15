"""Tests for the gRPC client: channel options, metadata, unary calls."""

from __future__ import annotations

import asyncio
from typing import Any

import grpc
import pytest

from custom_components.volvo_cars_cn.api.client import CHANNEL_OPTIONS, GrpcClient, mask_vin
from custom_components.volvo_cars_cn.api.errors import (
    AuthenticationError,
    ClientClosedError,
    NotSupportedError,
    ServiceError,
)
from custom_components.volvo_cars_cn.api.proto import health_pb2, preferences_pb2
from custom_components.volvo_cars_cn.api.services import (
    GET_PREFERENCES,
    STATUS_METHODS,
    DataSource,
    Host,
    Invocation,
    status_request,
)

from .fakes import TEST_VIN, rpc_error


class FakeTokens:
    def __init__(self) -> None:
        self.token = "tok-1"
        self.refreshes: list[float | None] = []

    async def async_get_grpc_token(self) -> str:
        return self.token

    async def async_force_refresh(self, since: float | None = None) -> str:
        self.refreshes.append(since)
        self.token = f"tok-{len(self.refreshes) + 1}"
        return self.token

    def monotonic(self) -> float:
        return 42.0


class FakeMultiCallable:
    def __init__(self, path: str, kind: str, answers: list[Any]) -> None:
        self.path = path
        self.kind = kind
        self.answers = answers
        self.calls: list[dict[str, Any]] = []

    def __call__(self, request, *, metadata, timeout):
        self.calls.append({"request": request, "metadata": metadata, "timeout": timeout})
        if self.kind == "unary_stream":
            return "stream-call"
        answer = self.answers.pop(0)

        async def respond():
            if isinstance(answer, BaseException):
                raise answer
            if callable(answer):  # a coroutine function that acts during the call
                return await answer()
            return answer

        return respond()


class FakeChannel:
    def __init__(self, host: Host, answers: list[Any]) -> None:
        self.host = host
        self.answers = answers
        self.callables: list[FakeMultiCallable] = []
        self.closed = False

    def _make(self, kind, path, request_serializer, response_deserializer):
        assert callable(request_serializer) and callable(response_deserializer)
        mc = FakeMultiCallable(path, kind, self.answers)
        self.callables.append(mc)
        return mc

    def unary_stream(self, path, *, request_serializer, response_deserializer):
        return self._make("unary_stream", path, request_serializer, response_deserializer)

    def unary_unary(self, path, *, request_serializer, response_deserializer):
        return self._make("unary_unary", path, request_serializer, response_deserializer)

    async def close(self) -> None:
        self.closed = True


class Harness:
    def __init__(self, *answers: Any) -> None:
        self.tokens = FakeTokens()
        self.channels: dict[Host, FakeChannel] = {}
        self.answers = list(answers)

        def factory(host: Host) -> FakeChannel:
            assert host not in self.channels
            self.channels[host] = FakeChannel(host, self.answers)
            return self.channels[host]

        self.client = GrpcClient(self.tokens, channel_factory=factory)


def test_keepalive_options_match_the_app() -> None:
    options = dict(CHANNEL_OPTIONS)
    assert options["grpc.keepalive_time_ms"] == 30_000
    assert options["grpc.keepalive_timeout_ms"] == 5_000
    assert options["grpc.keepalive_permit_without_calls"] == 1
    assert options["grpc.http2.max_pings_without_data"] == 0


def test_mask_vin() -> None:
    assert mask_vin(TEST_VIN) == "***0001"
    assert TEST_VIN not in mask_vin(TEST_VIN)
    assert mask_vin("ab") == "***"


async def test_stream_metadata_and_channel_reuse() -> None:
    h = Harness()
    request = status_request(DataSource.EXTERIOR, TEST_VIN)

    call = await h.client.async_open_stream(STATUS_METHODS[DataSource.EXTERIOR], request, TEST_VIN)
    await h.client.async_open_stream(STATUS_METHODS[DataSource.EXTERIOR], request, TEST_VIN)
    await h.client.async_open_stream(STATUS_METHODS[DataSource.FUEL], request, TEST_VIN)
    await h.client.async_open_stream(STATUS_METHODS[DataSource.LOCATION], request, TEST_VIN)
    await h.client.async_open_stream(Invocation.LOCK, request, TEST_VIN)

    assert call == "stream-call"
    assert set(h.channels) == {Host.STATUS, Host.LOCATION}
    status_channel = h.channels[Host.STATUS]
    assert [mc.path for mc in status_channel.callables] == [
        "/services.vehiclestates.exterior.ExteriorService/GetExterior",
        "/services.vehiclestates.fuel.FuelService/GetFuel",
        "/invocation.InvocationService/Lock",
    ]
    exterior = status_channel.callables[0]
    assert len(exterior.calls) == 2
    assert exterior.calls[0]["metadata"] == (
        ("authorization", "Bearer tok-1"),
        ("vin", TEST_VIN),
    )
    assert exterior.calls[0]["timeout"] is None
    assert h.channels[Host.LOCATION].callables[0].path == (
        "/dtlinternet.DtlInternetService/StreamLastKnownLocations"
    )


async def test_vin_metadata_follows_the_app() -> None:
    """The app sends no ``vin`` metadata to the pre-cleaning state service or
    to car preferences; every other service we use gets it."""
    h = Harness(preferences_pb2.GetPreferencesResponse())

    await h.client.async_open_stream(
        STATUS_METHODS[DataSource.PRE_CLEANING],
        status_request(DataSource.PRE_CLEANING, TEST_VIN),
        TEST_VIN,
    )
    await h.client.async_open_stream(
        Invocation.PRE_CLEANING, status_request(DataSource.PRE_CLEANING, TEST_VIN), TEST_VIN
    )
    await h.client.async_call(
        GET_PREFERENCES, preferences_pb2.GetPreferencesRequest(vin=TEST_VIN), TEST_VIN
    )

    state, command, preferences = h.channels[Host.STATUS].callables
    assert state.calls[0]["metadata"] == (("authorization", "Bearer tok-1"),)
    assert command.calls[0]["metadata"] == (
        ("authorization", "Bearer tok-1"),
        ("vin", TEST_VIN),
    )
    assert preferences.calls[0]["metadata"] == (("authorization", "Bearer tok-1"),)
    without_vin = {
        method.name
        for method in (*STATUS_METHODS.values(), GET_PREFERENCES)
        if not method.vin_metadata
    }
    assert without_vin == {"GetPreCleaning", "GetPreferences"}


async def test_stream_and_unary_kinds_are_checked() -> None:
    h = Harness()
    request = status_request(DataSource.HEALTH, TEST_VIN)
    with pytest.raises(ValueError):
        await h.client.async_open_stream(STATUS_METHODS[DataSource.HEALTH], request, TEST_VIN)
    with pytest.raises(ValueError):
        await h.client.async_call(STATUS_METHODS[DataSource.EXTERIOR], request, TEST_VIN)


async def test_unary_call() -> None:
    answer = health_pb2.GetHealthResponse(vin=TEST_VIN)
    h = Harness(answer)

    result = await h.client.async_call(
        STATUS_METHODS[DataSource.HEALTH], status_request(DataSource.HEALTH, TEST_VIN), TEST_VIN
    )

    assert result is answer
    mc = h.channels[Host.STATUS].callables[0]
    assert mc.kind == "unary_unary"
    assert mc.path == "/services.vehiclestates.health.HealthService/GetLatestHealth"
    assert mc.calls[0]["timeout"] == 30.0


async def test_unary_call_refreshes_once_on_unauthenticated() -> None:
    answer = health_pb2.GetHealthResponse()
    h = Harness(rpc_error(grpc.StatusCode.UNAUTHENTICATED), answer)

    result = await h.client.async_call(
        STATUS_METHODS[DataSource.HEALTH], status_request(DataSource.HEALTH, TEST_VIN), TEST_VIN
    )

    assert result is answer
    assert h.tokens.refreshes == [42.0]
    calls = h.channels[Host.STATUS].callables[0].calls
    assert [c["metadata"][0][1] for c in calls] == ["Bearer tok-1", "Bearer tok-2"]


@pytest.mark.parametrize(
    ("answers", "error"),
    [
        (
            [rpc_error(grpc.StatusCode.UNAUTHENTICATED), rpc_error(grpc.StatusCode.UNAUTHENTICATED)],
            AuthenticationError,
        ),
        ([rpc_error(grpc.StatusCode.UNIMPLEMENTED, "RNF")], NotSupportedError),
        ([rpc_error(grpc.StatusCode.FAILED_PRECONDITION)], NotSupportedError),
        ([rpc_error(grpc.StatusCode.UNAVAILABLE)], ServiceError),
    ],
)
async def test_unary_call_errors(answers: list[Any], error: type[Exception]) -> None:
    h = Harness(*answers)

    with pytest.raises(error):
        await h.client.async_call(
            STATUS_METHODS[DataSource.HEALTH], status_request(DataSource.HEALTH, TEST_VIN), TEST_VIN
        )


async def test_close_closes_every_channel() -> None:
    h = Harness()
    request = status_request(DataSource.EXTERIOR, TEST_VIN)
    await h.client.async_open_stream(STATUS_METHODS[DataSource.EXTERIOR], request, TEST_VIN)
    await h.client.async_open_stream(STATUS_METHODS[DataSource.LOCATION], request, TEST_VIN)

    await h.client.async_close()

    assert all(channel.closed for channel in h.channels.values())


async def test_real_channel_options_are_accepted() -> None:
    """grpc accepts the options; creating a channel does not connect."""
    channel = grpc.aio.secure_channel(
        str(Host.STATUS), grpc.ssl_channel_credentials(), options=CHANNEL_OPTIONS
    )
    await channel.close()


async def test_closed_client_opens_no_calls() -> None:
    h = Harness()
    await h.client.async_close()

    assert h.client.closed
    request = status_request(DataSource.EXTERIOR, TEST_VIN)
    with pytest.raises(ClientClosedError):
        await h.client.async_open_stream(STATUS_METHODS[DataSource.EXTERIOR], request, TEST_VIN)
    with pytest.raises(ClientClosedError):
        await h.client.async_call(
            STATUS_METHODS[DataSource.HEALTH], status_request(DataSource.HEALTH, TEST_VIN), TEST_VIN
        )
    assert not h.channels  # no channel was opened again


async def test_call_ended_by_close() -> None:
    """grpc.aio ends calls of a closed channel with CancelledError."""
    h = Harness()

    async def close_during_call() -> Any:
        await h.client.async_close()
        raise asyncio.CancelledError

    h.answers.append(close_during_call)
    with pytest.raises(ClientClosedError):
        await h.client.async_call(
            STATUS_METHODS[DataSource.HEALTH], status_request(DataSource.HEALTH, TEST_VIN), TEST_VIN
        )


async def test_cancelled_call_still_cancels() -> None:
    """Cancelling the caller's task is not turned into an error."""
    h = Harness()
    started = asyncio.Event()

    async def hang() -> Any:
        started.set()
        await asyncio.Event().wait()

    h.answers.append(hang)
    task = asyncio.create_task(
        h.client.async_call(
            STATUS_METHODS[DataSource.HEALTH], status_request(DataSource.HEALTH, TEST_VIN), TEST_VIN
        )
    )
    await started.wait()
    await h.client.async_close()
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
