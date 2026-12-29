from . import timestamp_pb2 as _timestamp_pb2
from google.protobuf.internal import containers as _containers
from google.protobuf.internal import enum_type_wrapper as _enum_type_wrapper
from google.protobuf import descriptor as _descriptor
from google.protobuf import message as _message
from collections.abc import Iterable as _Iterable, Mapping as _Mapping
from typing import ClassVar as _ClassVar, Optional as _Optional, Union as _Union

DESCRIPTOR: _descriptor.FileDescriptor

class ParkingClimatization(_message.Message):
    __slots__ = ("timestamp", "running_status", "runtime_left_minutes", "errors", "warnings", "ventilation", "current_compartment_temperature_celsius", "requested_compartment_temperature_celsius", "requested_front_left_seat", "requested_front_right_seat", "requested_rear_left_seat", "requested_rear_right_seat", "requested_steering_wheel_heating", "started_at", "start_reason", "ending_at")
    class RunningStatus(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
        __slots__ = ()
        RUNNING_STATUS_UNSPECIFIED: _ClassVar[ParkingClimatization.RunningStatus]
        RUNNING_STATUS_ON: _ClassVar[ParkingClimatization.RunningStatus]
        RUNNING_STATUS_OFF: _ClassVar[ParkingClimatization.RunningStatus]
        RUNNING_STATUS_PENDING: _ClassVar[ParkingClimatization.RunningStatus]
    RUNNING_STATUS_UNSPECIFIED: ParkingClimatization.RunningStatus
    RUNNING_STATUS_ON: ParkingClimatization.RunningStatus
    RUNNING_STATUS_OFF: ParkingClimatization.RunningStatus
    RUNNING_STATUS_PENDING: ParkingClimatization.RunningStatus
    class ErrorType(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
        __slots__ = ()
        ERROR_TYPE_UNSPECIFIED: _ClassVar[ParkingClimatization.ErrorType]
        ERROR_TYPE_FUEL_LOW: _ClassVar[ParkingClimatization.ErrorType]
        ERROR_TYPE_BATTERY_LOW: _ClassVar[ParkingClimatization.ErrorType]
        ERROR_TYPE_NOT_CONNECTED_TO_POWER: _ClassVar[ParkingClimatization.ErrorType]
        ERROR_TYPE_NO_START_NEEDED: _ClassVar[ParkingClimatization.ErrorType]
        ERROR_TYPE_SERVICE_REQUIRED: _ClassVar[ParkingClimatization.ErrorType]
        ERROR_TYPE_TEMPORARILY_NOT_AVAILABLE: _ClassVar[ParkingClimatization.ErrorType]
        ERROR_TYPE_PERSISTENT_ERROR_DETECTED: _ClassVar[ParkingClimatization.ErrorType]
        ERROR_TYPE_REACHED_MAX_RUNTIME: _ClassVar[ParkingClimatization.ErrorType]
    ERROR_TYPE_UNSPECIFIED: ParkingClimatization.ErrorType
    ERROR_TYPE_FUEL_LOW: ParkingClimatization.ErrorType
    ERROR_TYPE_BATTERY_LOW: ParkingClimatization.ErrorType
    ERROR_TYPE_NOT_CONNECTED_TO_POWER: ParkingClimatization.ErrorType
    ERROR_TYPE_NO_START_NEEDED: ParkingClimatization.ErrorType
    ERROR_TYPE_SERVICE_REQUIRED: ParkingClimatization.ErrorType
    ERROR_TYPE_TEMPORARILY_NOT_AVAILABLE: ParkingClimatization.ErrorType
    ERROR_TYPE_PERSISTENT_ERROR_DETECTED: ParkingClimatization.ErrorType
    ERROR_TYPE_REACHED_MAX_RUNTIME: ParkingClimatization.ErrorType
    class WarningType(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
        __slots__ = ()
        WARNING_TYPE_UNSPECIFIED: _ClassVar[ParkingClimatization.WarningType]
        WARNING_TYPE_BATTERY_LOW: _ClassVar[ParkingClimatization.WarningType]
        WARNING_TYPE_RUN_TIME_NEARING_LIMIT: _ClassVar[ParkingClimatization.WarningType]
    WARNING_TYPE_UNSPECIFIED: ParkingClimatization.WarningType
    WARNING_TYPE_BATTERY_LOW: ParkingClimatization.WarningType
    WARNING_TYPE_RUN_TIME_NEARING_LIMIT: ParkingClimatization.WarningType
    class Ventilation(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
        __slots__ = ()
        VENTILATION_UNSPECIFIED: _ClassVar[ParkingClimatization.Ventilation]
        VENTILATION_COOLING: _ClassVar[ParkingClimatization.Ventilation]
        VENTILATION_HEATING: _ClassVar[ParkingClimatization.Ventilation]
        VENTILATION_NEUTRAL: _ClassVar[ParkingClimatization.Ventilation]
    VENTILATION_UNSPECIFIED: ParkingClimatization.Ventilation
    VENTILATION_COOLING: ParkingClimatization.Ventilation
    VENTILATION_HEATING: ParkingClimatization.Ventilation
    VENTILATION_NEUTRAL: ParkingClimatization.Ventilation
    class HeatingIntensity(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
        __slots__ = ()
        HEATING_INTENSITY_UNSPECIFIED: _ClassVar[ParkingClimatization.HeatingIntensity]
        HEATING_INTENSITY_OFF: _ClassVar[ParkingClimatization.HeatingIntensity]
        HEATING_INTENSITY_LOW: _ClassVar[ParkingClimatization.HeatingIntensity]
        HEATING_INTENSITY_MEDIUM: _ClassVar[ParkingClimatization.HeatingIntensity]
        HEATING_INTENSITY_HIGH: _ClassVar[ParkingClimatization.HeatingIntensity]
    HEATING_INTENSITY_UNSPECIFIED: ParkingClimatization.HeatingIntensity
    HEATING_INTENSITY_OFF: ParkingClimatization.HeatingIntensity
    HEATING_INTENSITY_LOW: ParkingClimatization.HeatingIntensity
    HEATING_INTENSITY_MEDIUM: ParkingClimatization.HeatingIntensity
    HEATING_INTENSITY_HIGH: ParkingClimatization.HeatingIntensity
    class StartReason(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
        __slots__ = ()
        START_REASON_UNSPECIFIED: _ClassVar[ParkingClimatization.StartReason]
        START_REASON_MANUALLY_FROM_CAR: _ClassVar[ParkingClimatization.StartReason]
        START_REASON_REMOTE: _ClassVar[ParkingClimatization.StartReason]
        START_REASON_TIMER: _ClassVar[ParkingClimatization.StartReason]
        START_REASON_KEEP_CLIMATE: _ClassVar[ParkingClimatization.StartReason]
    START_REASON_UNSPECIFIED: ParkingClimatization.StartReason
    START_REASON_MANUALLY_FROM_CAR: ParkingClimatization.StartReason
    START_REASON_REMOTE: ParkingClimatization.StartReason
    START_REASON_TIMER: ParkingClimatization.StartReason
    START_REASON_KEEP_CLIMATE: ParkingClimatization.StartReason
    TIMESTAMP_FIELD_NUMBER: _ClassVar[int]
    RUNNING_STATUS_FIELD_NUMBER: _ClassVar[int]
    RUNTIME_LEFT_MINUTES_FIELD_NUMBER: _ClassVar[int]
    ERRORS_FIELD_NUMBER: _ClassVar[int]
    WARNINGS_FIELD_NUMBER: _ClassVar[int]
    VENTILATION_FIELD_NUMBER: _ClassVar[int]
    CURRENT_COMPARTMENT_TEMPERATURE_CELSIUS_FIELD_NUMBER: _ClassVar[int]
    REQUESTED_COMPARTMENT_TEMPERATURE_CELSIUS_FIELD_NUMBER: _ClassVar[int]
    REQUESTED_FRONT_LEFT_SEAT_FIELD_NUMBER: _ClassVar[int]
    REQUESTED_FRONT_RIGHT_SEAT_FIELD_NUMBER: _ClassVar[int]
    REQUESTED_REAR_LEFT_SEAT_FIELD_NUMBER: _ClassVar[int]
    REQUESTED_REAR_RIGHT_SEAT_FIELD_NUMBER: _ClassVar[int]
    REQUESTED_STEERING_WHEEL_HEATING_FIELD_NUMBER: _ClassVar[int]
    STARTED_AT_FIELD_NUMBER: _ClassVar[int]
    START_REASON_FIELD_NUMBER: _ClassVar[int]
    ENDING_AT_FIELD_NUMBER: _ClassVar[int]
    timestamp: _timestamp_pb2.Timestamp
    running_status: ParkingClimatization.RunningStatus
    runtime_left_minutes: int
    errors: _containers.RepeatedScalarFieldContainer[ParkingClimatization.ErrorType]
    warnings: _containers.RepeatedScalarFieldContainer[ParkingClimatization.WarningType]
    ventilation: ParkingClimatization.Ventilation
    current_compartment_temperature_celsius: float
    requested_compartment_temperature_celsius: float
    requested_front_left_seat: ParkingClimatization.HeatingIntensity
    requested_front_right_seat: ParkingClimatization.HeatingIntensity
    requested_rear_left_seat: ParkingClimatization.HeatingIntensity
    requested_rear_right_seat: ParkingClimatization.HeatingIntensity
    requested_steering_wheel_heating: ParkingClimatization.HeatingIntensity
    started_at: _timestamp_pb2.Timestamp
    start_reason: ParkingClimatization.StartReason
    ending_at: _timestamp_pb2.Timestamp
    def __init__(self, timestamp: _Optional[_Union[_timestamp_pb2.Timestamp, _Mapping]] = ..., running_status: _Optional[_Union[ParkingClimatization.RunningStatus, str]] = ..., runtime_left_minutes: _Optional[int] = ..., errors: _Optional[_Iterable[_Union[ParkingClimatization.ErrorType, str]]] = ..., warnings: _Optional[_Iterable[_Union[ParkingClimatization.WarningType, str]]] = ..., ventilation: _Optional[_Union[ParkingClimatization.Ventilation, str]] = ..., current_compartment_temperature_celsius: _Optional[float] = ..., requested_compartment_temperature_celsius: _Optional[float] = ..., requested_front_left_seat: _Optional[_Union[ParkingClimatization.HeatingIntensity, str]] = ..., requested_front_right_seat: _Optional[_Union[ParkingClimatization.HeatingIntensity, str]] = ..., requested_rear_left_seat: _Optional[_Union[ParkingClimatization.HeatingIntensity, str]] = ..., requested_rear_right_seat: _Optional[_Union[ParkingClimatization.HeatingIntensity, str]] = ..., requested_steering_wheel_heating: _Optional[_Union[ParkingClimatization.HeatingIntensity, str]] = ..., started_at: _Optional[_Union[_timestamp_pb2.Timestamp, _Mapping]] = ..., start_reason: _Optional[_Union[ParkingClimatization.StartReason, str]] = ..., ending_at: _Optional[_Union[_timestamp_pb2.Timestamp, _Mapping]] = ...) -> None: ...

class GetParkingClimatizationRequest(_message.Message):
    __slots__ = ("id", "vin")
    ID_FIELD_NUMBER: _ClassVar[int]
    VIN_FIELD_NUMBER: _ClassVar[int]
    id: str
    vin: str
    def __init__(self, id: _Optional[str] = ..., vin: _Optional[str] = ...) -> None: ...

class GetParkingClimatizationResponse(_message.Message):
    __slots__ = ("id", "vin", "parking_climatization")
    ID_FIELD_NUMBER: _ClassVar[int]
    VIN_FIELD_NUMBER: _ClassVar[int]
    PARKING_CLIMATIZATION_FIELD_NUMBER: _ClassVar[int]
    id: str
    vin: str
    parking_climatization: ParkingClimatization
    def __init__(self, id: _Optional[str] = ..., vin: _Optional[str] = ..., parking_climatization: _Optional[_Union[ParkingClimatization, _Mapping]] = ...) -> None: ...
