"""Tests for API gateway signing, login, token refresh and the token manager.

The signing key and secret here are made up.
"""

from __future__ import annotations

import asyncio
import base64
from datetime import UTC, datetime
import hashlib
import hmac
import json
from typing import Any

import aiohttp
import pytest
from yarl import URL

from custom_components.volvo_cars_cn.api.auth import (
    APIG_APP_KEY,
    APIG_APP_SECRET,
    ApigSigner,
    IamClient,
    TokenManager,
    TokenSet,
    normalize_phone,
)
from custom_components.volvo_cars_cn.api.errors import (
    ApiError,
    AuthenticationError,
    CannotConnectError,
    TokenExpiredError,
)

KEY = "test-key"
SECRET = "test-secret"
NOW = datetime(2026, 12, 15, 8, 30, 45, tzinfo=UTC)


def make_jwt(exp: float) -> str:
    def part(data: dict[str, Any]) -> str:
        return base64.urlsafe_b64encode(json.dumps(data).encode()).decode().rstrip("=")

    return f"{part({'alg': 'none'})}.{part({'exp': int(exp)})}.sig"


# -- signing ------------------------------------------------------------------


def test_signer_requires_credentials() -> None:
    with pytest.raises(ValueError):
        ApigSigner("", "")


def test_sign_get_with_query() -> None:
    signer = ApigSigner(KEY, SECRET)
    url = URL("https://api.example.test/app/iam/api/v1/refreshToken?refreshToken=a%2Fb%2Bc%3D&z=1&b=x%20y", encoded=True)

    headers = signer.sign("GET", url, {"X-Ca-Version": "1.0", "apikey": " volvoKey "}, now=NOW)

    assert headers["X-Sdk-Date"] == "20261215T083045Z"
    assert headers["host"] == "api.example.test"
    assert headers["x-sdk-content-sha256"] == "UNSIGNED-PAYLOAD"
    assert "content-length" not in headers

    signed = "apikey;host;x-ca-version;x-sdk-content-sha256;x-sdk-date"
    canonical = "\n".join(
        [
            "GET",
            "/app/iam/api/v1/refreshToken/",
            "b=x%20y&refreshToken=a%2Fb%2Bc%3D&z=1",
            "apikey:volvoKey\n"
            "host:api.example.test\n"
            "x-ca-version:1.0\n"
            "x-sdk-content-sha256:UNSIGNED-PAYLOAD\n"
            "x-sdk-date:20261215T083045Z\n",
            signed,
            "UNSIGNED-PAYLOAD",
        ]
    )
    string_to_sign = "SDK-HMAC-SHA256\n20261215T083045Z\n" + hashlib.sha256(canonical.encode()).hexdigest()
    signature = hmac.new(SECRET.encode(), string_to_sign.encode(), hashlib.sha256).hexdigest()
    assert headers["v587sign"] == (
        f"SDK-HMAC-SHA256 Access={KEY}, SignedHeaders={signed}, Signature={signature}"
    )


def test_sign_post_sets_content_length_and_ignores_body() -> None:
    signer = ApigSigner(KEY, SECRET)
    url = URL("https://api.example.test/app/iam/api/v1/auth")

    a = signer.sign("POST", url, {}, b'{"a":1}', now=NOW)
    b = signer.sign("POST", url, {}, b'{"a":2}', now=NOW)

    assert a["content-length"] == "7"
    # UNSIGNED-PAYLOAD: same length, same headers, same signature.
    assert a["v587sign"] == b["v587sign"]
    assert "content-length" in a["v587sign"]


def test_sign_keeps_existing_host_and_path_slash() -> None:
    signer = ApigSigner(KEY, SECRET)
    lowered = {"host": "h"}
    assert (
        signer.canonical_request("get", URL("https://h/a/"), lowered, ["host"]).split("\n")[1]
        == "/a/"
    )
    headers = signer.sign("GET", URL("https://other/x"), {"Host": "h"}, now=NOW)
    assert headers["Host"] == "h"
    assert "host" not in headers


# -- tokens -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("13800138000", "008613800138000"),
        ("138 0013 8000", "008613800138000"),
        ("+8613800138000", "008613800138000"),
        ("008613800138000", "008613800138000"),
    ],
)
def test_normalize_phone(raw: str, expected: str) -> None:
    assert normalize_phone(raw) == expected


def test_normalize_phone_rejects_garbage() -> None:
    with pytest.raises(ValueError):
        normalize_phone("+1+2")


def test_tokenset_prefers_global_token_and_reads_expiry() -> None:
    jwt = make_jwt(2_000_000_000)
    tokens = TokenSet.from_response(
        {"accessToken": "acc", "refreshToken": "ref", "globalAccessToken": jwt}
    )
    assert tokens.grpc_token == jwt
    assert tokens.grpc_token_expires_at == 2_000_000_000
    assert TokenSet.from_dict(tokens.as_dict()) == tokens


def test_tokenset_falls_back_and_merges() -> None:
    old = TokenSet("acc", "ref", "glob")
    new = TokenSet.from_response({"accessToken": "acc2"}, previous=old)
    assert new == TokenSet("acc2", "ref", "glob")
    plain = TokenSet("opaque", "ref")
    assert plain.grpc_token == "opaque"
    assert plain.grpc_token_expires_at is None


def test_tokenset_requires_tokens() -> None:
    with pytest.raises(ApiError):
        TokenSet.from_response({"accessToken": "acc"})


# -- IAM client ---------------------------------------------------------------


class FakeResponse:
    def __init__(self, status: int, body: Any, headers: dict[str, str] | None = None) -> None:
        self.status = status
        self._body = body
        self.headers = headers or {}

    async def text(self) -> str:
        return self._body if isinstance(self._body, str) else json.dumps(self._body)

    async def __aenter__(self) -> FakeResponse:
        return self

    async def __aexit__(self, *exc) -> None:
        return None


class FakeSession:
    """Records requests; answers from a list of (status, body) or exceptions."""

    def __init__(self, *answers: Any) -> None:
        self.answers = list(answers)
        self.requests: list[dict[str, Any]] = []

    def request(self, method: str, url: URL, **kwargs: Any) -> FakeResponse:
        self.requests.append({"method": method, "url": url, **kwargs})
        answer = self.answers.pop(0)
        if isinstance(answer, BaseException):
            raise answer
        return FakeResponse(*answer)


def ok(data: dict[str, Any], **extra: Any) -> tuple[int, dict[str, Any]]:
    return 200, {"code": "200", "success": True, "data": data, **extra}


TOKENS = {"accessToken": "acc", "refreshToken": "ref", "globalAccessToken": "glob"}


async def test_login_request() -> None:
    session = FakeSession(ok(TOKENS))
    iam = IamClient(session, ApigSigner(KEY, SECRET), base_url="https://api.example.test")

    result = await iam.async_login("13800138000", "pw")

    assert result.tokens == TokenSet("acc", "ref", "glob")
    assert result.account_id is None
    req = session.requests[0]
    assert req["method"] == "POST"
    assert str(req["url"]) == "https://api.example.test/app/iam/api/v1/auth"
    assert json.loads(req["data"]) == {
        "authType": "password",
        "phoneNumber": "008613800138000",
        "password": "pw",
    }
    headers = req["headers"]
    assert headers["apikey"] == "volvoKey"
    assert headers["content-length"] == str(len(req["data"]))
    assert headers["v587sign"].startswith(f"SDK-HMAC-SHA256 Access={KEY}, ")


async def test_refresh_request_encodes_token_in_query() -> None:
    session = FakeSession(ok({"accessToken": "acc2", "globalAccessToken": "glob2"}))
    iam = IamClient(session, ApigSigner(KEY, SECRET), base_url="https://api.example.test")

    tokens = await iam.async_refresh(TokenSet("acc", "r/e+f=", "glob"))

    assert tokens == TokenSet("acc2", "r/e+f=", "glob2")
    req = session.requests[0]
    assert req["method"] == "GET"
    assert req["data"] is None
    assert req["url"].raw_query_string == "refreshToken=r%2Fe%2Bf%3D"
    assert req["url"].query["refreshToken"] == "r/e+f="


async def test_code_zero_without_success_flag_is_success() -> None:
    session = FakeSession((200, {"code": 0, "data": TOKENS}))
    iam = IamClient(session, ApigSigner(KEY, SECRET))
    assert (await iam.async_login("13800138000", "pw")).tokens.access_token == "acc"


@pytest.mark.parametrize(
    ("extra", "account_id"),
    [
        ({"userId": 123, "memberId": "m"}, "123"),
        ({"userId": "", "memberId": "m"}, "m"),
        ({"customerId": "c"}, "c"),
    ],
)
async def test_login_account_id(extra: dict[str, Any], account_id: str) -> None:
    iam = IamClient(FakeSession(ok({**TOKENS, **extra})), ApigSigner(KEY, SECRET))
    assert (await iam.async_login("13800138000", "pw")).account_id == account_id


async def test_login_without_data_is_api_error() -> None:
    iam = IamClient(FakeSession(ok([])), ApigSigner(KEY, SECRET))
    with pytest.raises(ApiError):
        await iam.async_login("13800138000", "pw")


async def test_get_vehicles_request() -> None:
    cars = [{"vinCode": "TESTVIN0000000001", "seriesName": "XC60"}, "junk"]
    session = FakeSession(ok(cars))
    iam = IamClient(session, ApigSigner(KEY, SECRET), base_url="https://api.example.test")

    assert await iam.async_get_vehicles("acc") == [cars[0]]

    req = session.requests[0]
    assert req["method"] == "GET"
    assert str(req["url"]) == (
        "https://api.example.test/app/account/vehicles/api/v1/owner/listBindCar"
    )
    assert req["headers"]["authorization"] == "Bearer acc"
    assert "authorization" in req["headers"]["v587sign"]


async def test_get_vehicles_needs_a_list() -> None:
    iam = IamClient(FakeSession(ok({"vinCode": "x"})), ApigSigner(KEY, SECRET))
    with pytest.raises(ApiError):
        await iam.async_get_vehicles("acc")


@pytest.mark.parametrize(
    "answer",
    [
        (200, {"code": "40105", "success": False}),
        (200, {"resultCode": "App300008", "success": False}),
        (401, {"errCode": "10001"}),
        (403, "", {"X-Ca-Error-Code": "A403JE"}),
    ],
)
async def test_expired_access_token(answer: tuple[Any, ...]) -> None:
    iam = IamClient(FakeSession(answer), ApigSigner(KEY, SECRET))
    with pytest.raises(TokenExpiredError):
        await iam.async_get_vehicles("acc")


async def test_revoked_refresh_token_needs_reauth() -> None:
    """The phone app logged in again: HTTP 424 with code 401."""
    session = FakeSession((424, {"code": 401, "message": "token invalid"}))
    iam = IamClient(session, ApigSigner(KEY, SECRET))

    with pytest.raises(AuthenticationError):
        await iam.async_refresh(TokenSet("acc", "ref"))


@pytest.mark.parametrize(
    "answer",
    [
        (200, {"code": "500", "success": False, "message": "busy"}),
        (502, "<html>bad gateway</html>"),
        (200, "not json"),
        (200, {"code": "200", "success": True, "data": None}),
        aiohttp.ClientConnectionError("down"),
        TimeoutError(),
    ],
)
async def test_refresh_transient_errors_are_api_errors(answer: Any) -> None:
    iam = IamClient(FakeSession(answer), ApigSigner(KEY, SECRET))

    with pytest.raises(ApiError):
        await iam.async_refresh(TokenSet("acc", "ref"))


async def test_login_refused() -> None:
    session = FakeSession((200, {"code": "10001", "success": False, "message": "wrong password"}))
    iam = IamClient(session, ApigSigner(KEY, SECRET))

    with pytest.raises(AuthenticationError, match="wrong password"):
        await iam.async_login("13800138000", "bad")


async def test_token_expired_codes_only_count_with_a_token() -> None:
    """Login has no access token, so code 10001 is a refused login."""
    session = FakeSession((200, {"code": "10001", "success": False}))
    iam = IamClient(session, ApigSigner(KEY, SECRET))

    with pytest.raises(AuthenticationError):
        await iam.async_login("13800138000", "bad")


@pytest.mark.parametrize(
    "answer", [(503, "down"), (200, "not json"), aiohttp.ClientConnectionError("down")]
)
async def test_login_trouble_is_not_auth_error(answer: Any) -> None:
    iam = IamClient(FakeSession(answer), ApigSigner(KEY, SECRET))

    with pytest.raises(ApiError) as exc_info:
        await iam.async_login("13800138000", "pw")
    assert not isinstance(exc_info.value, AuthenticationError)


async def test_network_error_is_cannot_connect() -> None:
    iam = IamClient(FakeSession(TimeoutError()), ApigSigner(KEY, SECRET))

    with pytest.raises(CannotConnectError):
        await iam.async_refresh(TokenSet("acc", "ref"))


# -- token manager ------------------------------------------------------------


class FakeIam:
    def __init__(self, *results: Any, delay: float = 0) -> None:
        self.results = list(results)
        self.calls: list[TokenSet] = []
        self.delay = delay

    async def async_refresh(self, tokens: TokenSet) -> TokenSet:
        self.calls.append(tokens)
        await asyncio.sleep(self.delay)
        result = self.results.pop(0)
        if isinstance(result, BaseException):
            raise result
        return result


class Clock:
    def __init__(self, now: float) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


async def test_token_not_refreshed_while_valid() -> None:
    wall = Clock(1_000_000)
    iam = FakeIam()
    manager = TokenManager(iam, TokenSet("acc", "ref", make_jwt(wall.now + 31)), wall_clock=wall)

    assert await manager.async_get_grpc_token() == manager.tokens.global_access_token
    assert iam.calls == []


async def test_token_refreshed_shortly_before_expiry() -> None:
    wall = Clock(1_000_000)
    fresh = TokenSet("acc2", "ref2", make_jwt(wall.now + 3600))
    iam = FakeIam(fresh)
    saved: list[TokenSet] = []
    manager = TokenManager(
        iam, TokenSet("acc", "ref", make_jwt(wall.now + 29)), on_refresh=saved.append, wall_clock=wall
    )

    assert await manager.async_get_grpc_token() == fresh.global_access_token
    assert saved == [fresh]
    assert len(iam.calls) == 1


async def test_concurrent_refreshes_share_one_request() -> None:
    mono = Clock(500.0)
    fresh = TokenSet("acc2", "ref2", "glob2")
    iam = FakeIam(fresh, delay=0.01)
    manager = TokenManager(iam, TokenSet("acc", "ref", "glob"), monotonic=mono)

    since = mono()
    mono.now += 1
    results = await asyncio.gather(*(manager.async_force_refresh(since=since) for _ in range(6)))

    assert results == ["glob2"] * 6
    assert len(iam.calls) == 1


async def test_refresh_again_for_calls_started_after_last_refresh() -> None:
    mono = Clock(500.0)
    iam = FakeIam(TokenSet("a2", "r2", "g2"), TokenSet("a3", "r3", "g3"))
    manager = TokenManager(iam, TokenSet("acc", "ref", "glob"), monotonic=mono)

    await manager.async_force_refresh(since=mono())
    mono.now += 10
    assert await manager.async_force_refresh(since=mono()) == "g3"
    assert len(iam.calls) == 2


async def test_refresh_refused_propagates() -> None:
    iam = FakeIam(AuthenticationError("revoked"))
    saved: list[TokenSet] = []
    manager = TokenManager(iam, TokenSet("acc", "ref", "glob"), on_refresh=saved.append)

    with pytest.raises(AuthenticationError):
        await manager.async_force_refresh()
    assert saved == []
    assert manager.tokens == TokenSet("acc", "ref", "glob")


def test_bad_jwt_payload_has_no_expiry() -> None:
    assert TokenSet("a", "r", "x.!!!.y").grpc_token_expires_at is None
    assert TokenSet("a", "r", "x.bnVsbA.y").grpc_token_expires_at is None  # payload: null


async def test_refused_with_auth_code_needs_reauth() -> None:
    session = FakeSession((200, {"code": "401", "success": False, "message": "expired"}))
    iam = IamClient(session, ApigSigner(KEY, SECRET))

    with pytest.raises(AuthenticationError):
        await iam.async_refresh(TokenSet("acc", "ref"))


async def test_opaque_token_is_not_refreshed_proactively() -> None:
    iam = FakeIam()
    manager = TokenManager(iam, TokenSet("opaque", "ref"))

    assert await manager.async_get_grpc_token() == "opaque"
    assert iam.calls == []


async def test_default_signer_uses_the_app_key() -> None:
    session = FakeSession((200, {"code": "200", "success": True, "data": TOKENS}))
    iam = IamClient(session)

    await iam.async_refresh(TokenSet("acc", "ref"))

    header = session.requests[0]["headers"]["v587sign"]
    assert header.startswith(f"SDK-HMAC-SHA256 Access={APIG_APP_KEY}, ")
    assert APIG_APP_KEY and APIG_APP_SECRET
