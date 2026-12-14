from . import timestamp_pb2 as _timestamp_pb2
from google.protobuf.internal import enum_type_wrapper as _enum_type_wrapper
from google.protobuf import descriptor as _descriptor
from google.protobuf import message as _message
from collections.abc import Mapping as _Mapping
from typing import ClassVar as _ClassVar, Optional as _Optional, Union as _Union

DESCRIPTOR: _descriptor.FileDescriptor

class EngineRemoteStart(_message.Message):
    __slots__ = ("timestamp", "running_status", "error", "started_at", "ending_at")
    class RunningStatus(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
        __slots__ = ()
        RUNNING_STATUS_UNSPECIFIED: _ClassVar[EngineRemoteStart.RunningStatus]
        RUNNING_STATUS_OFF: _ClassVar[EngineRemoteStart.RunningStatus]
        RUNNING_STATUS_STARTING: _ClassVar[EngineRemoteStart.RunningStatus]
        RUNNING_STATUS_RUNNING: _ClassVar[EngineRemoteStart.RunningStatus]
        RUNNING_STATUS_STOPPING: _ClassVar[EngineRemoteStart.RunningStatus]
    RUNNING_STATUS_UNSPECIFIED: EngineRemoteStart.RunningStatus
    RUNNING_STATUS_OFF: EngineRemoteStart.RunningStatus
    RUNNING_STATUS_STARTING: EngineRemoteStart.RunningStatus
    RUNNING_STATUS_RUNNING: EngineRemoteStart.RunningStatus
    RUNNING_STATUS_STOPPING: EngineRemoteStart.RunningStatus
    class ErrorType(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
        __slots__ = ()
        ERROR_TYPE_UNSPECIFIED: _ClassVar[EngineRemoteStart.ErrorType]
        ERROR_TYPE_EXCEEDED_MAX_ATTEMPT: _ClassVar[EngineRemoteStart.ErrorType]
        ERROR_TYPE_CAR_UNLOCKED: _ClassVar[EngineRemoteStart.ErrorType]
        ERROR_TYPE_KEY_IN_CAR: _ClassVar[EngineRemoteStart.ErrorType]
        ERROR_TYPE_DOOR_OPEN: _ClassVar[EngineRemoteStart.ErrorType]
        ERROR_TYPE_HOOD_OPEN: _ClassVar[EngineRemoteStart.ErrorType]
        ERROR_TYPE_INCORRECT_GEAR: _ClassVar[EngineRemoteStart.ErrorType]
        ERROR_TYPE_PERSON_IN_CAR: _ClassVar[EngineRemoteStart.ErrorType]
        ERROR_TYPE_PEDAL_PRESSED: _ClassVar[EngineRemoteStart.ErrorType]
        ERROR_TYPE_LOW_FUEL: _ClassVar[EngineRemoteStart.ErrorType]
        ERROR_TYPE_LOW_BATTERY: _ClassVar[EngineRemoteStart.ErrorType]
        ERROR_TYPE_LOW_BATTERY_AND_FUEL: _ClassVar[EngineRemoteStart.ErrorType]
        ERROR_TYPE_CHARGER_PLUGGED: _ClassVar[EngineRemoteStart.ErrorType]
        ERROR_TYPE_ENGINE_COOLANT_FAULT: _ClassVar[EngineRemoteStart.ErrorType]
        ERROR_TYPE_BATTERY_COOLANT_FAULT: _ClassVar[EngineRemoteStart.ErrorType]
        ERROR_TYPE_SERVICE_REQUIRED: _ClassVar[EngineRemoteStart.ErrorType]
        ERROR_TYPE_OTHER: _ClassVar[EngineRemoteStart.ErrorType]
    ERROR_TYPE_UNSPECIFIED: EngineRemoteStart.ErrorType
    ERROR_TYPE_EXCEEDED_MAX_ATTEMPT: EngineRemoteStart.ErrorType
    ERROR_TYPE_CAR_UNLOCKED: EngineRemoteStart.ErrorType
    ERROR_TYPE_KEY_IN_CAR: EngineRemoteStart.ErrorType
    ERROR_TYPE_DOOR_OPEN: EngineRemoteStart.ErrorType
    ERROR_TYPE_HOOD_OPEN: EngineRemoteStart.ErrorType
    ERROR_TYPE_INCORRECT_GEAR: EngineRemoteStart.ErrorType
    ERROR_TYPE_PERSON_IN_CAR: EngineRemoteStart.ErrorType
    ERROR_TYPE_PEDAL_PRESSED: EngineRemoteStart.ErrorType
    ERROR_TYPE_LOW_FUEL: EngineRemoteStart.ErrorType
    ERROR_TYPE_LOW_BATTERY: EngineRemoteStart.ErrorType
    ERROR_TYPE_LOW_BATTERY_AND_FUEL: EngineRemoteStart.ErrorType
    ERROR_TYPE_CHARGER_PLUGGED: EngineRemoteStart.ErrorType
    ERROR_TYPE_ENGINE_COOLANT_FAULT: EngineRemoteStart.ErrorType
    ERROR_TYPE_BATTERY_COOLANT_FAULT: EngineRemoteStart.ErrorType
    ERROR_TYPE_SERVICE_REQUIRED: EngineRemoteStart.ErrorType
    ERROR_TYPE_OTHER: EngineRemoteStart.ErrorType
    TIMESTAMP_FIELD_NUMBER: _ClassVar[int]
    RUNNING_STATUS_FIELD_NUMBER: _ClassVar[int]
    ERROR_FIELD_NUMBER: _ClassVar[int]
    STARTED_AT_FIELD_NUMBER: _ClassVar[int]
    ENDING_AT_FIELD_NUMBER: _ClassVar[int]
    timestamp: _timestamp_pb2.Timestamp
    running_status: EngineRemoteStart.RunningStatus
    error: EngineRemoteStart.ErrorType
    started_at: _timestamp_pb2.Timestamp
    ending_at: _timestamp_pb2.Timestamp
    def __init__(self, timestamp: _Optional[_Union[_timestamp_pb2.Timestamp, _Mapping]] = ..., running_status: _Optional[_Union[EngineRemoteStart.RunningStatus, str]] = ..., error: _Optional[_Union[EngineRemoteStart.ErrorType, str]] = ..., started_at: _Optional[_Union[_timestamp_pb2.Timestamp, _Mapping]] = ..., ending_at: _Optional[_Union[_timestamp_pb2.Timestamp, _Mapping]] = ...) -> None: ...

class GetEngineRemoteStartRequest(_message.Message):
    __slots__ = ("id", "vin")
    ID_FIELD_NUMBER: _ClassVar[int]
    VIN_FIELD_NUMBER: _ClassVar[int]
    id: str
    vin: str
    def __init__(self, id: _Optional[str] = ..., vin: _Optional[str] = ...) -> None: ...

class GetEngineRemoteStartResponse(_message.Message):
    __slots__ = ("id", "vin", "engine_remote_start")
    ID_FIELD_NUMBER: _ClassVar[int]
    VIN_FIELD_NUMBER: _ClassVar[int]
    ENGINE_REMOTE_START_FIELD_NUMBER: _ClassVar[int]
    id: str
    vin: str
    engine_remote_start: EngineRemoteStart
    def __init__(self, id: _Optional[str] = ..., vin: _Optional[str] = ..., engine_remote_start: _Optional[_Union[EngineRemoteStart, _Mapping]] = ...) -> None: ...
