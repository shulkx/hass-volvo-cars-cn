from . import timestamp_pb2 as _timestamp_pb2
from google.protobuf.internal import enum_type_wrapper as _enum_type_wrapper
from google.protobuf import descriptor as _descriptor
from google.protobuf import message as _message
from collections.abc import Mapping as _Mapping
from typing import ClassVar as _ClassVar, Optional as _Optional, Union as _Union

DESCRIPTOR: _descriptor.FileDescriptor

class Exterior(_message.Message):
    __slots__ = ("timestamp", "central_lock", "front_left_door", "front_right_door", "rear_left_door", "rear_right_door", "front_left_window", "front_right_window", "rear_left_window", "rear_right_window", "hood", "tailgate", "tank_lid", "sunroof", "alarm", "tailgate_lock")
    class LockStatus(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
        __slots__ = ()
        LOCK_STATUS_UNSPECIFIED: _ClassVar[Exterior.LockStatus]
        LOCK_STATUS_UNLOCKED: _ClassVar[Exterior.LockStatus]
        LOCK_STATUS_LOCKED: _ClassVar[Exterior.LockStatus]
    LOCK_STATUS_UNSPECIFIED: Exterior.LockStatus
    LOCK_STATUS_UNLOCKED: Exterior.LockStatus
    LOCK_STATUS_LOCKED: Exterior.LockStatus
    class OpenStatus(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
        __slots__ = ()
        OPEN_STATUS_UNSPECIFIED: _ClassVar[Exterior.OpenStatus]
        OPEN_STATUS_OPEN: _ClassVar[Exterior.OpenStatus]
        OPEN_STATUS_CLOSED: _ClassVar[Exterior.OpenStatus]
        OPEN_STATUS_AJAR: _ClassVar[Exterior.OpenStatus]
    OPEN_STATUS_UNSPECIFIED: Exterior.OpenStatus
    OPEN_STATUS_OPEN: Exterior.OpenStatus
    OPEN_STATUS_CLOSED: Exterior.OpenStatus
    OPEN_STATUS_AJAR: Exterior.OpenStatus
    class AlarmStatus(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
        __slots__ = ()
        ALARM_STATUS_UNSPECIFIED: _ClassVar[Exterior.AlarmStatus]
        ALARM_STATUS_IDLE: _ClassVar[Exterior.AlarmStatus]
        ALARM_STATUS_TRIGGERED: _ClassVar[Exterior.AlarmStatus]
    ALARM_STATUS_UNSPECIFIED: Exterior.AlarmStatus
    ALARM_STATUS_IDLE: Exterior.AlarmStatus
    ALARM_STATUS_TRIGGERED: Exterior.AlarmStatus
    TIMESTAMP_FIELD_NUMBER: _ClassVar[int]
    CENTRAL_LOCK_FIELD_NUMBER: _ClassVar[int]
    FRONT_LEFT_DOOR_FIELD_NUMBER: _ClassVar[int]
    FRONT_RIGHT_DOOR_FIELD_NUMBER: _ClassVar[int]
    REAR_LEFT_DOOR_FIELD_NUMBER: _ClassVar[int]
    REAR_RIGHT_DOOR_FIELD_NUMBER: _ClassVar[int]
    FRONT_LEFT_WINDOW_FIELD_NUMBER: _ClassVar[int]
    FRONT_RIGHT_WINDOW_FIELD_NUMBER: _ClassVar[int]
    REAR_LEFT_WINDOW_FIELD_NUMBER: _ClassVar[int]
    REAR_RIGHT_WINDOW_FIELD_NUMBER: _ClassVar[int]
    HOOD_FIELD_NUMBER: _ClassVar[int]
    TAILGATE_FIELD_NUMBER: _ClassVar[int]
    TANK_LID_FIELD_NUMBER: _ClassVar[int]
    SUNROOF_FIELD_NUMBER: _ClassVar[int]
    ALARM_FIELD_NUMBER: _ClassVar[int]
    TAILGATE_LOCK_FIELD_NUMBER: _ClassVar[int]
    timestamp: _timestamp_pb2.Timestamp
    central_lock: Exterior.LockStatus
    front_left_door: Exterior.OpenStatus
    front_right_door: Exterior.OpenStatus
    rear_left_door: Exterior.OpenStatus
    rear_right_door: Exterior.OpenStatus
    front_left_window: Exterior.OpenStatus
    front_right_window: Exterior.OpenStatus
    rear_left_window: Exterior.OpenStatus
    rear_right_window: Exterior.OpenStatus
    hood: Exterior.OpenStatus
    tailgate: Exterior.OpenStatus
    tank_lid: Exterior.OpenStatus
    sunroof: Exterior.OpenStatus
    alarm: Exterior.AlarmStatus
    tailgate_lock: Exterior.LockStatus
    def __init__(self, timestamp: _Optional[_Union[_timestamp_pb2.Timestamp, _Mapping]] = ..., central_lock: _Optional[_Union[Exterior.LockStatus, str]] = ..., front_left_door: _Optional[_Union[Exterior.OpenStatus, str]] = ..., front_right_door: _Optional[_Union[Exterior.OpenStatus, str]] = ..., rear_left_door: _Optional[_Union[Exterior.OpenStatus, str]] = ..., rear_right_door: _Optional[_Union[Exterior.OpenStatus, str]] = ..., front_left_window: _Optional[_Union[Exterior.OpenStatus, str]] = ..., front_right_window: _Optional[_Union[Exterior.OpenStatus, str]] = ..., rear_left_window: _Optional[_Union[Exterior.OpenStatus, str]] = ..., rear_right_window: _Optional[_Union[Exterior.OpenStatus, str]] = ..., hood: _Optional[_Union[Exterior.OpenStatus, str]] = ..., tailgate: _Optional[_Union[Exterior.OpenStatus, str]] = ..., tank_lid: _Optional[_Union[Exterior.OpenStatus, str]] = ..., sunroof: _Optional[_Union[Exterior.OpenStatus, str]] = ..., alarm: _Optional[_Union[Exterior.AlarmStatus, str]] = ..., tailgate_lock: _Optional[_Union[Exterior.LockStatus, str]] = ...) -> None: ...

class GetExteriorRequest(_message.Message):
    __slots__ = ("id", "vin")
    ID_FIELD_NUMBER: _ClassVar[int]
    VIN_FIELD_NUMBER: _ClassVar[int]
    id: str
    vin: str
    def __init__(self, id: _Optional[str] = ..., vin: _Optional[str] = ...) -> None: ...

class GetExteriorResponse(_message.Message):
    __slots__ = ("id", "vin", "exterior")
    ID_FIELD_NUMBER: _ClassVar[int]
    VIN_FIELD_NUMBER: _ClassVar[int]
    EXTERIOR_FIELD_NUMBER: _ClassVar[int]
    id: str
    vin: str
    exterior: Exterior
    def __init__(self, id: _Optional[str] = ..., vin: _Optional[str] = ..., exterior: _Optional[_Union[Exterior, _Mapping]] = ...) -> None: ...
