"""gRPC hosts and method table.

The method paths are the server's; the message types come from api/proto.
Calls go through grpc.aio multi-callables built from this table, so the
message package names in the .proto files do not have to match the server's
service names.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from google.protobuf.message import Message

from .proto import (
    availability_pb2,
    engine_remote_start_pb2,
    exterior_pb2,
    fuel_pb2,
    health_pb2,
    invocation_pb2,
    location_pb2,
    odometer_pb2,
    pre_cleaning_pb2,
    preferences_pb2,
)


class Host(StrEnum):
    """gRPC hosts. Tokens are only ever sent to these."""

    STATUS = "cepmobtoken.prod.c3.volvocars.com.cn:443"
    LOCATION = "cepmobtoken.lbs.prod.c3.volvocars.com.cn:443"


@dataclass(frozen=True, slots=True)
class Method:
    """One gRPC method."""

    path: str
    request_type: type[Message]
    response_type: type[Message]
    host: Host = Host.STATUS
    server_streaming: bool = True
    # Whether calls carry the car's VIN as ``vin`` metadata. The official app
    # leaves it out for a few services, which take the VIN from the request
    # or need none.
    vin_metadata: bool = True

    @property
    def name(self) -> str:
        """Short method name, for logs."""
        return self.path.rsplit("/", 1)[-1]


class DataSource(StrEnum):
    """Vehicle state sources."""

    EXTERIOR = "exterior"
    FUEL = "fuel"
    AVAILABILITY = "availability"
    ENGINE_REMOTE_START = "engine_remote_start"
    PRE_CLEANING = "pre_cleaning"
    LOCATION = "location"
    ODOMETER = "odometer"
    HEALTH = "health"


STATUS_METHODS: dict[DataSource, Method] = {
    DataSource.EXTERIOR: Method(
        "/services.vehiclestates.exterior.ExteriorService/GetExterior",
        exterior_pb2.GetExteriorRequest,
        exterior_pb2.GetExteriorResponse,
    ),
    DataSource.FUEL: Method(
        "/services.vehiclestates.fuel.FuelService/GetFuel",
        fuel_pb2.GetFuelRequest,
        fuel_pb2.GetFuelResponse,
    ),
    DataSource.AVAILABILITY: Method(
        "/services.vehiclestates.availability.AvailabilityService/GetAvailability",
        availability_pb2.GetAvailabilityRequest,
        availability_pb2.GetAvailabilityResponse,
    ),
    DataSource.ENGINE_REMOTE_START: Method(
        "/services.vehiclestates.engineremotestart.EngineRemoteStartService/GetEngineRemoteStart",
        engine_remote_start_pb2.GetEngineRemoteStartRequest,
        engine_remote_start_pb2.GetEngineRemoteStartResponse,
    ),
    DataSource.PRE_CLEANING: Method(
        "/services.vehiclestates.precleaning.PreCleaningService/GetPreCleaning",
        pre_cleaning_pb2.GetPreCleaningRequest,
        pre_cleaning_pb2.GetPreCleaningResponse,
        vin_metadata=False,
    ),
    DataSource.LOCATION: Method(
        "/dtlinternet.DtlInternetService/StreamLastKnownLocations",
        location_pb2.LastKnownLocationRequest,
        location_pb2.LastKnownLocation,
        host=Host.LOCATION,
    ),
    DataSource.ODOMETER: Method(
        "/services.vehiclestates.odometer.OdometerService/GetOdometer",
        odometer_pb2.GetOdometerRequest,
        odometer_pb2.GetOdometerResponse,
    ),
    DataSource.HEALTH: Method(
        "/services.vehiclestates.health.HealthService/GetLatestHealth",
        health_pb2.GetHealthRequest,
        health_pb2.GetHealthResponse,
        server_streaming=False,
    ),
}

# The sources the official app keeps a stream open for while the car page is
# in the foreground.
SUBSCRIBED_SOURCES: tuple[DataSource, ...] = (
    DataSource.EXTERIOR,
    DataSource.FUEL,
    DataSource.AVAILABILITY,
    DataSource.ENGINE_REMOTE_START,
    DataSource.PRE_CLEANING,
    DataSource.LOCATION,
)


def status_request(source: DataSource, vin: str) -> Message:
    """Build the request for a state source."""
    return STATUS_METHODS[source].request_type(vin=vin)


def state_of(response: Message) -> Message:
    """Return the state part of a state response.

    State responses carry the state in field 3. When the car has sent
    nothing for a source, the state is empty (all defaults); entities decide
    what that means (pre-cleaning that never ran is off, fuel is unknown).
    The location stream sends the state itself.
    """
    field = response.DESCRIPTOR.fields_by_number.get(3)
    if field is None or field.message_type is None:
        return response
    return getattr(response, field.name)


# The nickname the user gave the car in the official app.
GET_PREFERENCES = Method(
    "/car_preferences.CarPreferences/GetPreferences",
    preferences_pb2.GetPreferencesRequest,
    preferences_pb2.GetPreferencesResponse,
    server_streaming=False,
    vin_metadata=False,
)


def _invocation(name: str) -> Method:
    request = getattr(invocation_pb2, f"{name}Request")
    response = getattr(invocation_pb2, f"{name}Response")
    return Method(f"/invocation.InvocationService/{name}", request, response)


class Invocation:
    """invocation.InvocationService methods (all server streaming)."""

    LOCK = _invocation("Lock")
    UNLOCK = _invocation("Unlock")
    HONK_FLASH = _invocation("HonkFlash")
    ENGINE_START = _invocation("EngineStart")
    CLIMATIZATION_START = _invocation("ClimatizationStart")
    CLIMATIZATION_STOP = _invocation("ClimatizationStop")
    PRE_CLEANING = _invocation("PreCleaning")
    UPDATE_STATUS = _invocation("UpdateStatus")
    WINDOW_CONTROL = _invocation("WindowControl")
    TAILGATE_CONTROL = _invocation("TailgateControl")
