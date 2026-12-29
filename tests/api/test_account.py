"""Tests for the car list and nicknames."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock

import grpc
import pytest

from custom_components.volvo_cars_cn.api.account import (
    AccountClient,
    Vehicle,
    async_get_nickname,
    parse_vehicles,
)
from custom_components.volvo_cars_cn.api.auth import TokenManager, TokenSet
from custom_components.volvo_cars_cn.api.errors import (
    ApiError,
    NotSupportedError,
    ServiceError,
    TokenExpiredError,
)
from custom_components.volvo_cars_cn.api.proto import preferences_pb2
from custom_components.volvo_cars_cn.api.services import GET_PREFERENCES

from .fakes import TEST_VIN


def test_vehicle_from_api() -> None:
    vehicle = Vehicle.from_api(
        {
            "vinCode": f" {TEST_VIN} ",
            "seriesName": "XC60",
            "modelName": "XC60 B5",
            "modelYear": 2021,
            "licencePlate": "",
            "ignored": "x",
        }
    )
    assert vehicle == Vehicle(
        vin=TEST_VIN, series_name="XC60", model_name="XC60 B5", model_year="2021"
    )
    assert vehicle.model == "XC60"


def test_vehicle_without_vin() -> None:
    with pytest.raises(ApiError):
        Vehicle.from_api({"vinCode": " ", "seriesName": "XC60"})


@pytest.mark.parametrize(
    ("data", "name", "model"),
    [
        ({"seriesName": "XC60"}, "Volvo XC60", "XC60"),
        ({"seriesName": "Volvo S90"}, "Volvo S90", "Volvo S90"),
        ({"modelName": "XC40"}, "Volvo XC40", "XC40"),
        ({}, "Volvo", None),
    ],
)
def test_default_name(data: dict[str, Any], name: str, model: str | None) -> None:
    vehicle = Vehicle.from_api({"vinCode": TEST_VIN, **data})
    assert vehicle.default_name == name
    assert vehicle.model == model


def test_parse_vehicles_refuses_an_incomplete_list() -> None:
    """A car missing from the list would lose its device."""
    with pytest.raises(ApiError):
        parse_vehicles([{"vinCode": TEST_VIN}, {"seriesName": "no vin"}])


def test_parse_vehicles_drops_duplicates() -> None:
    vehicles = parse_vehicles(
        [
            {"vinCode": TEST_VIN, "seriesName": "XC60"},
            {"vinCode": TEST_VIN, "seriesName": "duplicate"},
            {"vinCode": "TESTVIN0000000002"},
        ]
    )
    assert [(v.vin, v.series_name) for v in vehicles] == [
        (TEST_VIN, "XC60"),
        ("TESTVIN0000000002", None),
    ]


class FakeIam:
    def __init__(self, *answers: Any) -> None:
        self.answers = list(answers)
        self.tokens_used: list[str] = []
        self.refreshes = 0

    async def async_get_vehicles(self, access_token: str) -> list[dict[str, Any]]:
        self.tokens_used.append(access_token)
        answer = self.answers.pop(0)
        if isinstance(answer, BaseException):
            raise answer
        return answer

    async def async_refresh(self, tokens: TokenSet) -> TokenSet:
        self.refreshes += 1
        return TokenSet("acc2", tokens.refresh_token, "glob2")


async def test_get_vehicles() -> None:
    iam = FakeIam([{"vinCode": TEST_VIN}])
    manager = TokenManager(iam, TokenSet("acc", "ref", "glob"))  # type: ignore[arg-type]
    account = AccountClient(iam, manager, MagicMock())  # type: ignore[arg-type]

    assert [v.vin for v in await account.async_get_vehicles()] == [TEST_VIN]
    assert iam.tokens_used == ["acc"]


async def test_get_vehicles_refreshes_an_expired_token() -> None:
    iam = FakeIam(TokenExpiredError("expired"), [{"vinCode": TEST_VIN}])
    manager = TokenManager(iam, TokenSet("acc", "ref", "glob"))  # type: ignore[arg-type]
    account = AccountClient(iam, manager, MagicMock())  # type: ignore[arg-type]

    assert [v.vin for v in await account.async_get_vehicles()] == [TEST_VIN]
    assert iam.tokens_used == ["acc", "acc2"]
    assert iam.refreshes == 1


async def test_get_vehicles_first_gets_a_missing_grpc_token() -> None:
    """After a login there is no gRPC token yet; like the app, refresh first."""
    iam = FakeIam([{"vinCode": TEST_VIN}])
    manager = TokenManager(iam, TokenSet("acc", "ref"))  # type: ignore[arg-type]
    account = AccountClient(iam, manager, MagicMock())  # type: ignore[arg-type]

    assert [v.vin for v in await account.async_get_vehicles()] == [TEST_VIN]
    assert iam.refreshes == 1
    assert manager.tokens.global_access_token == "glob2"


def _grpc(answer: Any) -> MagicMock:
    client = MagicMock()
    if isinstance(answer, BaseException):
        client.async_call = AsyncMock(side_effect=answer)
    else:
        client.async_call = AsyncMock(return_value=answer)
    return client


def _preferences(nickname: str) -> preferences_pb2.GetPreferencesResponse:
    return preferences_pb2.GetPreferencesResponse(
        preferences=preferences_pb2.Preferences(nickname=nickname)
    )


async def test_nickname() -> None:
    client = _grpc(_preferences(" 小白 "))
    account = AccountClient(MagicMock(), MagicMock(), client)

    assert await account.async_get_nickname(TEST_VIN) == "小白"
    method, request, vin = client.async_call.await_args.args
    assert method is GET_PREFERENCES
    assert request == preferences_pb2.GetPreferencesRequest(vin=TEST_VIN)
    assert vin == TEST_VIN


@pytest.mark.parametrize(
    "answer",
    [
        _preferences(""),
        preferences_pb2.GetPreferencesResponse(),
        NotSupportedError("no"),
    ],
)
async def test_no_nickname(answer: Any) -> None:
    assert await async_get_nickname(_grpc(answer), TEST_VIN) is None


async def test_nickname_lookup_failed() -> None:
    """A failed lookup is not the same as no nickname."""
    with pytest.raises(ServiceError):
        await async_get_nickname(
            _grpc(ServiceError("down", code=grpc.StatusCode.UNAVAILABLE)), TEST_VIN
        )
