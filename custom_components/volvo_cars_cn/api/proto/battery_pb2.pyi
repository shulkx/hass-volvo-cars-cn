from . import timestamp_pb2 as _timestamp_pb2
from google.protobuf.internal import enum_type_wrapper as _enum_type_wrapper
from google.protobuf import descriptor as _descriptor
from google.protobuf import message as _message
from collections.abc import Mapping as _Mapping
from typing import ClassVar as _ClassVar, Optional as _Optional, Union as _Union

DESCRIPTOR: _descriptor.FileDescriptor

class Battery(_message.Message):
    __slots__ = ("timestamp", "battery_charge_level_percentage", "average_energy_consumption_kwh_per_100_km", "estimated_distance_to_empty_km", "estimated_charging_time_to_full_minutes", "charger_connection_status", "charging_status", "estimated_distance_to_empty_miles", "estimated_charging_time_minutes_to_target_distance", "charging_power_watts", "charging_current_amps", "average_energy_consumption_kwh_per_100_km_automatic", "average_energy_consumption_kwh_per_100_km_since_charge", "total_energy_consumption_wh", "total_energy_consumption_wh_automatic", "total_energy_consumption_wh_since_charge", "charging_type", "charging_voltage_volts", "estimated_charging_time_minutes_to_minimum_soc", "energy_consumption_wh_manual", "energy_consumption_wh_automatic", "energy_consumption_wh_since_charge", "energy_consumption_percentage_manual", "energy_consumption_percentage_automatic", "energy_consumption_percentage_since_charge", "charger_power_status")
    class ChargerConnectionStatus(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
        __slots__ = ()
        CHARGER_CONNECTION_STATUS_UNSPECIFIED: _ClassVar[Battery.ChargerConnectionStatus]
        CHARGER_CONNECTION_STATUS_CONNECTED: _ClassVar[Battery.ChargerConnectionStatus]
        CHARGER_CONNECTION_STATUS_DISCONNECTED: _ClassVar[Battery.ChargerConnectionStatus]
        CHARGER_CONNECTION_STATUS_FAULT: _ClassVar[Battery.ChargerConnectionStatus]
    CHARGER_CONNECTION_STATUS_UNSPECIFIED: Battery.ChargerConnectionStatus
    CHARGER_CONNECTION_STATUS_CONNECTED: Battery.ChargerConnectionStatus
    CHARGER_CONNECTION_STATUS_DISCONNECTED: Battery.ChargerConnectionStatus
    CHARGER_CONNECTION_STATUS_FAULT: Battery.ChargerConnectionStatus
    class ChargingStatus(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
        __slots__ = ()
        CHARGING_STATUS_UNSPECIFIED: _ClassVar[Battery.ChargingStatus]
        CHARGING_STATUS_CHARGING: _ClassVar[Battery.ChargingStatus]
        CHARGING_STATUS_IDLE: _ClassVar[Battery.ChargingStatus]
        CHARGING_STATUS_SCHEDULED: _ClassVar[Battery.ChargingStatus]
        CHARGING_STATUS_DISCHARGING: _ClassVar[Battery.ChargingStatus]
        CHARGING_STATUS_ERROR: _ClassVar[Battery.ChargingStatus]
        CHARGING_STATUS_SMART_CHARGING: _ClassVar[Battery.ChargingStatus]
        CHARGING_STATUS_DONE: _ClassVar[Battery.ChargingStatus]
        CHARGING_STATUS_SMART_CHARGING_PAUSED: _ClassVar[Battery.ChargingStatus]
    CHARGING_STATUS_UNSPECIFIED: Battery.ChargingStatus
    CHARGING_STATUS_CHARGING: Battery.ChargingStatus
    CHARGING_STATUS_IDLE: Battery.ChargingStatus
    CHARGING_STATUS_SCHEDULED: Battery.ChargingStatus
    CHARGING_STATUS_DISCHARGING: Battery.ChargingStatus
    CHARGING_STATUS_ERROR: Battery.ChargingStatus
    CHARGING_STATUS_SMART_CHARGING: Battery.ChargingStatus
    CHARGING_STATUS_DONE: Battery.ChargingStatus
    CHARGING_STATUS_SMART_CHARGING_PAUSED: Battery.ChargingStatus
    class ChargingType(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
        __slots__ = ()
        CHARGING_TYPE_UNSPECIFIED: _ClassVar[Battery.ChargingType]
        CHARGING_TYPE_NONE: _ClassVar[Battery.ChargingType]
        CHARGING_TYPE_AC: _ClassVar[Battery.ChargingType]
        CHARGING_TYPE_DC: _ClassVar[Battery.ChargingType]
        CHARGING_TYPE_WIRELESS: _ClassVar[Battery.ChargingType]
    CHARGING_TYPE_UNSPECIFIED: Battery.ChargingType
    CHARGING_TYPE_NONE: Battery.ChargingType
    CHARGING_TYPE_AC: Battery.ChargingType
    CHARGING_TYPE_DC: Battery.ChargingType
    CHARGING_TYPE_WIRELESS: Battery.ChargingType
    class ChargerPowerStatus(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
        __slots__ = ()
        CHARGER_POWER_STATUS_UNSPECIFIED: _ClassVar[Battery.ChargerPowerStatus]
        CHARGER_POWER_STATUS_NO_POWER_AVAILABLE: _ClassVar[Battery.ChargerPowerStatus]
        CHARGER_POWER_STATUS_INITIALIZATION: _ClassVar[Battery.ChargerPowerStatus]
        CHARGER_POWER_STATUS_POWER_AVAILABLE_BUT_NOT_ACTIVATED: _ClassVar[Battery.ChargerPowerStatus]
        CHARGER_POWER_STATUS_PROVIDING_POWER: _ClassVar[Battery.ChargerPowerStatus]
        CHARGER_POWER_STATUS_FAULT: _ClassVar[Battery.ChargerPowerStatus]
    CHARGER_POWER_STATUS_UNSPECIFIED: Battery.ChargerPowerStatus
    CHARGER_POWER_STATUS_NO_POWER_AVAILABLE: Battery.ChargerPowerStatus
    CHARGER_POWER_STATUS_INITIALIZATION: Battery.ChargerPowerStatus
    CHARGER_POWER_STATUS_POWER_AVAILABLE_BUT_NOT_ACTIVATED: Battery.ChargerPowerStatus
    CHARGER_POWER_STATUS_PROVIDING_POWER: Battery.ChargerPowerStatus
    CHARGER_POWER_STATUS_FAULT: Battery.ChargerPowerStatus
    class EnergyConsumptionWh(_message.Message):
        __slots__ = ("other", "driving", "climate", "battery")
        OTHER_FIELD_NUMBER: _ClassVar[int]
        DRIVING_FIELD_NUMBER: _ClassVar[int]
        CLIMATE_FIELD_NUMBER: _ClassVar[int]
        BATTERY_FIELD_NUMBER: _ClassVar[int]
        other: int
        driving: int
        climate: int
        battery: int
        def __init__(self, other: _Optional[int] = ..., driving: _Optional[int] = ..., climate: _Optional[int] = ..., battery: _Optional[int] = ...) -> None: ...
    class EnergyConsumptionPercentage(_message.Message):
        __slots__ = ("other", "driving", "climate", "battery")
        OTHER_FIELD_NUMBER: _ClassVar[int]
        DRIVING_FIELD_NUMBER: _ClassVar[int]
        CLIMATE_FIELD_NUMBER: _ClassVar[int]
        BATTERY_FIELD_NUMBER: _ClassVar[int]
        other: int
        driving: int
        climate: int
        battery: int
        def __init__(self, other: _Optional[int] = ..., driving: _Optional[int] = ..., climate: _Optional[int] = ..., battery: _Optional[int] = ...) -> None: ...
    TIMESTAMP_FIELD_NUMBER: _ClassVar[int]
    BATTERY_CHARGE_LEVEL_PERCENTAGE_FIELD_NUMBER: _ClassVar[int]
    AVERAGE_ENERGY_CONSUMPTION_KWH_PER_100_KM_FIELD_NUMBER: _ClassVar[int]
    ESTIMATED_DISTANCE_TO_EMPTY_KM_FIELD_NUMBER: _ClassVar[int]
    ESTIMATED_CHARGING_TIME_TO_FULL_MINUTES_FIELD_NUMBER: _ClassVar[int]
    CHARGER_CONNECTION_STATUS_FIELD_NUMBER: _ClassVar[int]
    CHARGING_STATUS_FIELD_NUMBER: _ClassVar[int]
    ESTIMATED_DISTANCE_TO_EMPTY_MILES_FIELD_NUMBER: _ClassVar[int]
    ESTIMATED_CHARGING_TIME_MINUTES_TO_TARGET_DISTANCE_FIELD_NUMBER: _ClassVar[int]
    CHARGING_POWER_WATTS_FIELD_NUMBER: _ClassVar[int]
    CHARGING_CURRENT_AMPS_FIELD_NUMBER: _ClassVar[int]
    AVERAGE_ENERGY_CONSUMPTION_KWH_PER_100_KM_AUTOMATIC_FIELD_NUMBER: _ClassVar[int]
    AVERAGE_ENERGY_CONSUMPTION_KWH_PER_100_KM_SINCE_CHARGE_FIELD_NUMBER: _ClassVar[int]
    TOTAL_ENERGY_CONSUMPTION_WH_FIELD_NUMBER: _ClassVar[int]
    TOTAL_ENERGY_CONSUMPTION_WH_AUTOMATIC_FIELD_NUMBER: _ClassVar[int]
    TOTAL_ENERGY_CONSUMPTION_WH_SINCE_CHARGE_FIELD_NUMBER: _ClassVar[int]
    CHARGING_TYPE_FIELD_NUMBER: _ClassVar[int]
    CHARGING_VOLTAGE_VOLTS_FIELD_NUMBER: _ClassVar[int]
    ESTIMATED_CHARGING_TIME_MINUTES_TO_MINIMUM_SOC_FIELD_NUMBER: _ClassVar[int]
    ENERGY_CONSUMPTION_WH_MANUAL_FIELD_NUMBER: _ClassVar[int]
    ENERGY_CONSUMPTION_WH_AUTOMATIC_FIELD_NUMBER: _ClassVar[int]
    ENERGY_CONSUMPTION_WH_SINCE_CHARGE_FIELD_NUMBER: _ClassVar[int]
    ENERGY_CONSUMPTION_PERCENTAGE_MANUAL_FIELD_NUMBER: _ClassVar[int]
    ENERGY_CONSUMPTION_PERCENTAGE_AUTOMATIC_FIELD_NUMBER: _ClassVar[int]
    ENERGY_CONSUMPTION_PERCENTAGE_SINCE_CHARGE_FIELD_NUMBER: _ClassVar[int]
    CHARGER_POWER_STATUS_FIELD_NUMBER: _ClassVar[int]
    timestamp: _timestamp_pb2.Timestamp
    battery_charge_level_percentage: float
    average_energy_consumption_kwh_per_100_km: float
    estimated_distance_to_empty_km: int
    estimated_charging_time_to_full_minutes: int
    charger_connection_status: Battery.ChargerConnectionStatus
    charging_status: Battery.ChargingStatus
    estimated_distance_to_empty_miles: int
    estimated_charging_time_minutes_to_target_distance: int
    charging_power_watts: int
    charging_current_amps: int
    average_energy_consumption_kwh_per_100_km_automatic: float
    average_energy_consumption_kwh_per_100_km_since_charge: float
    total_energy_consumption_wh: float
    total_energy_consumption_wh_automatic: float
    total_energy_consumption_wh_since_charge: float
    charging_type: Battery.ChargingType
    charging_voltage_volts: int
    estimated_charging_time_minutes_to_minimum_soc: int
    energy_consumption_wh_manual: Battery.EnergyConsumptionWh
    energy_consumption_wh_automatic: Battery.EnergyConsumptionWh
    energy_consumption_wh_since_charge: Battery.EnergyConsumptionWh
    energy_consumption_percentage_manual: Battery.EnergyConsumptionPercentage
    energy_consumption_percentage_automatic: Battery.EnergyConsumptionPercentage
    energy_consumption_percentage_since_charge: Battery.EnergyConsumptionPercentage
    charger_power_status: Battery.ChargerPowerStatus
    def __init__(self, timestamp: _Optional[_Union[_timestamp_pb2.Timestamp, _Mapping]] = ..., battery_charge_level_percentage: _Optional[float] = ..., average_energy_consumption_kwh_per_100_km: _Optional[float] = ..., estimated_distance_to_empty_km: _Optional[int] = ..., estimated_charging_time_to_full_minutes: _Optional[int] = ..., charger_connection_status: _Optional[_Union[Battery.ChargerConnectionStatus, str]] = ..., charging_status: _Optional[_Union[Battery.ChargingStatus, str]] = ..., estimated_distance_to_empty_miles: _Optional[int] = ..., estimated_charging_time_minutes_to_target_distance: _Optional[int] = ..., charging_power_watts: _Optional[int] = ..., charging_current_amps: _Optional[int] = ..., average_energy_consumption_kwh_per_100_km_automatic: _Optional[float] = ..., average_energy_consumption_kwh_per_100_km_since_charge: _Optional[float] = ..., total_energy_consumption_wh: _Optional[float] = ..., total_energy_consumption_wh_automatic: _Optional[float] = ..., total_energy_consumption_wh_since_charge: _Optional[float] = ..., charging_type: _Optional[_Union[Battery.ChargingType, str]] = ..., charging_voltage_volts: _Optional[int] = ..., estimated_charging_time_minutes_to_minimum_soc: _Optional[int] = ..., energy_consumption_wh_manual: _Optional[_Union[Battery.EnergyConsumptionWh, _Mapping]] = ..., energy_consumption_wh_automatic: _Optional[_Union[Battery.EnergyConsumptionWh, _Mapping]] = ..., energy_consumption_wh_since_charge: _Optional[_Union[Battery.EnergyConsumptionWh, _Mapping]] = ..., energy_consumption_percentage_manual: _Optional[_Union[Battery.EnergyConsumptionPercentage, _Mapping]] = ..., energy_consumption_percentage_automatic: _Optional[_Union[Battery.EnergyConsumptionPercentage, _Mapping]] = ..., energy_consumption_percentage_since_charge: _Optional[_Union[Battery.EnergyConsumptionPercentage, _Mapping]] = ..., charger_power_status: _Optional[_Union[Battery.ChargerPowerStatus, str]] = ...) -> None: ...

class GetBatteryRequest(_message.Message):
    __slots__ = ("id", "vin")
    ID_FIELD_NUMBER: _ClassVar[int]
    VIN_FIELD_NUMBER: _ClassVar[int]
    id: str
    vin: str
    def __init__(self, id: _Optional[str] = ..., vin: _Optional[str] = ...) -> None: ...

class GetBatteryResponse(_message.Message):
    __slots__ = ("id", "vin", "battery")
    ID_FIELD_NUMBER: _ClassVar[int]
    VIN_FIELD_NUMBER: _ClassVar[int]
    BATTERY_FIELD_NUMBER: _ClassVar[int]
    id: str
    vin: str
    battery: Battery
    def __init__(self, id: _Optional[str] = ..., vin: _Optional[str] = ..., battery: _Optional[_Union[Battery, _Mapping]] = ...) -> None: ...
