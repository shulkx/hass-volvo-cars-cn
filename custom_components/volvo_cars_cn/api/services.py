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
    battery_pb2,
    engine_remote_start_pb2,
    exterior_pb2,
    fuel_pb2,
    health_pb2,
    invocation_pb2,
    location_pb2,
    odometer_pb2,
    parking_climatization_pb2,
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
    BATTERY = "battery"
    PARKING_CLIMATE = "parking_climate"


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
        "/dtlinternet.DtlInternetService/StreamLastParkedLocations",
        location_pb2.LastParkedLocationRequest,
        location_pb2.LastParkedLocation,
        host=Host.LOCATION,
    ),
    DataSource.ODOMETER: Method(
        "/services.vehiclestates.odometer.OdometerService/GetOdometer",
        odometer_pb2.GetOdometerRequest,
        odometer_pb2.GetOdometerResponse,
    ),
    DataSource.HEALTH: Method(
        "/services.vehiclestates.health.HealthService/GetHealth",
        health_pb2.GetHealthRequest,
        health_pb2.GetHealthResponse,
    ),
    DataSource.BATTERY: Method(
        "/services.vehiclestates.battery.BatteryService/GetBattery",
        battery_pb2.GetBatteryRequest,
        battery_pb2.GetBatteryResponse,
    ),
    DataSource.PARKING_CLIMATE: Method(
        "/services.vehiclestates.parkingclimatization.ParkingClimatizationService"
        "/GetParkingClimatization",
        parking_climatization_pb2.GetParkingClimatizationRequest,
        parking_climatization_pb2.GetParkingClimatizationResponse,
    ),
}


def status_request(source: DataSource, vin: str) -> Message:
    """Build the request for a state source."""
    # Every state request has a "vin" field
    return STATUS_METHODS[source].request_type(vin=vin)  # type: ignore[call-arg]


def state_of(response: Message) -> Message:
    """Return the state part of a state response.

    State responses carry the state in field 3, the location in field 2.
    When the car has sent nothing for a source, the state is empty (all
    defaults); entities decide what that means (pre-cleaning that never ran
    is off, fuel is unknown).
    """
    if isinstance(response, location_pb2.LastParkedLocation):
        return response.location
    state: Message = getattr(response, response.DESCRIPTOR.fields_by_number[3].name)
    return state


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
