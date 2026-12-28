"""REST calls to the vehicle services.

A few services answer HTTPS GET with JSON instead of gRPC. They live on the
same hosts and take the same bearer token as the gRPC calls.
"""

from __future__ import annotations

from collections.abc import Mapping
from http import HTTPStatus
import json
from typing import Any, Final

import aiohttp
from yarl import URL

from .auth import REQUEST_TIMEOUT, USER_AGENT
from .client import TokenProvider
from .errors import ServiceError
from .services import Host

ACCEPT: Final = "application/json; charset=utf-8"


class VehicleRestClient:
    """GET requests to the vehicle service hosts."""

    def __init__(self, session: aiohttp.ClientSession, tokens: TokenProvider) -> None:
        self._session = session
        self._tokens = tokens

    async def async_get(
        self,
        host: Host,
        path: str,
        *,
        name: str,
        vin: str | None = None,
        params: Mapping[str, str] | None = None,
    ) -> Any:
        """Return the JSON answer; refresh the token and retry once on HTTP 401.

        Raises AuthenticationError if that refresh shows the session is gone.
        A 401 after a good refresh is a ServiceError: these extra services
        must not make the user sign in again while the streams work.

        Errors carry ``name`` instead of the path, which may contain the VIN.
        Redirects are not followed, so the token only goes to ``host``.
        """
        url = URL.build(scheme="https", host=str(host).partition(":")[0], path=path, query=params)
        for attempt in range(2):
            started = self._tokens.monotonic()
            headers = {
                "accept": ACCEPT,
                "authorization": f"Bearer {await self._tokens.async_get_grpc_token()}",
                "user-agent": USER_AGENT,
            }
            if vin is not None:
                headers["vin"] = vin
            try:
                async with self._session.request(
                    "GET", url, headers=headers, timeout=REQUEST_TIMEOUT, allow_redirects=False
                ) as resp:
                    status = resp.status
                    text = await resp.text(errors="replace")
            except (aiohttp.ClientError, TimeoutError) as err:
                # The error may contain the URL and headers, so it must not get
                # into a log, not even as the cause.
                raise ServiceError(f"{name}: {type(err).__name__}") from None
            if status == HTTPStatus.UNAUTHORIZED and attempt == 0:
                await self._tokens.async_force_refresh(since=started)
                continue
            if status != HTTPStatus.OK:
                raise ServiceError(f"{name}: HTTP {status}")
            try:
                return json.loads(text)
            except ValueError as err:
                raise ServiceError(f"{name}: the answer is not JSON") from err
        raise AssertionError("unreachable")
