"""State subscriptions: one server stream per data source, reopened by rule.

Like the official app, the integration keeps a stream open for each state
source. The server sends a snapshot right away, pushes changes, and ends the
stream normally about every 120 seconds. Reopen rules:

| How the stream ended                      | What happens                          |
|-------------------------------------------|---------------------------------------|
| OK after a normal lifetime                | reopen at once                        |
| OK after less than NORMAL_MIN_LIFETIME    | back off (guards against a busy loop) |
| OK without a single message               | back off (it carries no state)        |
| UNAUTHENTICATED                           | refresh the token, reopen             |
| FAILED_PRECONDITION, UNIMPLEMENTED        | mark unsupported, stop                |
| any other code, local error, stall        | back off 2, 4, 8 ... 120 s, reopen    |

A stream that lived at least BACKOFF_RESET_AFTER resets the backoff. A stream
still open after STALL_TIMEOUT is treated as stuck: cancelled and reopened.
Every reopen awaits, so a misbehaving server cannot spin the event loop.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from enum import StrEnum
import logging
import time
import traceback
from typing import Final

import grpc
from google.protobuf.message import Message

from .client import NOT_SUPPORTED_CODES, GrpcClient, hide_vin, mask_vin, rpc_details
from .errors import AuthenticationError
from .services import STATUS_METHODS, DataSource, status_request

_LOGGER = logging.getLogger(__name__)

BACKOFF_INITIAL: Final = 2.0
BACKOFF_MAX: Final = 120.0
BACKOFF_RESET_AFTER: Final = 60.0
NORMAL_MIN_LIFETIME: Final = 10.0
STALL_TIMEOUT: Final = 150.0
# Give up (and ask for reauthentication) after this many UNAUTHENTICATED
# endings in a row, each followed by a successful token refresh.
MAX_UNAUTHENTICATED_IN_A_ROW: Final = 3


class StreamState(StrEnum):
    """Lifecycle of a stream, for diagnostics."""

    IDLE = "idle"
    CONNECTING = "connecting"
    OPEN = "open"
    BACKOFF = "backoff"
    UNSUPPORTED = "unsupported"
    AUTH_FAILED = "auth_failed"
    STOPPED = "stopped"


class _End(StrEnum):
    OK = "ok"
    RETRY = "retry"
    UNAUTHENTICATED = "unauthenticated"
    UNSUPPORTED = "unsupported"
    AUTH_FAILED = "auth_failed"


@dataclass(slots=True)
class StreamStats:
    """Counters for diagnostics."""

    state: StreamState = StreamState.IDLE
    opened: int = 0
    messages: int = 0
    pushes: int = 0
    last_message_at: float | None = None
    last_end: str | None = None
    last_error: str | None = None
    next_retry_in: float | None = None


def backoff_delay(attempt: int) -> float:
    """Delay before retry number ``attempt`` (0-based): 2, 4, 8 ... 120 s.

    The exponent is capped too: after a day and a half without a connection it
    would no longer fit into a float.
    """
    return min(BACKOFF_INITIAL * 2.0 ** min(attempt, 10), BACKOFF_MAX)


class StatusStream:
    """Keeps one state stream of one car open.

    ``on_message`` gets every message (snapshots and pushes) and must not
    block. ``on_disconnected`` is called each time the stream has to wait
    before it reopens; the next message means the connection is back. Run
    ``async_run`` as a background task, or use start/async_stop.
    """

    def __init__(
        self,
        client: GrpcClient,
        source: DataSource,
        vin: str,
        on_message: Callable[[DataSource, Message], None],
        *,
        on_unsupported: Callable[[DataSource], None] | None = None,
        on_auth_failed: Callable[[AuthenticationError], None] | None = None,
        on_disconnected: Callable[[DataSource], None] | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        clock: Callable[[], float] = time.monotonic,
        stall_timeout: float = STALL_TIMEOUT,
    ) -> None:
        method = STATUS_METHODS[source]
        self._client = client
        self._source = source
        self._vin = vin
        self._method = method
        self._on_message = on_message
        self._on_unsupported = on_unsupported
        self._on_auth_failed = on_auth_failed
        self._on_disconnected = on_disconnected
        self._sleep = sleep
        self._clock = clock
        self._stall_timeout = stall_timeout
        self._task: asyncio.Task[None] | None = None
        self.stats = StreamStats()
        self._log_name = f"{source} stream of {mask_vin(vin)}"

    @property
    def source(self) -> DataSource:
        """The data source."""
        return self._source

    def start(self) -> asyncio.Task[None]:
        """Run in a new task."""
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self.async_run(), name=self._log_name)
        return self._task

    async def async_stop(self) -> None:
        """Cancel the task started by start() and wait for it."""
        if (task := self._task) is None:
            return
        self._task = None
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            if (current := asyncio.current_task()) is not None and current.cancelling():
                raise

    async def async_run(self) -> None:
        """Keep the stream open until cancelled, unsupported or unauthenticated."""
        attempt = 0
        unauthenticated = 0
        try:
            while True:
                started = self._clock()
                messages = self.stats.messages
                end = await self._async_run_once()
                lived = self._clock() - started
                # The server sends a snapshot at once, so this one worked
                worked = lived >= NORMAL_MIN_LIFETIME and self.stats.messages > messages
                if lived >= BACKOFF_RESET_AFTER:
                    attempt = 0

                if end is _End.UNSUPPORTED:
                    self.stats.state = StreamState.UNSUPPORTED
                    _LOGGER.info("%s is not supported: %s", self._log_name, self.stats.last_error)
                    if self._on_unsupported is not None:
                        self._on_unsupported(self._source)
                    return

                if end is not _End.UNAUTHENTICATED or worked:
                    unauthenticated = 0

                if end is _End.UNAUTHENTICATED:
                    if unauthenticated >= MAX_UNAUTHENTICATED_IN_A_ROW:
                        self._auth_failed(AuthenticationError("token rejected after refresh"))
                        return
                    try:
                        await self._client.async_refresh_token(started)
                    except AuthenticationError as err:
                        self._auth_failed(err)
                        return
                    except Exception as err:  # noqa: BLE001 - network trouble while refreshing
                        self.stats.last_error = hide_vin(
                            f"token refresh failed: {err!r}", self._vin
                        )
                        end = _End.RETRY
                    else:
                        unauthenticated += 1
                        if unauthenticated == 1:
                            await self._sleep(0)
                            continue
                        end = _End.RETRY

                if end is _End.AUTH_FAILED:
                    return

                if end is _End.OK and worked:
                    await self._sleep(0)
                    continue

                delay = backoff_delay(attempt)
                attempt += 1
                self.stats.state = StreamState.BACKOFF
                self.stats.next_retry_in = delay
                _LOGGER.debug(
                    "%s ended (%s, %s) after %.1f s; reopening in %.0f s",
                    self._log_name, self.stats.last_end, self.stats.last_error, lived, delay,
                )
                if self._on_disconnected is not None:
                    self._on_disconnected(self._source)
                await self._sleep(delay)
                self.stats.next_retry_in = None
        finally:
            if self.stats.state not in (StreamState.UNSUPPORTED, StreamState.AUTH_FAILED):
                self.stats.state = StreamState.STOPPED

    def _auth_failed(self, err: AuthenticationError) -> None:
        self.stats.state = StreamState.AUTH_FAILED
        self.stats.last_error = hide_vin(str(err), self._vin)
        _LOGGER.debug(
            "%s stopped: authentication failed: %s", self._log_name, self.stats.last_error
        )
        if self._on_auth_failed is not None:
            self._on_auth_failed(err)

    async def _async_run_once(self) -> _End:
        """Open the stream, deliver its messages, and report how it ended."""
        self.stats.state = StreamState.CONNECTING
        call = None
        try:
            call = await self._client.async_open_stream(
                self._method, status_request(self._source, self._vin), self._vin
            )
            self.stats.opened += 1
            async with asyncio.timeout(self._stall_timeout):
                async for message in call:
                    self.stats.state = StreamState.OPEN
                    self._deliver(message)
        except grpc.aio.AioRpcError as err:
            code = err.code()
            self.stats.last_end = code.name
            self.stats.last_error = rpc_details(err, self._vin)
            if code == grpc.StatusCode.UNAUTHENTICATED:
                return _End.UNAUTHENTICATED
            if code in NOT_SUPPORTED_CODES:
                return _End.UNSUPPORTED
            return _End.RETRY
        except TimeoutError:
            self.stats.last_end = "STALLED"
            self.stats.last_error = f"still open after {self._stall_timeout:.0f} s"
            return _End.RETRY
        except AuthenticationError as err:
            # The proactive token refresh before opening was refused.
            self.stats.last_end = "AUTH"
            self._auth_failed(err)
            return _End.AUTH_FAILED
        except asyncio.CancelledError:
            raise
        except Exception as err:  # noqa: BLE001 - keep the subscription alive
            self.stats.last_end = "ERROR"
            self.stats.last_error = hide_vin(repr(err), self._vin)
            _LOGGER.debug(
                "%s failed: %s", self._log_name, hide_vin(traceback.format_exc(), self._vin)
            )
            return _End.RETRY
        finally:
            if call is not None and not call.done():
                call.cancel()
        self.stats.last_end = grpc.StatusCode.OK.name
        self.stats.last_error = None
        return _End.OK

    def _deliver(self, message: Message) -> None:
        self.stats.messages += 1
        self.stats.last_message_at = time.time()
        if getattr(message, "id", ""):
            self.stats.pushes += 1
        try:
            self._on_message(self._source, message)
        except Exception:
            _LOGGER.exception("Error handling a message from the %s", self._log_name)
