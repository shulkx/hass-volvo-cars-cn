from . import timestamp_pb2 as _timestamp_pb2
from google.protobuf.internal import enum_type_wrapper as _enum_type_wrapper
from google.protobuf import descriptor as _descriptor
from google.protobuf import message as _message
from collections.abc import Mapping as _Mapping
from typing import ClassVar as _ClassVar, Optional as _Optional, Union as _Union

DESCRIPTOR: _descriptor.FileDescriptor

class PreCleaning(_message.Message):
    __slots__ = ("timestamp", "last_cycle_completed", "measurement_date", "started_at", "ending_at", "running_status", "start_reason", "last_cycle_valid", "measured_air_quality_index", "measured_particulate_matter_25", "runtime_left_minutes", "error")
    class RunningStatus(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
        __slots__ = ()
        RUNNING_STATUS_UNSPECIFIED: _ClassVar[PreCleaning.RunningStatus]
        RUNNING_STATUS_ON: _ClassVar[PreCleaning.RunningStatus]
        RUNNING_STATUS_OFF: _ClassVar[PreCleaning.RunningStatus]
        RUNNING_STATUS_PENDING: _ClassVar[PreCleaning.RunningStatus]
    RUNNING_STATUS_UNSPECIFIED: PreCleaning.RunningStatus
    RUNNING_STATUS_ON: PreCleaning.RunningStatus
    RUNNING_STATUS_OFF: PreCleaning.RunningStatus
    RUNNING_STATUS_PENDING: PreCleaning.RunningStatus
    class StartReason(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
        __slots__ = ()
        START_REASON_UNSPECIFIED: _ClassVar[PreCleaning.StartReason]
        START_REASON_REMOTE: _ClassVar[PreCleaning.StartReason]
        START_REASON_MANUALLY_FROM_CAR: _ClassVar[PreCleaning.StartReason]
    START_REASON_UNSPECIFIED: PreCleaning.StartReason
    START_REASON_REMOTE: PreCleaning.StartReason
    START_REASON_MANUALLY_FROM_CAR: PreCleaning.StartReason
    class ErrorType(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
        __slots__ = ()
        ERROR_TYPE_UNSPECIFIED: _ClassVar[PreCleaning.ErrorType]
        ERROR_TYPE_GENERIC_ERROR: _ClassVar[PreCleaning.ErrorType]
        ERROR_TYPE_INTERRUPTED: _ClassVar[PreCleaning.ErrorType]
    ERROR_TYPE_UNSPECIFIED: PreCleaning.ErrorType
    ERROR_TYPE_GENERIC_ERROR: PreCleaning.ErrorType
    ERROR_TYPE_INTERRUPTED: PreCleaning.ErrorType
    TIMESTAMP_FIELD_NUMBER: _ClassVar[int]
    LAST_CYCLE_COMPLETED_FIELD_NUMBER: _ClassVar[int]
    MEASUREMENT_DATE_FIELD_NUMBER: _ClassVar[int]
    STARTED_AT_FIELD_NUMBER: _ClassVar[int]
    ENDING_AT_FIELD_NUMBER: _ClassVar[int]
    RUNNING_STATUS_FIELD_NUMBER: _ClassVar[int]
    START_REASON_FIELD_NUMBER: _ClassVar[int]
    LAST_CYCLE_VALID_FIELD_NUMBER: _ClassVar[int]
    MEASURED_AIR_QUALITY_INDEX_FIELD_NUMBER: _ClassVar[int]
    MEASURED_PARTICULATE_MATTER_25_FIELD_NUMBER: _ClassVar[int]
    RUNTIME_LEFT_MINUTES_FIELD_NUMBER: _ClassVar[int]
    ERROR_FIELD_NUMBER: _ClassVar[int]
    timestamp: _timestamp_pb2.Timestamp
    last_cycle_completed: _timestamp_pb2.Timestamp
    measurement_date: _timestamp_pb2.Timestamp
    started_at: _timestamp_pb2.Timestamp
    ending_at: _timestamp_pb2.Timestamp
    running_status: PreCleaning.RunningStatus
    start_reason: PreCleaning.StartReason
    last_cycle_valid: bool
    measured_air_quality_index: int
    measured_particulate_matter_25: int
    runtime_left_minutes: int
    error: PreCleaning.ErrorType
    def __init__(self, timestamp: _Optional[_Union[_timestamp_pb2.Timestamp, _Mapping]] = ..., last_cycle_completed: _Optional[_Union[_timestamp_pb2.Timestamp, _Mapping]] = ..., measurement_date: _Optional[_Union[_timestamp_pb2.Timestamp, _Mapping]] = ..., started_at: _Optional[_Union[_timestamp_pb2.Timestamp, _Mapping]] = ..., ending_at: _Optional[_Union[_timestamp_pb2.Timestamp, _Mapping]] = ..., running_status: _Optional[_Union[PreCleaning.RunningStatus, str]] = ..., start_reason: _Optional[_Union[PreCleaning.StartReason, str]] = ..., last_cycle_valid: _Optional[bool] = ..., measured_air_quality_index: _Optional[int] = ..., measured_particulate_matter_25: _Optional[int] = ..., runtime_left_minutes: _Optional[int] = ..., error: _Optional[_Union[PreCleaning.ErrorType, str]] = ...) -> None: ...

class GetPreCleaningRequest(_message.Message):
    __slots__ = ("id", "vin")
    ID_FIELD_NUMBER: _ClassVar[int]
    VIN_FIELD_NUMBER: _ClassVar[int]
    id: str
    vin: str
    def __init__(self, id: _Optional[str] = ..., vin: _Optional[str] = ...) -> None: ...

class GetPreCleaningResponse(_message.Message):
    __slots__ = ("id", "vin", "pre_cleaning")
    ID_FIELD_NUMBER: _ClassVar[int]
    VIN_FIELD_NUMBER: _ClassVar[int]
    PRE_CLEANING_FIELD_NUMBER: _ClassVar[int]
    id: str
    vin: str
    pre_cleaning: PreCleaning
    def __init__(self, id: _Optional[str] = ..., vin: _Optional[str] = ..., pre_cleaning: _Optional[_Union[PreCleaning, _Mapping]] = ...) -> None: ...
