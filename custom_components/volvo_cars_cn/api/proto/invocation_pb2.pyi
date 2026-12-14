from google.protobuf.internal import enum_type_wrapper as _enum_type_wrapper
from google.protobuf import descriptor as _descriptor
from google.protobuf import message as _message
from collections.abc import Mapping as _Mapping
from typing import ClassVar as _ClassVar, Optional as _Optional, Union as _Union

DESCRIPTOR: _descriptor.FileDescriptor

class Status(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    UNKNOWN_ERROR: _ClassVar[Status]
    SENT: _ClassVar[Status]
    CAR_OFFLINE: _ClassVar[Status]
    RETRYING: _ClassVar[Status]
    DELIVERED: _ClassVar[Status]
    DELIVERY_TIMEOUT: _ClassVar[Status]
    SUCCESS: _ClassVar[Status]
    RESPONSE_TIMEOUT: _ClassVar[Status]
    UNKNOWN_CAR_ERROR: _ClassVar[Status]
    NOT_ALLOWED_PRIVACY_ENABLED: _ClassVar[Status]
    NOT_ALLOWED_WRONG_USAGE_MODE: _ClassVar[Status]
    INVOCATION_SPECIFIC_ERROR: _ClassVar[Status]
    NOT_ALLOWED_CONFLICTING_INVOCATION: _ClassVar[Status]

class LockType(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    LOCK: _ClassVar[LockType]
    LOCK_REDUCED_GUARD: _ClassVar[LockType]

class LockError(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    LOCK_ERROR_UNSPECIFIED: _ClassVar[LockError]
    LOCK_ERROR_DOOR_OPEN: _ClassVar[LockError]

class UnlockType(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    UNLOCK_TYPE_UNSPECIFIED: _ClassVar[UnlockType]
    UNLOCK_TYPE_TRUNK_ONLY: _ClassVar[UnlockType]

class HonkFlashType(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    HONK_AND_FLASH: _ClassVar[HonkFlashType]
    HONK: _ClassVar[HonkFlashType]
    FLASH: _ClassVar[HonkFlashType]

class WindowControlType(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    WINDOW_CONTROL_TYPE_UNSPECIFIED: _ClassVar[WindowControlType]
    OPEN_ALL: _ClassVar[WindowControlType]
    CLOSE_ALL: _ClassVar[WindowControlType]

class TailgateControlType(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    TAILGATE_CONTROL_TYPE_UNSPECIFIED: _ClassVar[TailgateControlType]
    OPEN_TAILGATE: _ClassVar[TailgateControlType]
    CLOSE_TAILGATE: _ClassVar[TailgateControlType]

class HeatingIntensity(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
    __slots__ = ()
    HEATING_INTENSITY_UNSPECIFIED: _ClassVar[HeatingIntensity]
    OFF: _ClassVar[HeatingIntensity]
    LEVEL1: _ClassVar[HeatingIntensity]
    LEVEL2: _ClassVar[HeatingIntensity]
    LEVEL3: _ClassVar[HeatingIntensity]
UNKNOWN_ERROR: Status
SENT: Status
CAR_OFFLINE: Status
RETRYING: Status
DELIVERED: Status
DELIVERY_TIMEOUT: Status
SUCCESS: Status
RESPONSE_TIMEOUT: Status
UNKNOWN_CAR_ERROR: Status
NOT_ALLOWED_PRIVACY_ENABLED: Status
NOT_ALLOWED_WRONG_USAGE_MODE: Status
INVOCATION_SPECIFIC_ERROR: Status
NOT_ALLOWED_CONFLICTING_INVOCATION: Status
LOCK: LockType
LOCK_REDUCED_GUARD: LockType
LOCK_ERROR_UNSPECIFIED: LockError
LOCK_ERROR_DOOR_OPEN: LockError
UNLOCK_TYPE_UNSPECIFIED: UnlockType
UNLOCK_TYPE_TRUNK_ONLY: UnlockType
HONK_AND_FLASH: HonkFlashType
HONK: HonkFlashType
FLASH: HonkFlashType
WINDOW_CONTROL_TYPE_UNSPECIFIED: WindowControlType
OPEN_ALL: WindowControlType
CLOSE_ALL: WindowControlType
TAILGATE_CONTROL_TYPE_UNSPECIFIED: TailgateControlType
OPEN_TAILGATE: TailgateControlType
CLOSE_TAILGATE: TailgateControlType
HEATING_INTENSITY_UNSPECIFIED: HeatingIntensity
OFF: HeatingIntensity
LEVEL1: HeatingIntensity
LEVEL2: HeatingIntensity
LEVEL3: HeatingIntensity

class InvocationRequest(_message.Message):
    __slots__ = ("vin",)
    VIN_FIELD_NUMBER: _ClassVar[int]
    vin: str
    def __init__(self, vin: _Optional[str] = ...) -> None: ...

class InvocationResponse(_message.Message):
    __slots__ = ("id", "vin", "status", "message", "timestamp")
    ID_FIELD_NUMBER: _ClassVar[int]
    VIN_FIELD_NUMBER: _ClassVar[int]
    STATUS_FIELD_NUMBER: _ClassVar[int]
    MESSAGE_FIELD_NUMBER: _ClassVar[int]
    TIMESTAMP_FIELD_NUMBER: _ClassVar[int]
    id: str
    vin: str
    status: Status
    message: str
    timestamp: int
    def __init__(self, id: _Optional[str] = ..., vin: _Optional[str] = ..., status: _Optional[_Union[Status, str]] = ..., message: _Optional[str] = ..., timestamp: _Optional[int] = ...) -> None: ...

class LockRequest(_message.Message):
    __slots__ = ("request", "lock_type")
    REQUEST_FIELD_NUMBER: _ClassVar[int]
    LOCK_TYPE_FIELD_NUMBER: _ClassVar[int]
    request: InvocationRequest
    lock_type: LockType
    def __init__(self, request: _Optional[_Union[InvocationRequest, _Mapping]] = ..., lock_type: _Optional[_Union[LockType, str]] = ...) -> None: ...

class LockResponse(_message.Message):
    __slots__ = ("response", "lock_error")
    RESPONSE_FIELD_NUMBER: _ClassVar[int]
    LOCK_ERROR_FIELD_NUMBER: _ClassVar[int]
    response: InvocationResponse
    lock_error: LockError
    def __init__(self, response: _Optional[_Union[InvocationResponse, _Mapping]] = ..., lock_error: _Optional[_Union[LockError, str]] = ...) -> None: ...

class UnlockRequest(_message.Message):
    __slots__ = ("request", "unlock_type")
    REQUEST_FIELD_NUMBER: _ClassVar[int]
    UNLOCK_TYPE_FIELD_NUMBER: _ClassVar[int]
    request: InvocationRequest
    unlock_type: UnlockType
    def __init__(self, request: _Optional[_Union[InvocationRequest, _Mapping]] = ..., unlock_type: _Optional[_Union[UnlockType, str]] = ...) -> None: ...

class UnlockResponse(_message.Message):
    __slots__ = ("response", "ready_to_unlock_until")
    RESPONSE_FIELD_NUMBER: _ClassVar[int]
    READY_TO_UNLOCK_UNTIL_FIELD_NUMBER: _ClassVar[int]
    response: InvocationResponse
    ready_to_unlock_until: int
    def __init__(self, response: _Optional[_Union[InvocationResponse, _Mapping]] = ..., ready_to_unlock_until: _Optional[int] = ...) -> None: ...

class HonkFlashRequest(_message.Message):
    __slots__ = ("request", "honk_flash_type")
    REQUEST_FIELD_NUMBER: _ClassVar[int]
    HONK_FLASH_TYPE_FIELD_NUMBER: _ClassVar[int]
    request: InvocationRequest
    honk_flash_type: HonkFlashType
    def __init__(self, request: _Optional[_Union[InvocationRequest, _Mapping]] = ..., honk_flash_type: _Optional[_Union[HonkFlashType, str]] = ...) -> None: ...

class HonkFlashResponse(_message.Message):
    __slots__ = ("response",)
    RESPONSE_FIELD_NUMBER: _ClassVar[int]
    response: InvocationResponse
    def __init__(self, response: _Optional[_Union[InvocationResponse, _Mapping]] = ...) -> None: ...

class EngineStartRequest(_message.Message):
    __slots__ = ("request", "start", "runtime_minutes")
    REQUEST_FIELD_NUMBER: _ClassVar[int]
    START_FIELD_NUMBER: _ClassVar[int]
    RUNTIME_MINUTES_FIELD_NUMBER: _ClassVar[int]
    request: InvocationRequest
    start: bool
    runtime_minutes: int
    def __init__(self, request: _Optional[_Union[InvocationRequest, _Mapping]] = ..., start: _Optional[bool] = ..., runtime_minutes: _Optional[int] = ...) -> None: ...

class EngineStartResponse(_message.Message):
    __slots__ = ("response",)
    RESPONSE_FIELD_NUMBER: _ClassVar[int]
    response: InvocationResponse
    def __init__(self, response: _Optional[_Union[InvocationResponse, _Mapping]] = ...) -> None: ...

class ClimatizationStartRequest(_message.Message):
    __slots__ = ("request", "start", "compartment_temperature_celsius", "front_right_seat", "front_left_seat", "rear_right_seat", "rear_left_seat", "steering_wheel")
    REQUEST_FIELD_NUMBER: _ClassVar[int]
    START_FIELD_NUMBER: _ClassVar[int]
    COMPARTMENT_TEMPERATURE_CELSIUS_FIELD_NUMBER: _ClassVar[int]
    FRONT_RIGHT_SEAT_FIELD_NUMBER: _ClassVar[int]
    FRONT_LEFT_SEAT_FIELD_NUMBER: _ClassVar[int]
    REAR_RIGHT_SEAT_FIELD_NUMBER: _ClassVar[int]
    REAR_LEFT_SEAT_FIELD_NUMBER: _ClassVar[int]
    STEERING_WHEEL_FIELD_NUMBER: _ClassVar[int]
    request: InvocationRequest
    start: bool
    compartment_temperature_celsius: float
    front_right_seat: HeatingIntensity
    front_left_seat: HeatingIntensity
    rear_right_seat: HeatingIntensity
    rear_left_seat: HeatingIntensity
    steering_wheel: HeatingIntensity
    def __init__(self, request: _Optional[_Union[InvocationRequest, _Mapping]] = ..., start: _Optional[bool] = ..., compartment_temperature_celsius: _Optional[float] = ..., front_right_seat: _Optional[_Union[HeatingIntensity, str]] = ..., front_left_seat: _Optional[_Union[HeatingIntensity, str]] = ..., rear_right_seat: _Optional[_Union[HeatingIntensity, str]] = ..., rear_left_seat: _Optional[_Union[HeatingIntensity, str]] = ..., steering_wheel: _Optional[_Union[HeatingIntensity, str]] = ...) -> None: ...

class ClimatizationStartResponse(_message.Message):
    __slots__ = ("response",)
    RESPONSE_FIELD_NUMBER: _ClassVar[int]
    response: InvocationResponse
    def __init__(self, response: _Optional[_Union[InvocationResponse, _Mapping]] = ...) -> None: ...

class ClimatizationStopRequest(_message.Message):
    __slots__ = ("request",)
    REQUEST_FIELD_NUMBER: _ClassVar[int]
    request: InvocationRequest
    def __init__(self, request: _Optional[_Union[InvocationRequest, _Mapping]] = ...) -> None: ...

class ClimatizationStopResponse(_message.Message):
    __slots__ = ("response",)
    RESPONSE_FIELD_NUMBER: _ClassVar[int]
    response: InvocationResponse
    def __init__(self, response: _Optional[_Union[InvocationResponse, _Mapping]] = ...) -> None: ...

class PreCleaningRequest(_message.Message):
    __slots__ = ("request", "start")
    REQUEST_FIELD_NUMBER: _ClassVar[int]
    START_FIELD_NUMBER: _ClassVar[int]
    request: InvocationRequest
    start: bool
    def __init__(self, request: _Optional[_Union[InvocationRequest, _Mapping]] = ..., start: _Optional[bool] = ...) -> None: ...

class PreCleaningResponse(_message.Message):
    __slots__ = ("response",)
    RESPONSE_FIELD_NUMBER: _ClassVar[int]
    response: InvocationResponse
    def __init__(self, response: _Optional[_Union[InvocationResponse, _Mapping]] = ...) -> None: ...

class UpdateStatusRequest(_message.Message):
    __slots__ = ("request",)
    REQUEST_FIELD_NUMBER: _ClassVar[int]
    request: InvocationRequest
    def __init__(self, request: _Optional[_Union[InvocationRequest, _Mapping]] = ...) -> None: ...

class UpdateStatusResponse(_message.Message):
    __slots__ = ("response",)
    RESPONSE_FIELD_NUMBER: _ClassVar[int]
    response: InvocationResponse
    def __init__(self, response: _Optional[_Union[InvocationResponse, _Mapping]] = ...) -> None: ...

class WindowControlRequest(_message.Message):
    __slots__ = ("request", "windows_control")
    REQUEST_FIELD_NUMBER: _ClassVar[int]
    WINDOWS_CONTROL_FIELD_NUMBER: _ClassVar[int]
    request: InvocationRequest
    windows_control: WindowControlType
    def __init__(self, request: _Optional[_Union[InvocationRequest, _Mapping]] = ..., windows_control: _Optional[_Union[WindowControlType, str]] = ...) -> None: ...

class WindowControlResponse(_message.Message):
    __slots__ = ("response",)
    RESPONSE_FIELD_NUMBER: _ClassVar[int]
    response: InvocationResponse
    def __init__(self, response: _Optional[_Union[InvocationResponse, _Mapping]] = ...) -> None: ...

class TailgateControlRequest(_message.Message):
    __slots__ = ("request", "tailgate_control")
    REQUEST_FIELD_NUMBER: _ClassVar[int]
    TAILGATE_CONTROL_FIELD_NUMBER: _ClassVar[int]
    request: InvocationRequest
    tailgate_control: TailgateControlType
    def __init__(self, request: _Optional[_Union[InvocationRequest, _Mapping]] = ..., tailgate_control: _Optional[_Union[TailgateControlType, str]] = ...) -> None: ...

class TailgateControlResponse(_message.Message):
    __slots__ = ("response",)
    RESPONSE_FIELD_NUMBER: _ClassVar[int]
    response: InvocationResponse
    def __init__(self, response: _Optional[_Union[InvocationResponse, _Mapping]] = ...) -> None: ...
