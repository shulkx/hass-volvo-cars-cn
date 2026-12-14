from . import timestamp_pb2 as _timestamp_pb2
from google.protobuf.internal import enum_type_wrapper as _enum_type_wrapper
from google.protobuf import descriptor as _descriptor
from google.protobuf import message as _message
from collections.abc import Mapping as _Mapping
from typing import ClassVar as _ClassVar, Optional as _Optional, Union as _Union

DESCRIPTOR: _descriptor.FileDescriptor

class Availability(_message.Message):
    __slots__ = ("timestamp", "availability_status", "unavailable_reason", "usage_mode")
    class AvailabilityStatus(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
        __slots__ = ()
        AVAILABILITY_STATUS_UNSPECIFIED: _ClassVar[Availability.AvailabilityStatus]
        AVAILABILITY_STATUS_AVAILABLE: _ClassVar[Availability.AvailabilityStatus]
        AVAILABILITY_STATUS_UNAVAILABLE: _ClassVar[Availability.AvailabilityStatus]
    AVAILABILITY_STATUS_UNSPECIFIED: Availability.AvailabilityStatus
    AVAILABILITY_STATUS_AVAILABLE: Availability.AvailabilityStatus
    AVAILABILITY_STATUS_UNAVAILABLE: Availability.AvailabilityStatus
    class UnavailableReason(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
        __slots__ = ()
        UNAVAILABLE_REASON_UNSPECIFIED: _ClassVar[Availability.UnavailableReason]
        UNAVAILABLE_REASON_NO_INTERNET: _ClassVar[Availability.UnavailableReason]
        UNAVAILABLE_REASON_POWER_SAVING_MODE: _ClassVar[Availability.UnavailableReason]
        UNAVAILABLE_REASON_CAR_IN_USE: _ClassVar[Availability.UnavailableReason]
        UNAVAILABLE_REASON_OTA_INSTALLATION_IN_PROGRESS: _ClassVar[Availability.UnavailableReason]
        UNAVAILABLE_REASON_STOLEN_VEHICLE_TRACKING_IN_PROGRESS: _ClassVar[Availability.UnavailableReason]
        UNAVAILABLE_REASON_SERVICE_MODE_ACTIVE: _ClassVar[Availability.UnavailableReason]
    UNAVAILABLE_REASON_UNSPECIFIED: Availability.UnavailableReason
    UNAVAILABLE_REASON_NO_INTERNET: Availability.UnavailableReason
    UNAVAILABLE_REASON_POWER_SAVING_MODE: Availability.UnavailableReason
    UNAVAILABLE_REASON_CAR_IN_USE: Availability.UnavailableReason
    UNAVAILABLE_REASON_OTA_INSTALLATION_IN_PROGRESS: Availability.UnavailableReason
    UNAVAILABLE_REASON_STOLEN_VEHICLE_TRACKING_IN_PROGRESS: Availability.UnavailableReason
    UNAVAILABLE_REASON_SERVICE_MODE_ACTIVE: Availability.UnavailableReason
    class UsageMode(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
        __slots__ = ()
        USAGE_MODE_UNSPECIFIED: _ClassVar[Availability.UsageMode]
        USAGE_MODE_ABANDONED: _ClassVar[Availability.UsageMode]
        USAGE_MODE_INACTIVE: _ClassVar[Availability.UsageMode]
        USAGE_MODE_CONVENIENCE: _ClassVar[Availability.UsageMode]
        USAGE_MODE_ACTIVE: _ClassVar[Availability.UsageMode]
        USAGE_MODE_DRIVING: _ClassVar[Availability.UsageMode]
        USAGE_MODE_ENGINE_ON: _ClassVar[Availability.UsageMode]
        USAGE_MODE_ENGINE_OFF: _ClassVar[Availability.UsageMode]
    USAGE_MODE_UNSPECIFIED: Availability.UsageMode
    USAGE_MODE_ABANDONED: Availability.UsageMode
    USAGE_MODE_INACTIVE: Availability.UsageMode
    USAGE_MODE_CONVENIENCE: Availability.UsageMode
    USAGE_MODE_ACTIVE: Availability.UsageMode
    USAGE_MODE_DRIVING: Availability.UsageMode
    USAGE_MODE_ENGINE_ON: Availability.UsageMode
    USAGE_MODE_ENGINE_OFF: Availability.UsageMode
    TIMESTAMP_FIELD_NUMBER: _ClassVar[int]
    AVAILABILITY_STATUS_FIELD_NUMBER: _ClassVar[int]
    UNAVAILABLE_REASON_FIELD_NUMBER: _ClassVar[int]
    USAGE_MODE_FIELD_NUMBER: _ClassVar[int]
    timestamp: _timestamp_pb2.Timestamp
    availability_status: Availability.AvailabilityStatus
    unavailable_reason: Availability.UnavailableReason
    usage_mode: Availability.UsageMode
    def __init__(self, timestamp: _Optional[_Union[_timestamp_pb2.Timestamp, _Mapping]] = ..., availability_status: _Optional[_Union[Availability.AvailabilityStatus, str]] = ..., unavailable_reason: _Optional[_Union[Availability.UnavailableReason, str]] = ..., usage_mode: _Optional[_Union[Availability.UsageMode, str]] = ...) -> None: ...

class GetAvailabilityRequest(_message.Message):
    __slots__ = ("id", "vin")
    ID_FIELD_NUMBER: _ClassVar[int]
    VIN_FIELD_NUMBER: _ClassVar[int]
    id: str
    vin: str
    def __init__(self, id: _Optional[str] = ..., vin: _Optional[str] = ...) -> None: ...

class GetAvailabilityResponse(_message.Message):
    __slots__ = ("id", "vin", "availability")
    ID_FIELD_NUMBER: _ClassVar[int]
    VIN_FIELD_NUMBER: _ClassVar[int]
    AVAILABILITY_FIELD_NUMBER: _ClassVar[int]
    id: str
    vin: str
    availability: Availability
    def __init__(self, id: _Optional[str] = ..., vin: _Optional[str] = ..., availability: _Optional[_Union[Availability, _Mapping]] = ...) -> None: ...
