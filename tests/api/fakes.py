"""Fakes for grpc.aio calls, the gRPC client and time.

All test data is made up. TEST_VIN is not a real VIN.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any

import grpc

TEST_VIN = "TESTVIN0000000001"

HANG = object()
"""Script step: block until the call is cancelled."""


@dataclass(frozen=True)
class Advance:
    """Script step: move the fake clock forward."""

    seconds: float


def rpc_error(code: grpc.StatusCode, details: str = "") -> grpc.aio.AioRpcError:
    """An AioRpcError as grpc.aio raises it when a call ends with ``code``."""
    return grpc.aio.AioRpcError(code, grpc.aio.Metadata(), grpc.aio.Metadata(), details)


class FakeClock:
    """A monotonic clock that only moves when told to."""

    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class FakeCall:
    """Stand-in for grpc.aio.UnaryStreamCall, driven by a script.

    Steps: a message is yielded; Advance moves the clock; an exception is
    raised (an AioRpcError ends the call with that code); HANG blocks until
    the call is cancelled. When the script runs out the call ends with OK.
    """

    def __init__(self, script: Iterable[Any] = (), clock: FakeClock | None = None) -> None:
        self._script = list(script)
        self._clock = clock
        self.cancelled = False
        self.finished = False
        self._hang = asyncio.Event()

    def cancel(self) -> bool:
        self.cancelled = True
        self._hang.set()
        return True

    def done(self) -> bool:
        return self.cancelled or self.finished

    def __aiter__(self) -> FakeCall:
        return self

    async def __anext__(self) -> Any:
        while self._script:
            step = self._script.pop(0)
            if isinstance(step, Advance):
                assert self._clock is not None
                self._clock.advance(step.seconds)
                continue
            if isinstance(step, BaseException):
                self.finished = True
                raise step
            if step is HANG:
                await self._hang.wait()
                raise asyncio.CancelledError
            await asyncio.sleep(0)
            return step
        self.finished = True
        raise StopAsyncIteration


@dataclass
class FakeClient:
    """Stand-in for GrpcClient.

    ``calls`` is what each async_open_stream returns in turn (a FakeCall, or
    an exception to raise). Once it runs out, async_open_stream cancels the
    running task, which ends StatusStream.async_run with CancelledError.
    """

    calls: list[Any] = field(default_factory=list)
    clock: FakeClock = field(default_factory=FakeClock)
    refresh_error: BaseException | None = None
    opened: list[tuple[Any, Any, str]] = field(default_factory=list)
    returned: list[FakeCall] = field(default_factory=list)
    refreshes: list[float] = field(default_factory=list)
    closed: bool = False

    async def async_open_stream(self, method, request, vin, *, timeout=None):
        self.opened.append((method, request, vin))
        if not self.calls:
            raise asyncio.CancelledError
        nxt = self.calls.pop(0)
        if isinstance(nxt, BaseException):
            raise nxt
        self.returned.append(nxt)
        return nxt

    def monotonic(self) -> float:
        return self.clock()

    async def async_refresh_token(self, since: float) -> None:
        self.refreshes.append(since)
        if self.refresh_error is not None:
            raise self.refresh_error


class RecordingSleep:
    """Fake asyncio.sleep: records delays, advances the clock, yields once."""

    def __init__(self, clock: FakeClock) -> None:
        self.clock = clock
        self.delays: list[float] = []

    async def __call__(self, delay: float) -> None:
        self.delays.append(delay)
        self.clock.advance(delay)
        await asyncio.sleep(0)
