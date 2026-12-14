"""Account login, token refresh and API gateway request signing.

The account API (IAM) sits behind an API gateway that wants every request
signed with SDK-HMAC-SHA256, the same scheme as the official app. The gRPC
services take the account's global access token as a bearer token.

Only password login on the native app session is implemented. That session
is shared with the phone app: one login signs the other out.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
import hashlib
import hmac
import json
import logging
import time
from typing import Any, Final
from urllib.parse import quote

import aiohttp
from yarl import URL

from .errors import (
    ApiError,
    AuthenticationError,
    CannotConnectError,
    RequestRefusedError,
    TokenExpiredError,
)

_LOGGER = logging.getLogger(__name__)

IAM_BASE_URL: Final = "https://apigateway.digitalvolvo.com"
LOGIN_PATH: Final = "/app/iam/api/v1/auth"
REFRESH_PATH: Final = "/app/iam/api/v1/refreshToken"
VEHICLES_PATH: Final = "/app/account/vehicles/api/v1/owner/listBindCar"

# API gateway signing credentials built into the official app (its "prod"
# environment). Every copy of the app ships them, so they are not a secret of
# the user.
APIG_APP_KEY: Final = "204114990"
APIG_APP_SECRET: Final = "bjGqb3TvEEZ8W8QhoyhEH4IenwCnc4JQ"

# Refresh the gRPC token once it expires within this many seconds, like the
# official app.
TOKEN_REFRESH_MARGIN: Final = 30.0

REQUEST_TIMEOUT: Final = aiohttp.ClientTimeout(total=30)

ALGORITHM: Final = "SDK-HMAC-SHA256"
SDK_DATE_HEADER: Final = "X-Sdk-Date"
CONTENT_SHA256_HEADER: Final = "x-sdk-content-sha256"
UNSIGNED_PAYLOAD: Final = "UNSIGNED-PAYLOAD"
SIGNATURE_HEADER: Final = "v587sign"
SDK_DATE_FORMAT: Final = "%Y%m%dT%H%M%SZ"

# Business codes the gateway uses for "not authenticated".
_AUTH_ERROR_CODES: Final = frozenset({"401", "403"})

# Signs of an expired access token on an authorized request, as the official
# app checks them: this gateway error header value, or one of these codes.
_TOKEN_EXPIRED_HEADER: Final = "X-Ca-Error-Code"
_TOKEN_EXPIRED_HEADER_VALUE: Final = "A403JE"
_TOKEN_EXPIRED_CODES: Final = frozenset({"40105", "10001", "App300008"})

# Login response fields that identify the account, in order of preference.
_ACCOUNT_ID_KEYS: Final = ("userId", "uid", "memberId", "customerId")


def _encode(value: str) -> str:
    """Percent-encode everything except RFC 3986 unreserved characters."""
    return quote(value, safe="-_.~")


class ApigSigner:
    """Signs requests for the API gateway (SDK-HMAC-SHA256).

    The payload is never hashed: like the official app, every request carries
    ``x-sdk-content-sha256: UNSIGNED-PAYLOAD``. All request headers are
    signed. The result goes into the ``v587sign`` header, because
    ``authorization`` is used for the bearer token.
    """

    def __init__(
        self, app_key: str = APIG_APP_KEY, app_secret: str = APIG_APP_SECRET
    ) -> None:
        if not app_key or not app_secret:
            raise ValueError("API gateway signing key and secret are required")
        self._app_key = app_key
        self._app_secret = app_secret.encode()

    def sign(
        self,
        method: str,
        url: URL,
        headers: Mapping[str, str],
        body: bytes | None = None,
        *,
        now: datetime | None = None,
    ) -> dict[str, str]:
        """Return a copy of headers with the signing headers added."""
        out = dict(headers)
        date = (now or datetime.now(UTC)).strftime(SDK_DATE_FORMAT)
        out[SDK_DATE_HEADER] = date
        if not any(key.lower() == "host" for key in out):
            out["host"] = url.host or ""
        out[CONTENT_SHA256_HEADER] = UNSIGNED_PAYLOAD
        if body is not None:
            out["content-length"] = str(len(body))

        lowered = {key.lower(): str(value).strip() for key, value in out.items()}
        signed_headers = sorted(lowered)
        canonical = self.canonical_request(method, url, lowered, signed_headers)
        string_to_sign = "\n".join(
            (ALGORITHM, date, hashlib.sha256(canonical.encode()).hexdigest())
        )
        signature = hmac.new(self._app_secret, string_to_sign.encode(), hashlib.sha256).hexdigest()
        out[SIGNATURE_HEADER] = (
            f"{ALGORITHM} Access={self._app_key}, "
            f"SignedHeaders={';'.join(signed_headers)}, Signature={signature}"
        )
        return out

    @staticmethod
    def canonical_request(
        method: str,
        url: URL,
        lowered_headers: Mapping[str, str],
        signed_headers: list[str],
    ) -> str:
        """Build the canonical request string."""
        path = url.raw_path or "/"
        if not path.endswith("/"):
            path += "/"
        query = "&".join(
            f"{_encode(key)}={_encode(value)}"
            for key, value in sorted(url.query.items())
        )
        header_lines = "".join(f"{key}:{lowered_headers[key]}\n" for key in signed_headers)
        return "\n".join(
            (
                method.upper(),
                path,
                query,
                header_lines,
                ";".join(signed_headers),
                lowered_headers.get(CONTENT_SHA256_HEADER, UNSIGNED_PAYLOAD),
            )
        )


def _jwt_expiry(token: str) -> float | None:
    """Return the ``exp`` claim of a JWT, or None if it is not a JWT."""
    parts = token.split(".")
    if len(parts) != 3:
        return None
    payload = parts[1] + "=" * (-len(parts[1]) % 4)
    try:
        claims = json.loads(base64.urlsafe_b64decode(payload))
    except (ValueError, binascii.Error):
        return None
    exp = claims.get("exp") if isinstance(claims, dict) else None
    return float(exp) if isinstance(exp, int | float) else None


@dataclass(frozen=True, slots=True)
class TokenSet:
    """Tokens of one account session."""

    access_token: str
    refresh_token: str
    global_access_token: str | None = None

    @property
    def grpc_token(self) -> str:
        """Bearer token for the gRPC services."""
        return self.global_access_token or self.access_token

    @property
    def grpc_token_expires_at(self) -> float | None:
        """Expiry of the gRPC token (epoch seconds), if it is a JWT."""
        return _jwt_expiry(self.grpc_token)

    @classmethod
    def from_response(cls, data: Mapping[str, Any], previous: TokenSet | None = None) -> TokenSet:
        """Build from an IAM response; fields it lacks keep previous values."""
        access = data.get("accessToken") or (previous.access_token if previous else None)
        refresh = data.get("refreshToken") or (previous.refresh_token if previous else None)
        global_token = data.get("globalAccessToken") or (
            previous.global_access_token if previous else None
        )
        if not access or not refresh:
            raise ApiError("Token response is missing accessToken or refreshToken")
        return cls(access, refresh, global_token)

    def as_dict(self) -> dict[str, str | None]:
        """Serialize for storage in the config entry."""
        return {
            "access_token": self.access_token,
            "refresh_token": self.refresh_token,
            "global_access_token": self.global_access_token,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> TokenSet:
        """Inverse of as_dict."""
        return cls(data["access_token"], data["refresh_token"], data.get("global_access_token"))


@dataclass(frozen=True, slots=True)
class LoginResult:
    """Tokens and account ID from a password login."""

    tokens: TokenSet
    account_id: str | None


def normalize_phone(phone: str) -> str:
    """Return the phone number the way the official app sends it (0086 + number)."""
    number = "".join(ch for ch in phone if ch.isdigit() or ch == "+")
    for prefix in ("+86", "0086"):
        if number.startswith(prefix):
            number = number[len(prefix) :]
            break
    if not number.isdigit():
        raise ValueError("Invalid phone number")
    return f"0086{number}"


class IamClient:
    """The account API: login and token refresh."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        signer: ApigSigner | None = None,
        *,
        base_url: str = IAM_BASE_URL,
    ) -> None:
        self._session = session
        self._signer = signer or ApigSigner()
        self._base_url = base_url.rstrip("/")

    async def async_login(self, phone: str, password: str) -> LoginResult:
        """Log in with phone number and password.

        This takes over the account's native app session and signs the phone
        app out. Raises AuthenticationError if the login is refused.
        """
        body = {
            "authType": "password",
            "phoneNumber": normalize_phone(phone),
            "password": password,
        }
        try:
            data = await self._async_request("POST", LOGIN_PATH, json_body=body)
        except RequestRefusedError as err:
            raise AuthenticationError(str(err)) from err
        data = _expect_dict(LOGIN_PATH, data)
        account_id = next(
            (str(data[key]) for key in _ACCOUNT_ID_KEYS if data.get(key) not in (None, "")),
            None,
        )
        return LoginResult(TokenSet.from_response(data), account_id)

    async def async_refresh(self, tokens: TokenSet) -> TokenSet:
        """Refresh the session tokens.

        Raises AuthenticationError if the refresh token was revoked, which
        happens when the phone app logs in again.
        """
        data = await self._async_request(
            "GET", REFRESH_PATH, query={"refreshToken": tokens.refresh_token}
        )
        return TokenSet.from_response(_expect_dict(REFRESH_PATH, data), previous=tokens)

    async def async_get_vehicles(self, access_token: str) -> list[dict[str, Any]]:
        """Return the raw list of cars bound to the account.

        Raises TokenExpiredError when the access token has to be refreshed.
        """
        data = await self._async_request("GET", VEHICLES_PATH, access_token=access_token)
        if not isinstance(data, list):
            raise ApiError(f"{VEHICLES_PATH}: data is not a list")
        return [item for item in data if isinstance(item, dict)]

    def _base_headers(self) -> dict[str, str]:
        return {
            "X-Ca-Timestamp": str(int(time.time() * 1000)),
            "X-Ca-Version": "1.0",
            "platform": "android",
            "content-type": "application/json; charset=utf-8",
            "accept": "application/json; charset=utf-8",
            "apikey": "volvoKey",
        }

    async def _async_request(
        self,
        method: str,
        path: str,
        *,
        query: Mapping[str, str] | None = None,
        json_body: Mapping[str, Any] | None = None,
        access_token: str | None = None,
    ) -> Any:
        raw = self._base_url + path
        if query:
            raw += "?" + "&".join(f"{_encode(k)}={_encode(v)}" for k, v in sorted(query.items()))
        url = URL(raw, encoded=True)
        body = (
            json.dumps(json_body, ensure_ascii=False, separators=(",", ":")).encode()
            if json_body is not None
            else None
        )
        headers = self._base_headers()
        if access_token is not None:
            headers["authorization"] = f"Bearer {access_token}"
        headers = self._signer.sign(method, url, headers, body)
        try:
            async with self._session.request(
                method, url, headers=headers, data=body, timeout=REQUEST_TIMEOUT
            ) as resp:
                status = resp.status
                error_header = resp.headers.get(_TOKEN_EXPIRED_HEADER)
                text = await resp.text()
        except (aiohttp.ClientError, TimeoutError) as err:
            raise CannotConnectError(f"Cannot reach the account API: {err!r}") from err

        try:
            payload = json.loads(text) if text else None
        except ValueError:
            payload = None
        if access_token is not None and _token_expired(error_header, payload):
            raise TokenExpiredError(f"{path}: access token expired", http_status=status)
        return _parse_response(path, status, payload)


def _code(body: Mapping[str, Any]) -> str | None:
    code = body.get("errCode") or body.get("code")
    return None if code is None else str(code)


def _token_expired(error_header: str | None, payload: Any) -> bool:
    if error_header == _TOKEN_EXPIRED_HEADER_VALUE:
        return True
    if not isinstance(payload, dict):
        return False
    codes = {str(payload[key]) for key in ("resultCode", "code", "errCode") if key in payload}
    return not codes.isdisjoint(_TOKEN_EXPIRED_CODES)


def _expect_dict(path: str, data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ApiError(f"{path}: response has no data")
    return data


def _parse_response(path: str, http_status: int, payload: Any) -> Any:
    """Unwrap ``{code, success, message, data}`` and return data, or raise."""
    body = payload if isinstance(payload, dict) else {}
    code = _code(body)
    message = body.get("message") or body.get("msg") or body.get("errMsg") or ""

    # A revoked refresh token answers HTTP 424 with code 401.
    if http_status in (401, 403) or (http_status == 424 and code in _AUTH_ERROR_CODES):
        raise AuthenticationError(f"{path}: HTTP {http_status}, code {code}: {message}")
    if http_status >= 400 or not isinstance(payload, dict):
        raise ApiError(
            f"{path}: HTTP {http_status}, code {code}: {message}",
            code=code,
            http_status=http_status,
        )

    success = body.get("success")
    if success is None:
        success = code in ("200", "0")
    if not success:
        if code in _AUTH_ERROR_CODES:
            raise AuthenticationError(f"{path}: code {code}: {message}")
        raise RequestRefusedError(f"{path}: code {code}: {message}", code=code)

    data = body.get("data")
    if data is None:
        raise ApiError(f"{path}: response has no data", code=code)
    return data


class TokenManager:
    """Keeps the session tokens fresh and hands out the gRPC bearer token.

    One refresh runs at a time. Persist new tokens through ``on_refresh``.
    """

    def __init__(
        self,
        iam: IamClient,
        tokens: TokenSet,
        *,
        on_refresh: Callable[[TokenSet], None] | None = None,
        wall_clock: Callable[[], float] = time.time,
        monotonic: Callable[[], float] = time.monotonic,
    ) -> None:
        self._iam = iam
        self._tokens = tokens
        self._on_refresh = on_refresh
        self._wall_clock = wall_clock
        self._monotonic = monotonic
        self._lock = asyncio.Lock()
        self._refreshed_at: float | None = None

    @property
    def tokens(self) -> TokenSet:
        """Current tokens."""
        return self._tokens

    def _expires_soon(self) -> bool:
        expires_at = self._tokens.grpc_token_expires_at
        if expires_at is None:
            return False
        return expires_at - self._wall_clock() < TOKEN_REFRESH_MARGIN

    async def async_get_grpc_token(self) -> str:
        """Return the gRPC bearer token, refreshing it first if it is about to expire."""
        if self._expires_soon():
            await self.async_force_refresh(since=self._monotonic())
        return self._tokens.grpc_token

    async def async_force_refresh(self, since: float | None = None) -> str:
        """Refresh the tokens, e.g. after a call failed with UNAUTHENTICATED.

        ``since`` is the monotonic time the failing call was started. If a
        refresh finished after that, the call just used an old token and no
        new refresh is needed.
        """
        async with self._lock:
            if (
                since is not None
                and self._refreshed_at is not None
                and self._refreshed_at >= since
            ):
                return self._tokens.grpc_token
            _LOGGER.debug("Refreshing tokens")
            self._tokens = await self._iam.async_refresh(self._tokens)
            self._refreshed_at = self._monotonic()
        if self._on_refresh is not None:
            self._on_refresh(self._tokens)
        return self._tokens.grpc_token

    def monotonic(self) -> float:
        """The clock ``since`` is measured with."""
        return self._monotonic()


__all__ = [
    "APIG_APP_KEY",
    "APIG_APP_SECRET",
    "ApigSigner",
    "IamClient",
    "LoginResult",
    "TokenManager",
    "TokenSet",
    "normalize_phone",
]
