"""Exceptions raised by the API layer.

The API layer does not depend on Home Assistant. The integration maps these
to HomeAssistantError, ConfigEntryAuthFailed and friends.
"""

from __future__ import annotations

from collections.abc import Collection

from google.protobuf.message import Message

from .proto import engine_remote_start_pb2, invocation_pb2, parking_climatization_pb2

Status = invocation_pb2.Status
EngineStartError = engine_remote_start_pb2.EngineRemoteStart.ErrorType
ParkingClimateError = parking_climatization_pb2.ParkingClimatization.ErrorType


class VolvoError(Exception):
    """Base class for all errors from this package."""


class AuthenticationError(VolvoError):
    """The credentials or the refresh token were rejected.

    ``code`` and ``server_message`` are what the account API answered, when
    it answered at all; show them to the user, since the API uses the same
    refusal for a wrong password and for other reasons.

    Recovering needs the user: Home Assistant should start reauthentication.
    Never retry with a password login on our own, since that would sign the
    phone app out (one session per account).
    """

    def __init__(
        self, message: str, *, code: str | None = None, server_message: str | None = None
    ) -> None:
        super().__init__(message)
        self.code = code
        self.server_message = server_message


class ApiError(VolvoError):
    """The account API answered with an error that is not about credentials."""

    def __init__(
        self,
        message: str,
        *,
        code: str | None = None,
        http_status: int | None = None,
        server_message: str | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.http_status = http_status
        self.server_message = server_message


class CannotConnectError(ApiError):
    """The account API could not be reached."""


class RequestRefusedError(ApiError):
    """The account API answered ``success: false``."""


class TokenExpiredError(ApiError):
    """The access token of a request was expired; refresh it and retry."""


class NotSupportedError(VolvoError):
    """The car or the region does not support this service or command.

    Raised for gRPC FAILED_PRECONDITION and UNIMPLEMENTED.
    """


class ServiceError(VolvoError):
    """A gRPC call to the vehicle services failed.

    ``code`` is the grpc.StatusCode, or None if the call failed locally.
    """

    def __init__(self, message: str, *, code: object | None = None) -> None:
        super().__init__(message)
        self.code = code


class ClientClosedError(ServiceError):
    """The client was closed while a call was open, or before it started.

    Usually the integration was unloaded. A command may still have reached
    the car.
    """


# Translation keys for final command statuses other than SUCCESS. The
# integration turns these into localized messages.
COMMAND_STATUS_KEYS: dict[int, str] = {
    Status.UNKNOWN_ERROR: "unknown_error",
    Status.CAR_OFFLINE: "car_offline",
    Status.DELIVERY_TIMEOUT: "delivery_timeout",
    Status.RESPONSE_TIMEOUT: "response_timeout",
    Status.UNKNOWN_CAR_ERROR: "unknown_car_error",
    Status.NOT_ALLOWED_PRIVACY_ENABLED: "privacy_enabled",
    Status.NOT_ALLOWED_WRONG_USAGE_MODE: "wrong_usage_mode",
    Status.INVOCATION_SPECIFIC_ERROR: "invocation_specific_error",
    Status.NOT_ALLOWED_CONFLICTING_INVOCATION: "conflicting_invocation",
}

# Why the car did not start remotely, from the remote start state. The command
# itself only fails with a generic status.
ENGINE_START_ERROR_KEYS: dict[int, str] = {
    EngineStartError.ERROR_TYPE_EXCEEDED_MAX_ATTEMPT: "max_attempts",
    EngineStartError.ERROR_TYPE_CAR_UNLOCKED: "car_unlocked",
    EngineStartError.ERROR_TYPE_KEY_IN_CAR: "key_in_car",
    EngineStartError.ERROR_TYPE_DOOR_OPEN: "door_open",
    EngineStartError.ERROR_TYPE_HOOD_OPEN: "hood_open",
    EngineStartError.ERROR_TYPE_INCORRECT_GEAR: "incorrect_gear",
    EngineStartError.ERROR_TYPE_PERSON_IN_CAR: "person_in_car",
    EngineStartError.ERROR_TYPE_PEDAL_PRESSED: "pedal_pressed",
    EngineStartError.ERROR_TYPE_LOW_FUEL: "low_fuel",
    EngineStartError.ERROR_TYPE_LOW_BATTERY: "low_battery",
    EngineStartError.ERROR_TYPE_LOW_BATTERY_AND_FUEL: "low_battery_and_fuel",
    EngineStartError.ERROR_TYPE_CHARGER_PLUGGED: "charger_plugged",
    EngineStartError.ERROR_TYPE_ENGINE_COOLANT_FAULT: "engine_coolant",
    EngineStartError.ERROR_TYPE_BATTERY_COOLANT_FAULT: "battery_coolant",
    EngineStartError.ERROR_TYPE_SERVICE_REQUIRED: "service_required",
    EngineStartError.ERROR_TYPE_OTHER: "other",
}


def engine_start_error_key(error: int) -> str | None:
    """Name of the reason; None without an error, "other" for one not known here."""
    return ENGINE_START_ERROR_KEYS.get(error, "other") if error else None


# Why the climate control did not start or stopped early, from its state. The
# car can report several reasons; the first of this order counts, as in the
# official app.
PARKING_CLIMATE_ERROR_KEYS: dict[int, str] = {
    ParkingClimateError.ERROR_TYPE_FUEL_LOW: "low_fuel",
    ParkingClimateError.ERROR_TYPE_BATTERY_LOW: "low_battery",
    ParkingClimateError.ERROR_TYPE_NOT_CONNECTED_TO_POWER: "not_plugged_in",
    ParkingClimateError.ERROR_TYPE_SERVICE_REQUIRED: "service_required",
    ParkingClimateError.ERROR_TYPE_PERSISTENT_ERROR_DETECTED: "fault",
    ParkingClimateError.ERROR_TYPE_TEMPORARILY_NOT_AVAILABLE: "temporarily_unavailable",
    ParkingClimateError.ERROR_TYPE_REACHED_MAX_RUNTIME: "max_runtime",
    ParkingClimateError.ERROR_TYPE_NO_START_NEEDED: "not_needed",
}


def parking_climate_error_key(errors: Collection[int]) -> str | None:
    """Name of the main reason; None without an error, "other" if none is known here."""
    if not errors:
        return None
    return next(
        (key for error, key in PARKING_CLIMATE_ERROR_KEYS.items() if error in errors), "other"
    )


class CommandError(VolvoError):
    """A command did not succeed.

    ``status`` is the last invocation status received (None when the call
    failed before any status arrived) and ``translation_key`` names the
    reason for the user-facing message.
    """

    def __init__(
        self,
        message: str,
        *,
        status: int | None = None,
        translation_key: str = "command_failed",
        response: Message | None = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.translation_key = translation_key
        self.response = response

    @property
    def status_name(self) -> str | None:
        """Name of the invocation status, for logs."""
        if self.status is None:
            return None
        return Status.Name(self.status) if self.status in Status.values() else str(self.status)


class CommandTimeoutError(CommandError):
    """No final status arrived within the command timeout."""
