"""The cars bound to an account, and their nicknames."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import logging
from typing import Any, cast

from .auth import IamClient, TokenManager
from .client import GrpcClient, mask_vin
from .errors import ApiError, NotSupportedError, TokenExpiredError
from .proto import preferences_pb2
from .services import GET_PREFERENCES

_LOGGER = logging.getLogger(__name__)

BRAND = "Volvo"


@dataclass(frozen=True, slots=True)
class Vehicle:
    """A car bound to the account, from the account API's car list."""

    vin: str
    series_name: str | None = None
    model_name: str | None = None
    model_year: str | None = None
    licence_plate: str | None = None

    @classmethod
    def from_api(cls, data: Mapping[str, Any]) -> Vehicle:
        """Build from one item of the car list."""

        def text(key: str) -> str | None:
            value = data.get(key)
            return str(value).strip() or None if value not in (None, "") else None

        vin = text("vinCode")
        if vin is None:
            raise ApiError("car list item has no VIN")
        return cls(
            vin=vin,
            series_name=text("seriesName"),
            model_name=text("modelName"),
            model_year=text("modelYear"),
            licence_plate=text("licencePlate"),
        )

    @property
    def default_name(self) -> str:
        """Name to use when the car has no nickname: brand plus series."""
        series = self.series_name or self.model_name
        if not series:
            return BRAND
        if series.lower().startswith(BRAND.lower()):
            return series
        return f"{BRAND} {series}"

    @property
    def model(self) -> str | None:
        """Model for the device registry."""
        return self.series_name or self.model_name


def parse_vehicles(items: list[dict[str, Any]]) -> list[Vehicle]:
    """Parse the car list. Items without a VIN are skipped; duplicates dropped."""
    vehicles: dict[str, Vehicle] = {}
    for item in items:
        try:
            vehicle = Vehicle.from_api(item)
        except ApiError:
            _LOGGER.debug("Skipping a car list item without VIN")
            continue
        vehicles.setdefault(vehicle.vin, vehicle)
    return list(vehicles.values())


class AccountClient:
    """Reads the car list and car preferences of the logged-in account."""

    def __init__(self, iam: IamClient, tokens: TokenManager, grpc: GrpcClient) -> None:
        self._iam = iam
        self._tokens = tokens
        self._grpc = grpc

    async def async_get_vehicles(self) -> list[Vehicle]:
        """Return the cars bound to the account.

        Refreshes the tokens and retries once if the access token expired.
        """
        await self._tokens.async_get_grpc_token()  # refreshes if about to expire
        started = self._tokens.monotonic()
        try:
            items = await self._iam.async_get_vehicles(self._tokens.tokens.access_token)
        except TokenExpiredError:
            await self._tokens.async_force_refresh(since=started)
            items = await self._iam.async_get_vehicles(self._tokens.tokens.access_token)
        return parse_vehicles(items)

    async def async_get_nickname(self, vin: str) -> str | None:
        """Return the nickname set in the official app, or None if there is none."""
        return await async_get_nickname(self._grpc, vin)


async def async_get_nickname(grpc: GrpcClient, vin: str) -> str | None:
    """Return the nickname set in the official app, or None if there is none.

    Raises ServiceError if the lookup failed, so that callers can tell a
    missing nickname from a failed lookup, and AuthenticationError if the
    session is gone.
    """
    try:
        response = await grpc.async_call(
            GET_PREFERENCES, preferences_pb2.GetPreferencesRequest(vin=vin), vin
        )
    except NotSupportedError as err:
        _LOGGER.debug("No nickname for %s: %s", mask_vin(vin), err)
        return None
    preferences = cast(preferences_pb2.GetPreferencesResponse, response).preferences
    return preferences.nickname.strip() or None
