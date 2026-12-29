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
from dataclasses import dataclass, replace
from datetime import UTC, datetime
import hashlib
import hmac
import json
import logging
import re
import secrets
import time
import uuid
from typing import Any, Final
from urllib.parse import quote, urlsplit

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
# The official app version and platform whose request headers this client sends.
APP_VERSION: Final = "5.72.0"
APP_PLATFORM: Final = "iOS"
USER_AGENT: Final = f"vca_ios/{APP_VERSION}"
REFRESH_PATH: Final = "/app/iam/api/v1/refreshToken"
VEHICLES_PATH: Final = "/app/account/vehicles/api/v1/owner/listBindCar"
# The app sends its API key only to the login and token refresh endpoints.
_API_KEY_PATHS: Final = frozenset({LOGIN_PATH, REFRESH_PATH})

# API gateway signing credentials built into the official app (its "prod"
# environment). Every copy of the app ships them, so they are not a secret of
# the user.
APIG_APP_KEY: Final = "204114990"
APIG_APP_SECRET: Final = "bjGqb3TvEEZ8W8QhoyhEH4IenwCnc4JQ"

# Refresh the gRPC token once it expires within this many seconds, like the
# official app.
TOKEN_REFRESH_MARGIN: Final = 30.0
# When a refresh brought no gRPC token, wait this long before asking again.
MISSING_TOKEN_RETRY: Final = 60.0

REQUEST_TIMEOUT: Final = aiohttp.ClientTimeout(total=30)

ALGORITHM: Final = "SDK-HMAC-SHA256"
SDK_DATE_HEADER: Final = "X-Sdk-Date"
CONTENT_SHA256_HEADER: Final = "x-sdk-content-sha256"
UNSIGNED_PAYLOAD: Final = "UNSIGNED-PAYLOAD"
SIGNATURE_HEADER: Final = "v587sign"
SDK_DATE_FORMAT: Final = "%Y%m%dT%H%M%SZ"

# The official app signs out on any HTTP 424 from the account API, whatever
# the body says. A revoked refresh token (the phone app logged in again)
# answers 424 with errCode App300005. Other error statuses fail the request
# without signing out.
SESSION_GONE_STATUS: Final = 424

# Signs of an expired access token on an authorized request, exactly as the
# official app checks them; it then refreshes and repeats the request.
_TOKEN_EXPIRED_HEADER: Final = "X-Ca-Error-Code"
_TOKEN_EXPIRED_HEADER_VALUE: Final = "A403JE"  # with HTTP 403
_TOKEN_EXPIRED_RESULT_CODE: Final = "40105"  # body resultCode, any status
_TOKEN_EXPIRED_CODE: Final = "10001"  # body code, any status
_TOKEN_EXPIRED_ERR_CODE: Final = "App300008"  # body errCode, with HTTP 403

# The app's "uuid" header: SHA-256 hex of a random string and the time,
# made once per process and never stored.
_PROCESS_UUID: Final = hashlib.sha256(
    f"{secrets.token_urlsafe(16)}{int(time.time() * 1000)}".encode()
).hexdigest()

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


_TOKEN_FIELDS: Final = ("accessToken", "refreshToken", "globalAccessToken", "jwtToken")
_BASE64URL: Final = re.compile(r"[A-Za-z0-9_-]*")
_TIME_CLAIMS: Final = frozenset({"exp", "iat", "nbf", "auth_time"})


def _json_type(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "bool"
    for kind, name in ((int, "int"), (float, "float"), (str, "str"), (list, "list")):
        if isinstance(value, kind):
            return name
    return "object"


def _decode_segment(segment: str) -> Any:
    return json.loads(base64.urlsafe_b64decode(segment + "=" * (-len(segment) % 4)))


def _claim_shape(key: str, value: Any) -> str:
    if key == "iss" and isinstance(value, str):
        return f"str, host {urlsplit(value).hostname or 'none'}"
    if key in _TIME_CLAIMS and isinstance(value, int | float) and not isinstance(value, bool):
        return f"{_json_type(value)} ({'ms' if value > 10**11 else 's'})"
    return _json_type(value)


def describe_token(token: str | None) -> str:
    """Describe the format of a token for logs, never its value.

    For a JWT: segment lengths, header fields (with the alg and typ values),
    claim names and types and the issuer host. Claim values can be personal,
    so they stay out.
    """
    if not token:
        return "missing"
    parts = token.split(".")
    facts = [f"{len(token)} chars", f"{len(parts)} parts"]
    if token != token.strip():
        facts.append("surrounding whitespace")
    if not all(_BASE64URL.fullmatch(part) for part in parts):
        facts.append("characters outside base64url")
    if len(parts) != 3:
        return f"not a JWT ({', '.join(facts)})"
    try:
        header = _decode_segment(parts[0])
        claims = _decode_segment(parts[1])
    except (ValueError, binascii.Error):
        return f"not a JWT: not JSON ({', '.join(facts)})"
    facts.append(f"segments {[len(part) for part in parts]}")
    if isinstance(header, dict):
        fields = (
            f"{key}={value[:20]!r}"
            if key in ("alg", "typ") and isinstance(value, str)
            else f"{key}: {_json_type(value)}"
            for key, value in header.items()
        )
        facts.append(f"header {{{', '.join(fields)}}}")
    else:
        facts.append(f"header {_json_type(header)}")
    if isinstance(claims, dict):
        shapes = (f"{key}: {_claim_shape(key, value)}" for key, value in claims.items())
        facts.append(f"claims {{{', '.join(shapes)}}}")
    else:
        facts.append(f"claims {_json_type(claims)}")
    return f"JWT ({', '.join(facts)})"


def describe_token_fields(data: Mapping[str, Any]) -> str:
    """Describe the token fields of a response, never their values."""
    return "; ".join(
        f"{key}: {describe_token(value if isinstance(value, str) else None)}"
        for key in _TOKEN_FIELDS
        for value in (data.get(key),)
    )


@dataclass(frozen=True, slots=True)
class TokenSet:
    """Tokens of one account session."""

    access_token: str
    refresh_token: str
    global_access_token: str | None = None
    # Kept from the token answers; no request of the app needs it.
    jwt_token: str | None = None

    @property
    def grpc_token(self) -> str | None:
        """Bearer token for the gRPC services: globalAccessToken.

        The access token is a different kind of token, for the account API
        only, so there is no fallback to it.
        """
        return self.global_access_token or None

    @property
    def grpc_token_expires_at(self) -> float | None:
        """Expiry of the gRPC token (epoch seconds), if it is a JWT."""
        token = self.grpc_token
        return _jwt_expiry(token) if token else None

    @classmethod
    def from_response(cls, data: Mapping[str, Any]) -> TokenSet:
        """Build from a login or refresh answer.

        Like the official app, an answer replaces all tokens: nothing is kept
        from the previous set.
        """
        access = data.get("accessToken")
        refresh = data.get("refreshToken")
        if not access or not refresh:
            raise ApiError("Token response is missing accessToken or refreshToken")
        return cls(
            access,
            refresh,
            data.get("globalAccessToken") or None,
            data.get("jwtToken") or None,
        )

    def as_dict(self) -> dict[str, str | None]:
        """Serialize for storage in the config entry."""
        return {
            "access_token": self.access_token,
            "refresh_token": self.refresh_token,
            "global_access_token": self.global_access_token,
            "jwt_token": self.jwt_token,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> TokenSet:
        """Inverse of as_dict."""
        return cls(
            data["access_token"],
            data["refresh_token"],
            data.get("global_access_token"),
            data.get("jwt_token"),
        )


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
        device_id: str | None = None,
    ) -> None:
        """Create a client.

        ``device_id`` identifies this installation to the account API, like
        the app's device ID (a lower-case UUID); pass a stable value so every
        request of an installation carries the same one.
        """
        self._session = session
        self._signer = signer or ApigSigner()
        self._base_url = base_url.rstrip("/")
        self._device_id = device_id or str(uuid.uuid4())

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
        except ApiError as err:
            # Any answered refusal (success false or an HTTP 4xx) means the
            # login failed; the app shows what the server said.
            refused = isinstance(err, RequestRefusedError) or (
                err.http_status is not None and 400 <= err.http_status < 500
            )
            if not refused:
                raise
            raise AuthenticationError(
                str(err), code=err.code, server_message=err.server_message
            ) from err
        data = _expect_dict(LOGIN_PATH, data)
        _log_token_fields(LOGIN_PATH, data)
        account_id = next(
            (str(data[key]) for key in _ACCOUNT_ID_KEYS if data.get(key) not in (None, "")),
            None,
        )
        # Like the official app, the gRPC token is not taken from the login
        # answer: the token manager gets one with a token refresh first.
        tokens = replace(TokenSet.from_response(data), global_access_token=None)
        return LoginResult(tokens, account_id)

    async def async_refresh(self, tokens: TokenSet) -> TokenSet:
        """Refresh the session tokens; the answer replaces all of them.

        Raises AuthenticationError on HTTP 424, which is how the account API
        answers a revoked refresh token (the phone app logged in again).
        """
        # The app sends its bearer header on every account API request, the
        # refresh included; the access token may have expired by then.
        data = await self._async_request(
            "GET",
            REFRESH_PATH,
            query={"refreshToken": tokens.refresh_token},
            access_token=tokens.access_token,
            detect_expiry=False,
        )
        data = _expect_dict(REFRESH_PATH, data)
        _log_token_fields(REFRESH_PATH, data)
        return TokenSet.from_response(data)

    async def async_get_vehicles(self, access_token: str) -> list[dict[str, Any]]:
        """Return the raw list of cars bound to the account.

        Raises TokenExpiredError when the access token has to be refreshed.
        """
        data = await self._async_request("GET", VEHICLES_PATH, access_token=access_token)
        if not isinstance(data, list) or not all(isinstance(item, dict) for item in data):
            raise ApiError(f"{VEHICLES_PATH}: data is not a list of cars")
        return data

    def _base_headers(self, path: str, *, has_body: bool) -> dict[str, str]:
        """The headers the official app sends to the account API."""
        headers = {
            "user-agent": USER_AGENT,
            "deviceid": self._device_id,
            "uuid": _PROCESS_UUID,
            "x-ca-timestamp": str(int(time.time() * 1000)),
            "content-type": (
                "application/json" if has_body else "application/json; charset=utf-8"
            ),
            "platform": APP_PLATFORM,
            "accept": "application/json; charset=utf-8",
            "accept-language": "zh",
            "version": APP_VERSION,
            "x-ca-version": "1.0",
        }
        if path in _API_KEY_PATHS:
            headers["apikey"] = "volvoKey"
        return headers

    async def _async_request(
        self,
        method: str,
        path: str,
        *,
        query: Mapping[str, str] | None = None,
        json_body: Mapping[str, Any] | None = None,
        access_token: str | None = None,
        detect_expiry: bool = True,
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
        headers = self._base_headers(path, has_body=body is not None)
        if access_token is not None:
            headers["authorization"] = f"Bearer {access_token}"
        headers = self._signer.sign(method, url, headers, body)
        try:
            # Without redirects the tokens only go to this host.
            async with self._session.request(
                method,
                url,
                headers=headers,
                data=body,
                timeout=REQUEST_TIMEOUT,
                allow_redirects=False,
            ) as resp:
                status = resp.status
                error_header = resp.headers.get(_TOKEN_EXPIRED_HEADER)
                text = await resp.text(errors="replace")
        except (aiohttp.ClientError, TimeoutError) as err:
            # The error may contain the URL and headers, and with them the
            # tokens, so it must not get into a log, not even as the cause.
            raise CannotConnectError(
                f"Cannot reach the account API: {type(err).__name__}"
            ) from None

        try:
            payload = json.loads(text) if text else None
        except ValueError:
            payload = None
        if (
            detect_expiry
            and access_token is not None
            and _token_expired(status, error_header, payload)
        ):
            raise TokenExpiredError(f"{path}: access token expired", http_status=status)
        return _parse_response(path, status, payload)


def _log_token_fields(path: str, data: Mapping[str, Any]) -> None:
    if path == REFRESH_PATH and not data.get("globalAccessToken"):
        # The refresh is where the gRPC token comes from.
        _LOGGER.warning("%s answered without a gRPC token: %s", path, describe_token_fields(data))
    else:
        _LOGGER.debug("%s: %s", path, describe_token_fields(data))


def _code(body: Mapping[str, Any]) -> str | None:
    # errCode is the precise one; code can be 0 or 200, so test for None.
    for key in ("errCode", "code", "error_code"):
        if body.get(key) not in (None, ""):
            return str(body[key])
    return None


def _token_expired(http_status: int, error_header: str | None, payload: Any) -> bool:
    """The official app's test for "refresh the token and repeat"."""
    if http_status == 403 and error_header == _TOKEN_EXPIRED_HEADER_VALUE:
        return True
    if not isinstance(payload, dict):
        return False

    def field(key: str) -> str:
        value = payload.get(key)
        return "" if value is None else str(value)

    return (
        field("resultCode") == _TOKEN_EXPIRED_RESULT_CODE
        or field("code") == _TOKEN_EXPIRED_CODE
        or (http_status == 403 and field("errCode") == _TOKEN_EXPIRED_ERR_CODE)
    )


def _expect_dict(path: str, data: Any) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise ApiError(f"{path}: response has no data")
    return data


def _parse_response(path: str, http_status: int, payload: Any) -> Any:
    """Unwrap ``{code, success, message, data}`` and return data, or raise."""
    body = payload if isinstance(payload, dict) else {}
    code = _code(body)
    message = (
        body.get("message") or body.get("msg") or body.get("errMsg") or body.get("error_msg") or ""
    )

    if http_status == SESSION_GONE_STATUS:
        raise AuthenticationError(
            f"{path}: HTTP {http_status}, code {code}: {message}",
            code=code,
            server_message=message or None,
        )
    if http_status >= 400 or not isinstance(payload, dict):
        raise ApiError(
            f"{path}: HTTP {http_status}, code {code}: {message}",
            code=code,
            http_status=http_status,
            server_message=message or None,
        )

    success = body.get("success")
    if success is None:
        success = code in ("200", "0")
    if not success:
        raise RequestRefusedError(
            f"{path}: code {code}: {message}", code=code, server_message=message or None
        )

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

    async def async_refresh_if_needed(self) -> None:
        """Refresh if the gRPC token is missing or about to expire.

        Like the app: after a login there is no gRPC token yet, and the app
        gets one with a token refresh.
        """
        if not self._tokens.grpc_token:
            await self.async_force_refresh(since=self._monotonic() - MISSING_TOKEN_RETRY)
        elif self._expires_soon():
            await self.async_force_refresh(since=self._monotonic())

    async def async_get_grpc_token(self) -> str:
        """Return the gRPC bearer token, refreshing first if needed.

        Raises ApiError if the account API gives none.
        """
        await self.async_refresh_if_needed()
        token = self._tokens.grpc_token
        if not token:
            raise ApiError(
                "The account API gave no gRPC token (globalAccessToken), "
                "not even on a token refresh"
            )
        return token

    async def async_force_refresh(self, since: float | None = None) -> str | None:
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
    "describe_token",
    "describe_token_fields",
    "normalize_phone",
]
