"""Tests for the REST services: requests, capability table, driving journal."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
import json
import traceback
from typing import Any

import aiohttp
import pytest

from custom_components.volvo_cars_cn.api.capabilities import (
    Capability,
    VehicleCapabilities,
    async_get_capabilities,
    parse_capabilities,
)
from custom_components.volvo_cars_cn.api.errors import AuthenticationError, ServiceError
from custom_components.volvo_cars_cn.api.rest import VehicleRestClient
from custom_components.volvo_cars_cn.api.services import Host
from custom_components.volvo_cars_cn.api.trips import Trip, async_get_last_trip, parse_last_trip

from .fakes import TEST_VIN

STATUS_URL = "https://cepmobtoken.prod.c3.volvocars.com.cn"
LOCATION_URL = "https://cepmobtoken.lbs.prod.c3.volvocars.com.cn"


class FakeTokens:
    """Hands out tok-1, then a new token after each refresh."""

    def __init__(self, refresh_error: Exception | None = None) -> None:
        self.refreshes: list[float | None] = []
        self.refresh_error = refresh_error

    async def async_get_grpc_token(self) -> str:
        return f"tok-{len(self.refreshes) + 1}"

    async def async_force_refresh(self, since: float | None = None) -> str:
        if self.refresh_error is not None:
            raise self.refresh_error
        self.refreshes.append(since)
        return await self.async_get_grpc_token()

    def monotonic(self) -> float:
        return 42.0


class FakeResponse:
    def __init__(self, status: int, body: Any) -> None:
        self.status = status
        self._body = body

    async def text(self, errors: str = "strict") -> str:
        if isinstance(self._body, bytes):
            return self._body.decode("utf-8", errors)
        return self._body if isinstance(self._body, str) else json.dumps(self._body)

    async def __aenter__(self) -> FakeResponse:
        return self

    async def __aexit__(self, *exc: object) -> None:
        return None


class FakeSession:
    """Records requests; answers with (status, body) or raises."""

    def __init__(self, *answers: Any) -> None:
        self.answers = list(answers)
        self.requests: list[dict[str, Any]] = []

    def request(self, method: str, url: Any, **kwargs: Any) -> FakeResponse:
        self.requests.append({"method": method, "url": str(url), **kwargs})
        answer = self.answers.pop(0)
        if isinstance(answer, BaseException):
            raise answer
        return FakeResponse(*answer)


def trip(end: int, minutes: int = 10, meters: int = 5000, liters: float = 0.4) -> dict[str, Any]:
    """A journal item that ended ``end`` seconds after the epoch. Made up."""
    return {
        "id": f"trip-{end}",
        "category": "UNASSIGNED",
        "tripDetails": [
            {
                "distance": meters,
                "fuelConsumption": liters,
                "startOdometer": 1_000_000,
                "endOdometer": 1_000_000 + meters,
                "startTime": (end - minutes * 60) * 1000,
                "endTime": end * 1000,
                "endPosition": {"streetAddress": "Made-up Road 1"},
            }
        ],
    }


async def test_capability_request() -> None:
    session = FakeSession((200, [{"vin": TEST_VIN, "supportsAirPurification": True}]))
    tokens = FakeTokens()

    table = await async_get_capabilities(VehicleRestClient(session, tokens))

    assert table[TEST_VIN].supports(Capability.AIR_PURIFICATION) is True
    (request,) = session.requests
    assert request["method"] == "GET"
    assert request["url"] == f"{STATUS_URL}/car-information/car"
    assert request["headers"]["authorization"] == "Bearer tok-1"
    assert "vin" not in request["headers"]
    # The token must not follow a redirect to another host
    assert request["allow_redirects"] is False
    assert tokens.refreshes == []


def test_parse_capabilities() -> None:
    """Only flags are kept, by VIN; missing flags are unknown."""
    table = parse_capabilities(
        [
            {
                "vin": TEST_VIN,
                "supportsAirPurification": True,
                "supportsDrivingJournal": False,
                "supportsUpdateStatus": None,
                "reportsAvgSpeed": True,
                "userIsOwner": True,
                "modelName": "XC60",
                "engineRemoteStartMaxRuntimeMinutes": 15,
            },
            {"supportsAirPurification": True},
            "junk",
        ]
    )

    assert list(table) == [TEST_VIN]
    car = table[TEST_VIN]
    assert car.supports(Capability.AIR_PURIFICATION) is True
    assert car.supports(Capability.DRIVING_JOURNAL) is False
    assert car.supports(Capability.UPDATE_STATUS) is None
    assert car.supports(Capability.FUEL_RANGE) is None
    assert car.supported == ["reportsAvgSpeed", "supportsAirPurification"]
    assert VehicleCapabilities().supports(Capability.AIR_PURIFICATION) is None
    # Several: all are needed, and one "no" settles it
    assert car.supports(Capability.AIR_PURIFICATION, Capability.AVERAGE_SPEED) is True
    assert car.supports(Capability.AIR_PURIFICATION, Capability.FUEL_RANGE) is None
    assert car.supports(Capability.FUEL_RANGE, Capability.DRIVING_JOURNAL) is False
    assert VehicleCapabilities().supports() is True


@pytest.mark.parametrize(
    ("engine_type", "fuel_tank", "battery"),
    [
        ("PETROL", True, False),
        ("PETROL_HYBRID", True, True),
        ("ELECTRIC", False, True),
        ("SOMETHING_NEW", True, True),
        (None, None, None),
    ],
)
def test_engine_type(
    engine_type: str | None, fuel_tank: bool | None, battery: bool | None
) -> None:
    """The engine type says whether the car has a tank and a traction battery."""
    car = parse_capabilities([{"vin": TEST_VIN, "engineType": engine_type}])[TEST_VIN]
    assert car.engine_type == engine_type
    assert car.supports(Capability.FUEL_TANK) is fuel_tank
    assert car.supports(Capability.TRACTION_BATTERY) is battery


@pytest.mark.parametrize(
    ("volume", "liters"),
    [(60, 60), (60.5, 60.5), (0, None), (-1, None), (None, None), ("60", None), (True, None)],
)
def test_fuel_tank_volume(volume: object, liters: float | None) -> None:
    """The size of the tank, if the table has a usable one."""
    car = parse_capabilities([{"vin": TEST_VIN, "fuelTankVolume": volume}])[TEST_VIN]
    assert car.fuel_tank_liters == liters
    assert car.supports(Capability.FUEL_TANK_VOLUME) is (liters is not None)

    car = parse_capabilities(
        [{"vin": TEST_VIN, "engineType": "PETROL", "fuelTankVolume": volume}]
    )[TEST_VIN]
    assert car.fuel_tank_liters == liters
    assert car.engine_type == "PETROL"


def test_capability_table_must_be_a_list() -> None:
    with pytest.raises(ServiceError):
        parse_capabilities({"error": "x"})


async def test_last_trip_request() -> None:
    session = FakeSession((200, {"meta": None, "trips": [trip(2000), trip(9000), trip(5000)]}))

    last = await async_get_last_trip(VehicleRestClient(session, FakeTokens()), TEST_VIN)

    assert last == Trip(
        started_at=datetime.fromtimestamp(8400, UTC),
        ended_at=datetime.fromtimestamp(9000, UTC),
        distance_meters=5000,
        fuel_consumption_liters=0.4,
        end_odometer_meters=1_005_000,
        duration=timedelta(minutes=10),
    )
    assert last.average_fuel_consumption == pytest.approx(8.0)
    (request,) = session.requests
    assert request["url"] == (
        f"{LOCATION_URL}/journallog-trip-api/vehicles/{TEST_VIN}/trips"
        "?quantity=5&tripsWithoutLocations=INCLUDE"
    )
    assert request["headers"]["vin"] == TEST_VIN


def test_merged_trip_is_not_counted_twice() -> None:
    """The whole trip comes first, then the parts it was merged from."""
    merged = trip(9000, minutes=100, meters=12_000, liters=1.0)
    merged["tripDetails"] += trip(9000, minutes=20, meters=7000, liters=0.6)["tripDetails"]
    merged["tripDetails"] += trip(3600, minutes=10, meters=5000, liters=0.4)["tripDetails"]

    last = parse_last_trip({"trips": [merged]})

    assert last is not None
    assert (last.distance_meters, last.fuel_consumption_liters) == (12000, 1.0)
    assert (last.started_at.timestamp(), last.ended_at.timestamp()) == (3000, 9000)
    assert last.duration == timedelta(minutes=30)  # without the stop in between
    assert last.end_odometer_meters == 1_012_000


def test_empty_journal_and_bad_trips() -> None:
    assert parse_last_trip({"trips": []}) is None
    # A trip without an end, without legs, or that is no object is skipped
    unfinished = trip(9000)
    unfinished["tripDetails"][0]["endTime"] = None
    bad = [unfinished, {"id": "x", "tripDetails": []}, {"id": "y"}, None]
    last = parse_last_trip({"trips": [*bad, trip(3000)]})
    assert last is not None and last.ended_at.timestamp() == 3000
    for data in (None, [], {}, {"trips": None}):
        with pytest.raises(ServiceError):
            parse_last_trip(data)


def test_trip_without_distance_has_no_average() -> None:
    last = parse_last_trip({"trips": [trip(1000, meters=0, liters=0)]})
    assert last is not None and last.average_fuel_consumption is None


async def get(session: FakeSession, tokens: FakeTokens) -> Any:
    return await VehicleRestClient(session, tokens).async_get(
        Host.LOCATION, f"/x/{TEST_VIN}", name="thing", vin=TEST_VIN
    )


async def test_expired_token_is_refreshed_once() -> None:
    session = FakeSession((401, ""), (200, {"ok": 1}))
    tokens = FakeTokens()

    assert await get(session, tokens) == {"ok": 1}

    assert tokens.refreshes == [42.0]
    assert [r["headers"]["authorization"] for r in session.requests] == [
        "Bearer tok-1",
        "Bearer tok-2",
    ]


async def test_lost_session_is_an_authentication_error() -> None:
    session = FakeSession((401, ""))
    with pytest.raises(AuthenticationError):
        await get(session, FakeTokens(AuthenticationError("signed out")))


@pytest.mark.parametrize(
    "answers",
    [
        # Still refused after a good refresh: not a lost session
        [(401, ""), (401, "")],
        [(403, "")],
        [(302, "")],
        [(500, "oops")],
        [(200, "<html>")],
        [(502, "网关错误".encode("gbk"))],
        [(200, "网关错误".encode("gbk"))],
        [aiohttp.ClientConnectionError(f"https://host.invalid/x/{TEST_VIN}")],
        [TimeoutError()],
    ],
)
async def test_errors_do_not_name_the_car(answers: list[Any]) -> None:
    with pytest.raises(ServiceError) as err:
        await get(FakeSession(*answers), FakeTokens())
    assert str(err.value).startswith("thing: ")
    assert TEST_VIN not in "".join(traceback.format_exception(err.value))
