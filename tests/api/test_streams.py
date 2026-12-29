"""Tests for the state subscriptions and their reopen rules."""

from __future__ import annotations

import asyncio

import grpc
import pytest

from custom_components.volvo_cars_cn.api.errors import AuthenticationError
from custom_components.volvo_cars_cn.api.proto import exterior_pb2, location_pb2
from custom_components.volvo_cars_cn.api.services import STATUS_METHODS, DataSource
from custom_components.volvo_cars_cn.api.streams import (
    BACKOFF_MAX,
    MAX_UNAUTHENTICATED_IN_A_ROW,
    StatusStream,
    StreamState,
    backoff_delay,
)

from .fakes import HANG, TEST_VIN, Advance, FakeCall, FakeClient, RecordingSleep, rpc_error

LOCKED = exterior_pb2.Exterior.LOCK_STATUS_LOCKED
UNLOCKED = exterior_pb2.Exterior.LOCK_STATUS_UNLOCKED


def exterior(lock: int, push_id: str = "") -> exterior_pb2.GetExteriorResponse:
    return exterior_pb2.GetExteriorResponse(
        id=push_id, vin=TEST_VIN, exterior=exterior_pb2.Exterior(central_lock=lock)
    )


class Harness:
    """A StatusStream wired to fakes."""

    def __init__(self, source: DataSource = DataSource.EXTERIOR, **kwargs) -> None:
        self.client = FakeClient()
        self.sleep = RecordingSleep(self.client.clock)
        self.messages: list[tuple[DataSource, object]] = []
        self.unsupported: list[DataSource] = []
        self.auth_failures: list[AuthenticationError] = []
        self.disconnects: list[DataSource] = []
        self.stream = StatusStream(
            self.client,
            source,
            TEST_VIN,
            lambda src, msg: self.messages.append((src, msg)),
            on_unsupported=self.unsupported.append,
            on_auth_failed=self.auth_failures.append,
            on_disconnected=self.disconnects.append,
            sleep=self.sleep,
            clock=self.client.clock,
            **kwargs,
        )

    def call(self, *script) -> FakeCall:
        call = FakeCall(script, self.client.clock)
        self.client.calls.append(call)
        return call

    def fail_open(self, exc: BaseException) -> None:
        self.client.calls.append(exc)

    async def run_until_exhausted(self) -> None:
        """Run until the fake client runs out of calls."""
        with pytest.raises(asyncio.CancelledError):
            await self.stream.async_run()


def test_backoff_delay_doubles_and_caps() -> None:
    assert [backoff_delay(n) for n in range(8)] == [2, 4, 8, 16, 32, 64, 120, 120]
    assert backoff_delay(50) == BACKOFF_MAX
    # Reached after a day and a half without a connection
    assert backoff_delay(5000) == BACKOFF_MAX


async def test_snapshot_and_push_are_delivered() -> None:
    h = Harness()
    h.call(exterior(UNLOCKED), Advance(30), exterior(LOCKED, push_id="push-1"), Advance(90))

    await h.run_until_exhausted()

    assert [msg.exterior.central_lock for _, msg in h.messages] == [UNLOCKED, LOCKED]
    assert {src for src, _ in h.messages} == {DataSource.EXTERIOR}
    stats = h.stream.stats
    assert (stats.opened, stats.messages, stats.pushes) == (1, 2, 1)
    method, request, vin = h.client.opened[0]
    assert method is STATUS_METHODS[DataSource.EXTERIOR]
    assert request.vin == TEST_VIN
    assert vin == TEST_VIN


async def test_location_stream_uses_location_request() -> None:
    h = Harness(DataSource.LOCATION)
    position = location_pb2.Location(longitude=1.5, latitude=2.5)
    h.call(location_pb2.LastParkedLocation(vin=TEST_VIN, location=position), Advance(120))

    await h.run_until_exhausted()

    _, request, _ = h.client.opened[0]
    assert isinstance(request, location_pb2.LastParkedLocationRequest)
    assert request.vin == TEST_VIN
    assert h.stream.stats.pushes == 0
    assert h.messages[0][1].location.latitude == 2.5


async def test_normal_end_reopens_at_once() -> None:
    h = Harness()
    first = h.call(exterior(LOCKED), Advance(120))
    h.call(exterior(LOCKED), Advance(120))

    await h.run_until_exhausted()

    assert len(h.client.opened) == 3
    assert h.sleep.delays == [0, 0]
    assert first.finished and not first.cancelled
    assert h.stream.stats.last_end == "OK"


async def test_quick_normal_end_backs_off() -> None:
    """A server that ends streams right away must not cause a busy loop."""
    h = Harness()
    h.call(Advance(1))
    h.call(exterior(LOCKED), Advance(1))

    await h.run_until_exhausted()

    assert h.sleep.delays == [2, 4]


@pytest.mark.parametrize(
    "code",
    [
        grpc.StatusCode.CANCELLED,
        grpc.StatusCode.UNAVAILABLE,
        grpc.StatusCode.INTERNAL,
        grpc.StatusCode.UNKNOWN,
        grpc.StatusCode.DEADLINE_EXCEEDED,
        grpc.StatusCode.RESOURCE_EXHAUSTED,
    ],
)
async def test_errors_back_off_exponentially(code: grpc.StatusCode) -> None:
    h = Harness()
    for _ in range(3):
        h.call(rpc_error(code, "boom"))

    await h.run_until_exhausted()

    assert h.sleep.delays == [2, 4, 8]
    assert h.stream.stats.last_end == code.name
    assert h.stream.stats.last_error == "boom"


async def test_reports_a_broken_connection_but_not_a_normal_end() -> None:
    """Every wait before a reopen counts; the reopen after a normal end does not."""
    h = Harness()
    h.call(exterior(LOCKED), Advance(120))
    h.fail_open(rpc_error(grpc.StatusCode.UNAVAILABLE))
    h.fail_open(OSError("no network"))
    h.call(exterior(LOCKED), Advance(120))

    await h.run_until_exhausted()

    assert h.disconnects == [DataSource.EXTERIOR] * 2
    assert len(h.messages) == 2


async def test_gateway_reset_after_snapshot_reopens() -> None:
    """CANCELLED from a gateway reset: the official app gives up, we reopen."""
    h = Harness()
    h.call(
        exterior(LOCKED),
        Advance(46),
        rpc_error(
            grpc.StatusCode.CANCELLED,
            "RST_STREAM closed stream. HTTP/2 error code: INTERNAL_ERROR",
        ),
    )
    h.call(exterior(LOCKED), Advance(120))

    await h.run_until_exhausted()

    assert h.sleep.delays == [2, 0]
    assert len(h.messages) == 2


async def test_long_lived_stream_resets_backoff() -> None:
    h = Harness()
    h.call(rpc_error(grpc.StatusCode.UNAVAILABLE))
    h.call(rpc_error(grpc.StatusCode.UNAVAILABLE))
    h.call(exterior(LOCKED), Advance(61), rpc_error(grpc.StatusCode.UNAVAILABLE))
    h.call(rpc_error(grpc.StatusCode.UNAVAILABLE))

    await h.run_until_exhausted()

    assert h.sleep.delays == [2, 4, 2, 4]


async def test_unauthenticated_refreshes_token_and_reopens() -> None:
    h = Harness()
    h.call(Advance(5), rpc_error(grpc.StatusCode.UNAUTHENTICATED))
    h.call(exterior(LOCKED), Advance(120))
    start = h.client.clock()

    await h.run_until_exhausted()

    assert h.client.refreshes == [start]
    assert h.sleep.delays == [0, 0]
    assert len(h.messages) == 1


async def test_unauthenticated_refresh_refused_stops() -> None:
    h = Harness()
    h.client.refresh_error = AuthenticationError("signed in elsewhere")
    h.call(rpc_error(grpc.StatusCode.UNAUTHENTICATED))

    await h.stream.async_run()

    assert h.stream.stats.state is StreamState.AUTH_FAILED
    assert len(h.auth_failures) == 1
    assert len(h.client.opened) == 1


async def test_unauthenticated_refresh_network_error_backs_off() -> None:
    h = Harness()
    h.client.refresh_error = OSError("no route")
    h.call(rpc_error(grpc.StatusCode.UNAUTHENTICATED))

    await h.run_until_exhausted()

    assert h.sleep.delays == [2]
    assert "token refresh failed" in h.stream.stats.last_error


async def test_repeated_unauthenticated_gives_up() -> None:
    h = Harness()
    for _ in range(MAX_UNAUTHENTICATED_IN_A_ROW + 1):
        h.call(rpc_error(grpc.StatusCode.UNAUTHENTICATED))

    await h.stream.async_run()

    assert len(h.client.refreshes) == MAX_UNAUTHENTICATED_IN_A_ROW
    # The first retry is immediate, later ones back off.
    assert h.sleep.delays == [0, 2, 4]
    assert h.stream.stats.state is StreamState.AUTH_FAILED
    assert len(h.auth_failures) == 1


async def test_failed_refreshes_do_not_count_as_rejections() -> None:
    """The account API is down while the token is refused: keep trying."""
    h = Harness()
    h.client.refresh_error = OSError("no route")
    for _ in range(MAX_UNAUTHENTICATED_IN_A_ROW + 3):
        h.call(rpc_error(grpc.StatusCode.UNAUTHENTICATED))
    h.call(exterior(LOCKED), Advance(120))

    await h.run_until_exhausted()

    assert not h.auth_failures
    assert len(h.messages) == 1


async def test_working_stream_starts_the_count_again() -> None:
    """Only refusals in a row mean that the session is gone."""
    h = Harness()
    for _ in range(MAX_UNAUTHENTICATED_IN_A_ROW + 3):
        h.call(exterior(LOCKED), Advance(120), rpc_error(grpc.StatusCode.UNAUTHENTICATED))

    await h.run_until_exhausted()

    assert not h.auth_failures
    assert set(h.sleep.delays) == {0}


async def test_stream_without_messages_backs_off() -> None:
    """It ends normally but carries no state, so it is no connection."""
    h = Harness()
    h.call(Advance(120))
    h.call(exterior(LOCKED), Advance(120))

    await h.run_until_exhausted()

    assert h.sleep.delays == [2, 0]
    assert h.disconnects == [DataSource.EXTERIOR]


async def test_vin_in_a_server_error_is_masked(caplog: pytest.LogCaptureFixture) -> None:
    """The error ends up in the log and in the diagnostics."""
    caplog.set_level("DEBUG")
    h = Harness()
    h.call(rpc_error(grpc.StatusCode.UNAVAILABLE, f"no access to {TEST_VIN}"))
    h.fail_open(OSError(TEST_VIN))
    errors = []
    h.stream._on_disconnected = lambda _source: errors.append(h.stream.stats.last_error)

    await h.run_until_exhausted()

    assert errors == ["no access to ***0001", "OSError('***0001')"]

    h = Harness()
    h.client.refresh_error = OSError(TEST_VIN)
    h.call(rpc_error(grpc.StatusCode.UNAUTHENTICATED))
    await h.run_until_exhausted()
    assert "***0001" in h.stream.stats.last_error

    h = Harness()
    h.client.refresh_error = AuthenticationError(f"{TEST_VIN} was signed out")
    h.call(rpc_error(grpc.StatusCode.UNAUTHENTICATED))
    await h.stream.async_run()
    assert h.stream.stats.last_error == "***0001 was signed out"

    assert "Traceback" in caplog.text
    assert TEST_VIN not in caplog.text


async def test_auth_error_while_opening_stops() -> None:
    """The proactive token refresh before opening was refused."""
    h = Harness()
    h.fail_open(AuthenticationError("refresh token revoked"))

    await h.stream.async_run()

    assert h.stream.stats.state is StreamState.AUTH_FAILED
    assert len(h.auth_failures) == 1


@pytest.mark.parametrize(
    "code", [grpc.StatusCode.FAILED_PRECONDITION, grpc.StatusCode.UNIMPLEMENTED]
)
async def test_not_supported_stops_for_good(code: grpc.StatusCode) -> None:
    h = Harness()
    h.call(rpc_error(code, "RNF"))
    h.call(exterior(LOCKED))

    await h.stream.async_run()

    assert h.unsupported == [DataSource.EXTERIOR]
    assert h.stream.stats.state is StreamState.UNSUPPORTED
    assert len(h.client.opened) == 1
    assert h.sleep.delays == []


async def test_stalled_stream_is_cancelled_and_reopened() -> None:
    h = Harness(stall_timeout=0.05)
    stalled = h.call(exterior(LOCKED), HANG)
    h.call(exterior(UNLOCKED), Advance(120))

    await h.run_until_exhausted()

    assert stalled.cancelled
    assert len(h.messages) == 2
    assert h.sleep.delays == [2, 0]


async def test_local_error_backs_off() -> None:
    h = Harness()
    h.fail_open(RuntimeError("bad channel"))
    h.call(exterior(LOCKED), Advance(120))

    await h.run_until_exhausted()

    assert h.sleep.delays == [2, 0]
    assert len(h.messages) == 1


async def test_callback_error_does_not_break_stream() -> None:
    client = FakeClient()
    sleep = RecordingSleep(client.clock)
    seen = []

    def on_message(source, message):
        seen.append(message)
        if len(seen) == 1:
            raise ValueError("bug in consumer")

    stream = StatusStream(
        client, DataSource.EXTERIOR, TEST_VIN, on_message, sleep=sleep, clock=client.clock
    )
    client.calls.append(FakeCall([exterior(UNLOCKED), exterior(LOCKED), Advance(120)], client.clock))

    with pytest.raises(asyncio.CancelledError):
        await stream.async_run()

    assert len(seen) == 2
    assert sleep.delays == [0]


async def test_stop_cancels_the_open_call() -> None:
    h = Harness()
    call = h.call(exterior(LOCKED), HANG)

    h.stream.start()
    for _ in range(10):
        await asyncio.sleep(0)
    assert h.stream.stats.state is StreamState.OPEN

    await h.stream.async_stop()

    assert call.cancelled
    assert h.stream.stats.state is StreamState.STOPPED
    assert h.sleep.delays == []


async def test_stop_without_start_is_a_no_op() -> None:
    h = Harness()
    await h.stream.async_stop()
    assert h.stream.source is DataSource.EXTERIOR
    assert h.stream.stats.state is StreamState.IDLE
