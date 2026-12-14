from . import timestamp_pb2 as _timestamp_pb2
from google.protobuf import descriptor as _descriptor
from google.protobuf import message as _message
from collections.abc import Mapping as _Mapping
from typing import ClassVar as _ClassVar, Optional as _Optional, Union as _Union

DESCRIPTOR: _descriptor.FileDescriptor

class Odometer(_message.Message):
    __slots__ = ("timestamp", "odometer_meters", "trip_meter_manual_km", "trip_meter_automatic_km", "average_speed_km_per_hour", "average_speed_km_per_hour_automatic", "trip_meter_since_charge_km", "average_speed_km_per_hour_since_charge")
    TIMESTAMP_FIELD_NUMBER: _ClassVar[int]
    ODOMETER_METERS_FIELD_NUMBER: _ClassVar[int]
    TRIP_METER_MANUAL_KM_FIELD_NUMBER: _ClassVar[int]
    TRIP_METER_AUTOMATIC_KM_FIELD_NUMBER: _ClassVar[int]
    AVERAGE_SPEED_KM_PER_HOUR_FIELD_NUMBER: _ClassVar[int]
    AVERAGE_SPEED_KM_PER_HOUR_AUTOMATIC_FIELD_NUMBER: _ClassVar[int]
    TRIP_METER_SINCE_CHARGE_KM_FIELD_NUMBER: _ClassVar[int]
    AVERAGE_SPEED_KM_PER_HOUR_SINCE_CHARGE_FIELD_NUMBER: _ClassVar[int]
    timestamp: _timestamp_pb2.Timestamp
    odometer_meters: int
    trip_meter_manual_km: float
    trip_meter_automatic_km: float
    average_speed_km_per_hour: int
    average_speed_km_per_hour_automatic: int
    trip_meter_since_charge_km: float
    average_speed_km_per_hour_since_charge: int
    def __init__(self, timestamp: _Optional[_Union[_timestamp_pb2.Timestamp, _Mapping]] = ..., odometer_meters: _Optional[int] = ..., trip_meter_manual_km: _Optional[float] = ..., trip_meter_automatic_km: _Optional[float] = ..., average_speed_km_per_hour: _Optional[int] = ..., average_speed_km_per_hour_automatic: _Optional[int] = ..., trip_meter_since_charge_km: _Optional[float] = ..., average_speed_km_per_hour_since_charge: _Optional[int] = ...) -> None: ...

class GetOdometerRequest(_message.Message):
    __slots__ = ("id", "vin")
    ID_FIELD_NUMBER: _ClassVar[int]
    VIN_FIELD_NUMBER: _ClassVar[int]
    id: str
    vin: str
    def __init__(self, id: _Optional[str] = ..., vin: _Optional[str] = ...) -> None: ...

class GetOdometerResponse(_message.Message):
    __slots__ = ("id", "vin", "odometer")
    ID_FIELD_NUMBER: _ClassVar[int]
    VIN_FIELD_NUMBER: _ClassVar[int]
    ODOMETER_FIELD_NUMBER: _ClassVar[int]
    id: str
    vin: str
    odometer: Odometer
    def __init__(self, id: _Optional[str] = ..., vin: _Optional[str] = ..., odometer: _Optional[_Union[Odometer, _Mapping]] = ...) -> None: ...
