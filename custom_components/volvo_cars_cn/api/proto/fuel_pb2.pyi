from . import timestamp_pb2 as _timestamp_pb2
from google.protobuf import descriptor as _descriptor
from google.protobuf import message as _message
from collections.abc import Mapping as _Mapping
from typing import ClassVar as _ClassVar, Optional as _Optional, Union as _Union

DESCRIPTOR: _descriptor.FileDescriptor

class Fuel(_message.Message):
    __slots__ = ("timestamp", "distance_to_empty_km", "average_fuel_consumption_liters_per_100_km", "fuel_amount_liters", "distance_to_empty_miles", "average_fuel_consumption_liters_per_100_km_automatic")
    TIMESTAMP_FIELD_NUMBER: _ClassVar[int]
    DISTANCE_TO_EMPTY_KM_FIELD_NUMBER: _ClassVar[int]
    AVERAGE_FUEL_CONSUMPTION_LITERS_PER_100_KM_FIELD_NUMBER: _ClassVar[int]
    FUEL_AMOUNT_LITERS_FIELD_NUMBER: _ClassVar[int]
    DISTANCE_TO_EMPTY_MILES_FIELD_NUMBER: _ClassVar[int]
    AVERAGE_FUEL_CONSUMPTION_LITERS_PER_100_KM_AUTOMATIC_FIELD_NUMBER: _ClassVar[int]
    timestamp: _timestamp_pb2.Timestamp
    distance_to_empty_km: int
    average_fuel_consumption_liters_per_100_km: float
    fuel_amount_liters: float
    distance_to_empty_miles: int
    average_fuel_consumption_liters_per_100_km_automatic: float
    def __init__(self, timestamp: _Optional[_Union[_timestamp_pb2.Timestamp, _Mapping]] = ..., distance_to_empty_km: _Optional[int] = ..., average_fuel_consumption_liters_per_100_km: _Optional[float] = ..., fuel_amount_liters: _Optional[float] = ..., distance_to_empty_miles: _Optional[int] = ..., average_fuel_consumption_liters_per_100_km_automatic: _Optional[float] = ...) -> None: ...

class GetFuelRequest(_message.Message):
    __slots__ = ("id", "vin")
    ID_FIELD_NUMBER: _ClassVar[int]
    VIN_FIELD_NUMBER: _ClassVar[int]
    id: str
    vin: str
    def __init__(self, id: _Optional[str] = ..., vin: _Optional[str] = ...) -> None: ...

class GetFuelResponse(_message.Message):
    __slots__ = ("id", "vin", "fuel")
    ID_FIELD_NUMBER: _ClassVar[int]
    VIN_FIELD_NUMBER: _ClassVar[int]
    FUEL_FIELD_NUMBER: _ClassVar[int]
    id: str
    vin: str
    fuel: Fuel
    def __init__(self, id: _Optional[str] = ..., vin: _Optional[str] = ..., fuel: _Optional[_Union[Fuel, _Mapping]] = ...) -> None: ...
