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
import re
import traceback
from typing import Any

import aiohttp
import pytest
from yarl import URL

from custom_components.volvo_cars_cn.api.auth import (
    APIG_APP_KEY,
    APIG_APP_SECRET,
    APP_VERSION,
    ApigSigner,
    IamClient,
    TokenManager,
    TokenSet,
    describe_token,
    describe_token_fields,
    normalize_phone,
)
from custom_components.volvo_cars_cn.api.errors import (
    ApiError,
    AuthenticationError,
    CannotConnectError,
    RequestRefusedError,
    TokenExpiredError,
)

KEY = "test-key"
SECRET = "test-secret"
NOW = datetime(2026, 12, 15, 8, 30, 45, tzinfo=UTC)
REFRESH_TOKEN = "ref-1a2b3c"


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


def test_tokenset_from_an_answer_replaces_everything() -> None:
    """Like the app, a token answer replaces all tokens; nothing is merged."""
    new = TokenSet.from_response({"accessToken": "acc2", "refreshToken": "ref2"})
    assert new == TokenSet("acc2", "ref2", None, None)
    plain = TokenSet("opaque", "ref")
    # The gRPC services refuse the access token, so it is never used there.
    assert plain.grpc_token is None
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

    async def text(self, errors: str = "strict") -> str:
        if isinstance(self._body, bytes):
            return self._body.decode("utf-8", errors)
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

    # Like the app, the gRPC token is left to the token refresh that follows.
    assert result.tokens == TokenSet("acc", "ref", None)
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
    assert headers["content-type"] == "application/json"
    assert headers["content-length"] == str(len(req["data"]))
    assert headers["v587sign"].startswith(f"SDK-HMAC-SHA256 Access={KEY}, ")


async def test_requests_carry_the_app_headers() -> None:
    """Headers as the official app sends them; the device headers never change."""
    session = FakeSession(ok(TOKENS), ok([]))
    iam = IamClient(session, ApigSigner(KEY, SECRET), device_id="dev-1")

    await iam.async_login("13800138000", "pw")
    await iam.async_get_vehicles("acc")

    login, cars = (req["headers"] for req in session.requests)
    assert login["version"] == APP_VERSION
    assert login["user-agent"] == f"vca_ios/{APP_VERSION}"
    assert login["platform"] == "iOS"
    assert login["accept-language"] == "zh"
    assert login["deviceid"] == cars["deviceid"] == "dev-1"
    assert login["uuid"] == cars["uuid"]
    assert re.fullmatch(r"[0-9a-f]{64}", login["uuid"])
    # One "uuid" per process, like the app; it does not come from the device ID.
    other = IamClient(FakeSession(), ApigSigner(KEY, SECRET), device_id="dev-2")
    assert other._base_headers("/x", has_body=False)["uuid"] == login["uuid"]
    assert login["uuid"] != hashlib.sha256(b"dev-1").hexdigest()
    assert cars["content-type"] == "application/json; charset=utf-8"
    # Only the login and the token refresh carry the API key.
    assert "apikey" not in cars
    # Every header is signed, the user agent included.
    assert "SignedHeaders=accept;accept-language;apikey;content-length;content-type;" \
        "deviceid;host;platform;user-agent;uuid;version;x-ca-timestamp;x-ca-version;" \
        "x-sdk-content-sha256;x-sdk-date," in login["v587sign"]


def test_device_id_defaults_to_a_random_stable_uuid() -> None:
    iam = IamClient(FakeSession(), ApigSigner(KEY, SECRET))
    first = iam._base_headers("/x", has_body=False)
    second = iam._base_headers("/x", has_body=False)
    assert first["deviceid"] == second["deviceid"]
    assert re.fullmatch(r"[0-9a-f-]{36}", first["deviceid"])


async def test_refused_login_keeps_the_server_message() -> None:
    session = FakeSession((200, {"success": False, "code": 500, "errCode": "App900028", "errMsg": "网络异常，请重试"}))
    iam = IamClient(session, ApigSigner(KEY, SECRET))

    with pytest.raises(AuthenticationError) as info:
        await iam.async_login("13800138000", "pw")

    assert info.value.code == "App900028"
    assert info.value.server_message == "网络异常，请重试"



async def test_car_list_sends_only_the_bearer() -> None:
    """Like the official app: no X-Token next to the bearer token."""
    session = FakeSession(ok([]))
    iam = IamClient(session, ApigSigner(KEY, SECRET))

    await iam.async_get_vehicles("acc")

    headers = session.requests[0]["headers"]
    assert headers["authorization"] == "Bearer acc"
    assert "x-token" not in {name.lower() for name in headers}


def test_token_set_keeps_the_jwt_token() -> None:
    tokens = TokenSet.from_response({**TOKENS, "jwtToken": "jwt"})
    assert tokens.jwt_token == "jwt"
    assert TokenSet.from_dict(tokens.as_dict()) == tokens
    # A refresh answer without jwtToken drops it, like the app.
    assert TokenSet.from_response({"accessToken": "a2", "refreshToken": "r2"}).jwt_token is None
    # Entries saved before jwt_token existed still load.
    assert TokenSet.from_dict({"access_token": "a", "refresh_token": "r"}).jwt_token is None


async def test_gateway_error_format_is_read() -> None:
    """The API gateway answers with error_code / error_msg."""
    session = FakeSession((401, {"error_code": "APIG.0301", "error_msg": "Incorrect authentication"}))
    iam = IamClient(session, ApigSigner(KEY, SECRET))

    with pytest.raises(AuthenticationError) as info:
        await iam.async_login("13800138000", "pw")

    assert info.value.code == "APIG.0301"
    assert info.value.server_message == "Incorrect authentication"


@pytest.mark.parametrize("status", [400, 401, 403, 500])
async def test_other_http_errors_do_not_sign_out(status: int) -> None:
    """Only HTTP 424 signs the app out; other error statuses fail the request."""
    session = FakeSession(
        (status, {"error_code": "APIG.0301", "error_msg": "Incorrect authentication"})
    )
    iam = IamClient(session, ApigSigner(KEY, SECRET))

    with pytest.raises(ApiError) as info:
        await iam.async_get_vehicles("acc")
    assert not isinstance(info.value, TokenExpiredError)
    assert info.value.http_status == status
    assert info.value.code == "APIG.0301"


@pytest.mark.parametrize(
    "body",
    [
        {"code": 401, "errCode": "App300005", "errMsg": "refreshToken failed"},
        {"code": "200", "success": True, "data": TOKENS},
        {},
        "",
    ],
)
async def test_any_http_424_signs_out(body: Any) -> None:
    """The app signs out on HTTP 424 without looking at the body."""
    for call in ("refresh", "cars"):
        iam = IamClient(FakeSession((424, body)), ApigSigner(KEY, SECRET))
        with pytest.raises(AuthenticationError):
            if call == "refresh":
                await iam.async_refresh(TokenSet("acc", "ref"))
            else:
                await iam.async_get_vehicles("acc")



async def test_revoked_refresh_token_as_the_server_answers_it() -> None:
    """The real answer to a bad refresh token has both code 401 and an errCode."""
    session = FakeSession(
        (424, {"success": False, "code": 401, "errCode": "App300005", "errMsg": "refreshToken failed"})
    )
    iam = IamClient(session, ApigSigner(KEY, SECRET))

    with pytest.raises(AuthenticationError) as info:
        await iam.async_refresh(TokenSet("acc", "bad"))

    assert info.value.code == "App300005"


async def test_refresh_request_encodes_token_in_query() -> None:
    session = FakeSession(
        ok({"accessToken": "acc2", "refreshToken": "ref2", "globalAccessToken": "glob2"})
    )
    iam = IamClient(session, ApigSigner(KEY, SECRET), base_url="https://api.example.test")

    tokens = await iam.async_refresh(TokenSet("acc", "r/e+f=", "glob", "jwt"))

    assert tokens == TokenSet("acc2", "ref2", "glob2", None)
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
    cars = [{"vinCode": "TESTVIN0000000001", "seriesName": "XC60"}]
    session = FakeSession(ok(cars))
    iam = IamClient(session, ApigSigner(KEY, SECRET), base_url="https://api.example.test")

    assert await iam.async_get_vehicles("acc") == cars

    req = session.requests[0]
    assert req["method"] == "GET"
    assert str(req["url"]) == (
        "https://api.example.test/app/account/vehicles/api/v1/owner/listBindCar"
    )
    assert req["headers"]["authorization"] == "Bearer acc"
    assert "authorization" in req["headers"]["v587sign"]


@pytest.mark.parametrize("data", [{"vinCode": "x"}, [{"vinCode": "x"}, "junk"]])
async def test_get_vehicles_needs_a_list_of_cars(data: object) -> None:
    iam = IamClient(FakeSession(ok(data)), ApigSigner(KEY, SECRET))
    with pytest.raises(ApiError):
        await iam.async_get_vehicles("acc")


@pytest.mark.parametrize(
    "answer",
    [
        (403, "", {"X-Ca-Error-Code": "A403JE"}),
        (200, {"resultCode": "40105", "success": False}),
        (401, {"resultCode": 40105}),
        (200, {"code": "10001", "success": False}),
        (401, {"code": 10001}),
        (403, {"errCode": "App300008"}),
    ],
)
async def test_expired_access_token(answer: tuple[Any, ...]) -> None:
    """The app's exact test: refresh the token and repeat the request."""
    iam = IamClient(FakeSession(answer), ApigSigner(KEY, SECRET))
    with pytest.raises(TokenExpiredError):
        await iam.async_get_vehicles("acc")


@pytest.mark.parametrize(
    "answer",
    [
        # The header counts only with HTTP 403.
        (401, "", {"X-Ca-Error-Code": "A403JE"}),
        # So does errCode App300008.
        (200, {"errCode": "App300008", "success": False}),
        # 40105 counts only as resultCode, 10001 only as code.
        (200, {"code": "40105", "success": False}),
        (200, {"resultCode": "10001", "success": False}),
    ],
)
async def test_not_an_expired_access_token(answer: tuple[Any, ...]) -> None:
    iam = IamClient(FakeSession(answer), ApigSigner(KEY, SECRET))
    with pytest.raises(ApiError) as info:
        await iam.async_get_vehicles("acc")
    assert not isinstance(info.value, TokenExpiredError)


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


@pytest.mark.parametrize(
    "error",
    [error(f"?refreshToken={REFRESH_TOKEN}") for error in (TimeoutError, aiohttp.ClientError)],
)
async def test_network_error_does_not_show_the_tokens(error: Exception) -> None:
    """aiohttp errors can contain the URL, which has the refresh token in it."""
    session = FakeSession(error)
    iam = IamClient(session, ApigSigner(KEY, SECRET))

    with pytest.raises(CannotConnectError) as exc_info:
        await iam.async_refresh(TokenSet("acc", REFRESH_TOKEN))

    assert type(error).__name__ in str(exc_info.value)
    assert REFRESH_TOKEN not in "".join(traceback.format_exception(exc_info.value))
    assert session.requests[0]["allow_redirects"] is False


async def test_undecodable_answer_is_an_api_error() -> None:
    """A gateway may answer with an error page in another encoding."""
    iam = IamClient(FakeSession((502, "网关错误".encode("gbk"))), ApigSigner(KEY, SECRET))

    with pytest.raises(ApiError):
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


async def test_refused_refresh_does_not_sign_out() -> None:
    """Without HTTP 424 a refused refresh only fails, as in the app."""
    session = FakeSession((200, {"code": "401", "success": False, "message": "expired"}))
    iam = IamClient(session, ApigSigner(KEY, SECRET))

    with pytest.raises(RequestRefusedError):
        await iam.async_refresh(TokenSet("acc", "ref"))


async def test_opaque_token_is_not_refreshed_proactively() -> None:
    iam = FakeIam()
    manager = TokenManager(iam, TokenSet("acc", "ref", "opaque"))

    assert await manager.async_get_grpc_token() == "opaque"
    assert iam.calls == []


async def test_missing_grpc_token_is_fetched_with_a_refresh() -> None:
    """Like the app's GlobalAccessTokenController: no token, ask for one."""
    iam = FakeIam(TokenSet("acc2", "ref2", "glob2"))
    saved: list[TokenSet] = []
    manager = TokenManager(iam, TokenSet("acc", "ref"), on_refresh=saved.append)

    assert await manager.async_get_grpc_token() == "glob2"
    assert len(iam.calls) == 1
    assert saved == [TokenSet("acc2", "ref2", "glob2")]


async def test_no_grpc_token_even_after_refresh_is_an_error() -> None:
    mono = Clock(500.0)
    iam = FakeIam(TokenSet("acc2", "ref2"), TokenSet("acc3", "ref3"))
    manager = TokenManager(iam, TokenSet("acc", "ref"), monotonic=mono)

    with pytest.raises(ApiError, match="globalAccessToken"):
        await manager.async_get_grpc_token()
    # Within the next minute it does not ask again on every call.
    mono.now += 30
    with pytest.raises(ApiError):
        await manager.async_get_grpc_token()
    assert len(iam.calls) == 1
    mono.now += 31
    with pytest.raises(ApiError):
        await manager.async_get_grpc_token()
    assert len(iam.calls) == 2


async def test_refresh_sends_the_bearer_like_the_app() -> None:
    session = FakeSession((200, {"code": "200", "success": True, "data": TOKENS}))
    iam = IamClient(session, ApigSigner(KEY, SECRET))

    tokens = await iam.async_refresh(TokenSet("acc", "ref", "glob", "jwt"))

    headers = session.requests[0]["headers"]
    assert headers["authorization"] == "Bearer acc"
    assert headers["apikey"] == "volvoKey"
    assert "x-token" not in {name.lower() for name in headers}
    # The gRPC token comes from the refresh answer.
    assert tokens.grpc_token == "glob"


async def test_refresh_with_expired_bearer_is_not_token_expired() -> None:
    """The app's token-expired rule leaves out the refresh itself."""
    session = FakeSession(
        (403, {"code": 403, "success": False, "errCode": "App300008", "errMsg": "Token failure"})
    )
    iam = IamClient(session, ApigSigner(KEY, SECRET))

    with pytest.raises(ApiError) as exc_info:
        await iam.async_refresh(TokenSet("acc", "ref"))
    assert not isinstance(exc_info.value, TokenExpiredError | AuthenticationError)


def b64url(data: Any) -> str:
    return base64.urlsafe_b64encode(json.dumps(data).encode()).decode().rstrip("=")


def test_token_fields_are_described_without_values() -> None:
    header = b64url({"alg": "RS256", "kid": "secret-kid"})
    claims = b64url(
        {"iss": "https://idp.example.test/as", "exp": 2_000_000_000, "sub": "secret-sub",
         "firstName": "secret-name", "aud": ["secret-aud"]}
    )
    jwt = f"{header}.{claims}.c2lnbmF0dXJl"
    text = describe_token_fields(
        {"accessToken": "secret-access", "refreshToken": "", "globalAccessToken": jwt}
    )
    assert text == (
        "accessToken: not a JWT (13 chars, 1 parts); refreshToken: missing; "
        f"globalAccessToken: JWT ({len(jwt)} chars, 3 parts, "
        f"segments {[len(part) for part in jwt.split('.')]}, "
        "header {alg='RS256', kid: str}, "
        "claims {iss: str, host idp.example.test, exp: int (s), sub: str, "
        "firstName: str, aud: list}); "
        "jwtToken: missing"
    )
    assert "secret" not in text


@pytest.mark.parametrize(
    ("token", "expected"),
    [
        (" a.b.c", "surrounding whitespace"),
        ("ab+/.cd.ef", "characters outside base64url"),
        ("abc.def.ghi", "not a JWT: not JSON"),
        (f"{b64url({'alg': 'x'})}.{b64url({'exp': 2_000_000_000_000})}.s", "exp: int (ms)"),
        (f"{b64url({'alg': 'x'})}.{b64url({'exp': '2000000000'})}.s", "exp: str"),
        (f"{b64url([1])}.{b64url(None)}.s", "header list, claims null"),
        (None, "missing"),
    ],
)
def test_token_format_details(token: str | None, expected: str) -> None:
    assert expected in describe_token(token)


async def test_login_leaves_the_grpc_token_to_a_refresh(caplog: pytest.LogCaptureFixture) -> None:
    """The app never uses the login answer's globalAccessToken."""
    session = FakeSession(ok({**TOKENS, "jwtToken": "jwt"}))
    iam = IamClient(session, ApigSigner(KEY, SECRET))

    with caplog.at_level("DEBUG"):
        result = await iam.async_login("13800138000", "pw")

    assert result.tokens == TokenSet("acc", "ref", None, "jwt")
    # The login answer's tokens are still described in the debug log.
    assert "globalAccessToken: not a JWT (4 chars, 1 parts)" in caplog.text
    assert "WARNING" not in caplog.text


async def test_refresh_without_grpc_token_is_logged(caplog: pytest.LogCaptureFixture) -> None:
    session = FakeSession(ok({"accessToken": "acc2", "refreshToken": "ref2"}))
    iam = IamClient(session, ApigSigner(KEY, SECRET))

    tokens = await iam.async_refresh(TokenSet("acc", "ref", "old-glob"))

    # Replaced, not kept: the old gRPC token is gone too.
    assert tokens.grpc_token is None
    assert "answered without a gRPC token" in caplog.text
    assert "globalAccessToken: missing" in caplog.text


async def test_default_signer_uses_the_app_key() -> None:
    session = FakeSession((200, {"code": "200", "success": True, "data": TOKENS}))
    iam = IamClient(session)

    await iam.async_refresh(TokenSet("acc", "ref"))

    header = session.requests[0]["headers"]["v587sign"]
    assert header.startswith(f"SDK-HMAC-SHA256 Access={APIG_APP_KEY}, ")
    assert APIG_APP_KEY and APIG_APP_SECRET
