from . import timestamp_pb2 as _timestamp_pb2
from google.protobuf.internal import enum_type_wrapper as _enum_type_wrapper
from google.protobuf import descriptor as _descriptor
from google.protobuf import message as _message
from collections.abc import Mapping as _Mapping
from typing import ClassVar as _ClassVar, Optional as _Optional, Union as _Union

DESCRIPTOR: _descriptor.FileDescriptor

class Health(_message.Message):
    __slots__ = ("timestamp", "engine_hours_to_service", "days_to_service", "distance_to_service_km", "service_warning", "brake_fluid_level_warning", "engine_coolant_level_warning", "oil_level_warning", "front_left_tyre_pressure_warning", "front_right_tyre_pressure_warning", "rear_left_tyre_pressure_warning", "rear_right_tyre_pressure_warning", "washer_fluid_level_warning", "brake_light_left_warning", "brake_light_center_warning", "brake_light_right_warning", "fog_light_front_warning", "fog_light_rear_warning", "position_light_front_left_warning", "position_light_front_right_warning", "position_light_rear_left_warning", "position_light_rear_right_warning", "high_beam_left_warning", "high_beam_right_warning", "low_beam_left_warning", "low_beam_right_warning", "daytime_running_light_left_warning", "daytime_running_light_right_warning", "turn_indication_front_left_warning", "turn_indication_front_right_warning", "turn_indication_rear_left_warning", "turn_indication_rear_right_warning", "registration_plate_light_warning", "side_mark_lights_warning", "hazard_lights_warning", "reverse_lights_warning", "low_voltage_battery_warning", "front_left_tyre_pressure_kpa", "front_right_tyre_pressure_kpa", "rear_left_tyre_pressure_kpa", "rear_right_tyre_pressure_kpa")
    class ServiceWarning(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
        __slots__ = ()
        SERVICE_WARNING_UNSPECIFIED: _ClassVar[Health.ServiceWarning]
        SERVICE_WARNING_NO_WARNING: _ClassVar[Health.ServiceWarning]
        SERVICE_WARNING_UNKNOWN_WARNING: _ClassVar[Health.ServiceWarning]
        SERVICE_WARNING_REGULAR_MAINTENANCE_ALMOST_TIME_FOR_SERVICE: _ClassVar[Health.ServiceWarning]
        SERVICE_WARNING_ENGINE_HOURS_ALMOST_TIME_FOR_SERVICE: _ClassVar[Health.ServiceWarning]
        SERVICE_WARNING_DISTANCE_DRIVEN_ALMOST_TIME_FOR_SERVICE: _ClassVar[Health.ServiceWarning]
        SERVICE_WARNING_REGULAR_MAINTENANCE_TIME_FOR_SERVICE: _ClassVar[Health.ServiceWarning]
        SERVICE_WARNING_ENGINE_HOURS_TIME_FOR_SERVICE: _ClassVar[Health.ServiceWarning]
        SERVICE_WARNING_DISTANCE_DRIVEN_TIME_FOR_SERVICE: _ClassVar[Health.ServiceWarning]
        SERVICE_WARNING_REGULAR_MAINTENANCE_OVERDUE_FOR_SERVICE: _ClassVar[Health.ServiceWarning]
        SERVICE_WARNING_ENGINE_HOURS_OVERDUE_FOR_SERVICE: _ClassVar[Health.ServiceWarning]
        SERVICE_WARNING_DISTANCE_DRIVEN_OVERDUE_FOR_SERVICE: _ClassVar[Health.ServiceWarning]
    SERVICE_WARNING_UNSPECIFIED: Health.ServiceWarning
    SERVICE_WARNING_NO_WARNING: Health.ServiceWarning
    SERVICE_WARNING_UNKNOWN_WARNING: Health.ServiceWarning
    SERVICE_WARNING_REGULAR_MAINTENANCE_ALMOST_TIME_FOR_SERVICE: Health.ServiceWarning
    SERVICE_WARNING_ENGINE_HOURS_ALMOST_TIME_FOR_SERVICE: Health.ServiceWarning
    SERVICE_WARNING_DISTANCE_DRIVEN_ALMOST_TIME_FOR_SERVICE: Health.ServiceWarning
    SERVICE_WARNING_REGULAR_MAINTENANCE_TIME_FOR_SERVICE: Health.ServiceWarning
    SERVICE_WARNING_ENGINE_HOURS_TIME_FOR_SERVICE: Health.ServiceWarning
    SERVICE_WARNING_DISTANCE_DRIVEN_TIME_FOR_SERVICE: Health.ServiceWarning
    SERVICE_WARNING_REGULAR_MAINTENANCE_OVERDUE_FOR_SERVICE: Health.ServiceWarning
    SERVICE_WARNING_ENGINE_HOURS_OVERDUE_FOR_SERVICE: Health.ServiceWarning
    SERVICE_WARNING_DISTANCE_DRIVEN_OVERDUE_FOR_SERVICE: Health.ServiceWarning
    class BrakeFluidLevelWarning(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
        __slots__ = ()
        BRAKE_FLUID_LEVEL_WARNING_UNSPECIFIED: _ClassVar[Health.BrakeFluidLevelWarning]
        BRAKE_FLUID_LEVEL_WARNING_NO_WARNING: _ClassVar[Health.BrakeFluidLevelWarning]
        BRAKE_FLUID_LEVEL_WARNING_TOO_LOW: _ClassVar[Health.BrakeFluidLevelWarning]
    BRAKE_FLUID_LEVEL_WARNING_UNSPECIFIED: Health.BrakeFluidLevelWarning
    BRAKE_FLUID_LEVEL_WARNING_NO_WARNING: Health.BrakeFluidLevelWarning
    BRAKE_FLUID_LEVEL_WARNING_TOO_LOW: Health.BrakeFluidLevelWarning
    class EngineCoolantLevelWarning(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
        __slots__ = ()
        ENGINE_COOLANT_LEVEL_WARNING_UNSPECIFIED: _ClassVar[Health.EngineCoolantLevelWarning]
        ENGINE_COOLANT_LEVEL_WARNING_NO_WARNING: _ClassVar[Health.EngineCoolantLevelWarning]
        ENGINE_COOLANT_LEVEL_WARNING_TOO_LOW: _ClassVar[Health.EngineCoolantLevelWarning]
    ENGINE_COOLANT_LEVEL_WARNING_UNSPECIFIED: Health.EngineCoolantLevelWarning
    ENGINE_COOLANT_LEVEL_WARNING_NO_WARNING: Health.EngineCoolantLevelWarning
    ENGINE_COOLANT_LEVEL_WARNING_TOO_LOW: Health.EngineCoolantLevelWarning
    class OilLevelWarning(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
        __slots__ = ()
        OIL_LEVEL_WARNING_UNSPECIFIED: _ClassVar[Health.OilLevelWarning]
        OIL_LEVEL_WARNING_NO_WARNING: _ClassVar[Health.OilLevelWarning]
        OIL_LEVEL_WARNING_SERVICE_REQUIRED: _ClassVar[Health.OilLevelWarning]
        OIL_LEVEL_WARNING_TOO_LOW: _ClassVar[Health.OilLevelWarning]
        OIL_LEVEL_WARNING_TOO_HIGH: _ClassVar[Health.OilLevelWarning]
    OIL_LEVEL_WARNING_UNSPECIFIED: Health.OilLevelWarning
    OIL_LEVEL_WARNING_NO_WARNING: Health.OilLevelWarning
    OIL_LEVEL_WARNING_SERVICE_REQUIRED: Health.OilLevelWarning
    OIL_LEVEL_WARNING_TOO_LOW: Health.OilLevelWarning
    OIL_LEVEL_WARNING_TOO_HIGH: Health.OilLevelWarning
    class TyrePressureWarning(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
        __slots__ = ()
        TYRE_PRESSURE_WARNING_UNSPECIFIED: _ClassVar[Health.TyrePressureWarning]
        TYRE_PRESSURE_WARNING_NO_WARNING: _ClassVar[Health.TyrePressureWarning]
        TYRE_PRESSURE_WARNING_VERY_LOW_PRESSURE: _ClassVar[Health.TyrePressureWarning]
        TYRE_PRESSURE_WARNING_LOW_PRESSURE: _ClassVar[Health.TyrePressureWarning]
        TYRE_PRESSURE_WARNING_HIGH_PRESSURE: _ClassVar[Health.TyrePressureWarning]
    TYRE_PRESSURE_WARNING_UNSPECIFIED: Health.TyrePressureWarning
    TYRE_PRESSURE_WARNING_NO_WARNING: Health.TyrePressureWarning
    TYRE_PRESSURE_WARNING_VERY_LOW_PRESSURE: Health.TyrePressureWarning
    TYRE_PRESSURE_WARNING_LOW_PRESSURE: Health.TyrePressureWarning
    TYRE_PRESSURE_WARNING_HIGH_PRESSURE: Health.TyrePressureWarning
    class WasherFluidLevelWarning(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
        __slots__ = ()
        WASHER_FLUID_LEVEL_WARNING_UNSPECIFIED: _ClassVar[Health.WasherFluidLevelWarning]
        WASHER_FLUID_LEVEL_WARNING_NO_WARNING: _ClassVar[Health.WasherFluidLevelWarning]
        WASHER_FLUID_LEVEL_WARNING_TOO_LOW: _ClassVar[Health.WasherFluidLevelWarning]
    WASHER_FLUID_LEVEL_WARNING_UNSPECIFIED: Health.WasherFluidLevelWarning
    WASHER_FLUID_LEVEL_WARNING_NO_WARNING: Health.WasherFluidLevelWarning
    WASHER_FLUID_LEVEL_WARNING_TOO_LOW: Health.WasherFluidLevelWarning
    class ExteriorLightWarning(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
        __slots__ = ()
        EXTERIOR_LIGHT_WARNING_UNSPECIFIED: _ClassVar[Health.ExteriorLightWarning]
        EXTERIOR_LIGHT_WARNING_NO_WARNING: _ClassVar[Health.ExteriorLightWarning]
        EXTERIOR_LIGHT_WARNING_FAILURE: _ClassVar[Health.ExteriorLightWarning]
    EXTERIOR_LIGHT_WARNING_UNSPECIFIED: Health.ExteriorLightWarning
    EXTERIOR_LIGHT_WARNING_NO_WARNING: Health.ExteriorLightWarning
    EXTERIOR_LIGHT_WARNING_FAILURE: Health.ExteriorLightWarning
    class LowVoltageBatteryWarning(int, metaclass=_enum_type_wrapper.EnumTypeWrapper):
        __slots__ = ()
        LOW_VOLTAGE_BATTERY_WARNING_UNSPECIFIED: _ClassVar[Health.LowVoltageBatteryWarning]
        LOW_VOLTAGE_BATTERY_WARNING_NO_WARNING: _ClassVar[Health.LowVoltageBatteryWarning]
        LOW_VOLTAGE_BATTERY_WARNING_TOO_LOW: _ClassVar[Health.LowVoltageBatteryWarning]
    LOW_VOLTAGE_BATTERY_WARNING_UNSPECIFIED: Health.LowVoltageBatteryWarning
    LOW_VOLTAGE_BATTERY_WARNING_NO_WARNING: Health.LowVoltageBatteryWarning
    LOW_VOLTAGE_BATTERY_WARNING_TOO_LOW: Health.LowVoltageBatteryWarning
    TIMESTAMP_FIELD_NUMBER: _ClassVar[int]
    ENGINE_HOURS_TO_SERVICE_FIELD_NUMBER: _ClassVar[int]
    DAYS_TO_SERVICE_FIELD_NUMBER: _ClassVar[int]
    DISTANCE_TO_SERVICE_KM_FIELD_NUMBER: _ClassVar[int]
    SERVICE_WARNING_FIELD_NUMBER: _ClassVar[int]
    BRAKE_FLUID_LEVEL_WARNING_FIELD_NUMBER: _ClassVar[int]
    ENGINE_COOLANT_LEVEL_WARNING_FIELD_NUMBER: _ClassVar[int]
    OIL_LEVEL_WARNING_FIELD_NUMBER: _ClassVar[int]
    FRONT_LEFT_TYRE_PRESSURE_WARNING_FIELD_NUMBER: _ClassVar[int]
    FRONT_RIGHT_TYRE_PRESSURE_WARNING_FIELD_NUMBER: _ClassVar[int]
    REAR_LEFT_TYRE_PRESSURE_WARNING_FIELD_NUMBER: _ClassVar[int]
    REAR_RIGHT_TYRE_PRESSURE_WARNING_FIELD_NUMBER: _ClassVar[int]
    WASHER_FLUID_LEVEL_WARNING_FIELD_NUMBER: _ClassVar[int]
    BRAKE_LIGHT_LEFT_WARNING_FIELD_NUMBER: _ClassVar[int]
    BRAKE_LIGHT_CENTER_WARNING_FIELD_NUMBER: _ClassVar[int]
    BRAKE_LIGHT_RIGHT_WARNING_FIELD_NUMBER: _ClassVar[int]
    FOG_LIGHT_FRONT_WARNING_FIELD_NUMBER: _ClassVar[int]
    FOG_LIGHT_REAR_WARNING_FIELD_NUMBER: _ClassVar[int]
    POSITION_LIGHT_FRONT_LEFT_WARNING_FIELD_NUMBER: _ClassVar[int]
    POSITION_LIGHT_FRONT_RIGHT_WARNING_FIELD_NUMBER: _ClassVar[int]
    POSITION_LIGHT_REAR_LEFT_WARNING_FIELD_NUMBER: _ClassVar[int]
    POSITION_LIGHT_REAR_RIGHT_WARNING_FIELD_NUMBER: _ClassVar[int]
    HIGH_BEAM_LEFT_WARNING_FIELD_NUMBER: _ClassVar[int]
    HIGH_BEAM_RIGHT_WARNING_FIELD_NUMBER: _ClassVar[int]
    LOW_BEAM_LEFT_WARNING_FIELD_NUMBER: _ClassVar[int]
    LOW_BEAM_RIGHT_WARNING_FIELD_NUMBER: _ClassVar[int]
    DAYTIME_RUNNING_LIGHT_LEFT_WARNING_FIELD_NUMBER: _ClassVar[int]
    DAYTIME_RUNNING_LIGHT_RIGHT_WARNING_FIELD_NUMBER: _ClassVar[int]
    TURN_INDICATION_FRONT_LEFT_WARNING_FIELD_NUMBER: _ClassVar[int]
    TURN_INDICATION_FRONT_RIGHT_WARNING_FIELD_NUMBER: _ClassVar[int]
    TURN_INDICATION_REAR_LEFT_WARNING_FIELD_NUMBER: _ClassVar[int]
    TURN_INDICATION_REAR_RIGHT_WARNING_FIELD_NUMBER: _ClassVar[int]
    REGISTRATION_PLATE_LIGHT_WARNING_FIELD_NUMBER: _ClassVar[int]
    SIDE_MARK_LIGHTS_WARNING_FIELD_NUMBER: _ClassVar[int]
    HAZARD_LIGHTS_WARNING_FIELD_NUMBER: _ClassVar[int]
    REVERSE_LIGHTS_WARNING_FIELD_NUMBER: _ClassVar[int]
    LOW_VOLTAGE_BATTERY_WARNING_FIELD_NUMBER: _ClassVar[int]
    FRONT_LEFT_TYRE_PRESSURE_KPA_FIELD_NUMBER: _ClassVar[int]
    FRONT_RIGHT_TYRE_PRESSURE_KPA_FIELD_NUMBER: _ClassVar[int]
    REAR_LEFT_TYRE_PRESSURE_KPA_FIELD_NUMBER: _ClassVar[int]
    REAR_RIGHT_TYRE_PRESSURE_KPA_FIELD_NUMBER: _ClassVar[int]
    timestamp: _timestamp_pb2.Timestamp
    engine_hours_to_service: int
    days_to_service: int
    distance_to_service_km: int
    service_warning: Health.ServiceWarning
    brake_fluid_level_warning: Health.BrakeFluidLevelWarning
    engine_coolant_level_warning: Health.EngineCoolantLevelWarning
    oil_level_warning: Health.OilLevelWarning
    front_left_tyre_pressure_warning: Health.TyrePressureWarning
    front_right_tyre_pressure_warning: Health.TyrePressureWarning
    rear_left_tyre_pressure_warning: Health.TyrePressureWarning
    rear_right_tyre_pressure_warning: Health.TyrePressureWarning
    washer_fluid_level_warning: Health.WasherFluidLevelWarning
    brake_light_left_warning: Health.ExteriorLightWarning
    brake_light_center_warning: Health.ExteriorLightWarning
    brake_light_right_warning: Health.ExteriorLightWarning
    fog_light_front_warning: Health.ExteriorLightWarning
    fog_light_rear_warning: Health.ExteriorLightWarning
    position_light_front_left_warning: Health.ExteriorLightWarning
    position_light_front_right_warning: Health.ExteriorLightWarning
    position_light_rear_left_warning: Health.ExteriorLightWarning
    position_light_rear_right_warning: Health.ExteriorLightWarning
    high_beam_left_warning: Health.ExteriorLightWarning
    high_beam_right_warning: Health.ExteriorLightWarning
    low_beam_left_warning: Health.ExteriorLightWarning
    low_beam_right_warning: Health.ExteriorLightWarning
    daytime_running_light_left_warning: Health.ExteriorLightWarning
    daytime_running_light_right_warning: Health.ExteriorLightWarning
    turn_indication_front_left_warning: Health.ExteriorLightWarning
    turn_indication_front_right_warning: Health.ExteriorLightWarning
    turn_indication_rear_left_warning: Health.ExteriorLightWarning
    turn_indication_rear_right_warning: Health.ExteriorLightWarning
    registration_plate_light_warning: Health.ExteriorLightWarning
    side_mark_lights_warning: Health.ExteriorLightWarning
    hazard_lights_warning: Health.ExteriorLightWarning
    reverse_lights_warning: Health.ExteriorLightWarning
    low_voltage_battery_warning: Health.LowVoltageBatteryWarning
    front_left_tyre_pressure_kpa: float
    front_right_tyre_pressure_kpa: float
    rear_left_tyre_pressure_kpa: float
    rear_right_tyre_pressure_kpa: float
    def __init__(self, timestamp: _Optional[_Union[_timestamp_pb2.Timestamp, _Mapping]] = ..., engine_hours_to_service: _Optional[int] = ..., days_to_service: _Optional[int] = ..., distance_to_service_km: _Optional[int] = ..., service_warning: _Optional[_Union[Health.ServiceWarning, str]] = ..., brake_fluid_level_warning: _Optional[_Union[Health.BrakeFluidLevelWarning, str]] = ..., engine_coolant_level_warning: _Optional[_Union[Health.EngineCoolantLevelWarning, str]] = ..., oil_level_warning: _Optional[_Union[Health.OilLevelWarning, str]] = ..., front_left_tyre_pressure_warning: _Optional[_Union[Health.TyrePressureWarning, str]] = ..., front_right_tyre_pressure_warning: _Optional[_Union[Health.TyrePressureWarning, str]] = ..., rear_left_tyre_pressure_warning: _Optional[_Union[Health.TyrePressureWarning, str]] = ..., rear_right_tyre_pressure_warning: _Optional[_Union[Health.TyrePressureWarning, str]] = ..., washer_fluid_level_warning: _Optional[_Union[Health.WasherFluidLevelWarning, str]] = ..., brake_light_left_warning: _Optional[_Union[Health.ExteriorLightWarning, str]] = ..., brake_light_center_warning: _Optional[_Union[Health.ExteriorLightWarning, str]] = ..., brake_light_right_warning: _Optional[_Union[Health.ExteriorLightWarning, str]] = ..., fog_light_front_warning: _Optional[_Union[Health.ExteriorLightWarning, str]] = ..., fog_light_rear_warning: _Optional[_Union[Health.ExteriorLightWarning, str]] = ..., position_light_front_left_warning: _Optional[_Union[Health.ExteriorLightWarning, str]] = ..., position_light_front_right_warning: _Optional[_Union[Health.ExteriorLightWarning, str]] = ..., position_light_rear_left_warning: _Optional[_Union[Health.ExteriorLightWarning, str]] = ..., position_light_rear_right_warning: _Optional[_Union[Health.ExteriorLightWarning, str]] = ..., high_beam_left_warning: _Optional[_Union[Health.ExteriorLightWarning, str]] = ..., high_beam_right_warning: _Optional[_Union[Health.ExteriorLightWarning, str]] = ..., low_beam_left_warning: _Optional[_Union[Health.ExteriorLightWarning, str]] = ..., low_beam_right_warning: _Optional[_Union[Health.ExteriorLightWarning, str]] = ..., daytime_running_light_left_warning: _Optional[_Union[Health.ExteriorLightWarning, str]] = ..., daytime_running_light_right_warning: _Optional[_Union[Health.ExteriorLightWarning, str]] = ..., turn_indication_front_left_warning: _Optional[_Union[Health.ExteriorLightWarning, str]] = ..., turn_indication_front_right_warning: _Optional[_Union[Health.ExteriorLightWarning, str]] = ..., turn_indication_rear_left_warning: _Optional[_Union[Health.ExteriorLightWarning, str]] = ..., turn_indication_rear_right_warning: _Optional[_Union[Health.ExteriorLightWarning, str]] = ..., registration_plate_light_warning: _Optional[_Union[Health.ExteriorLightWarning, str]] = ..., side_mark_lights_warning: _Optional[_Union[Health.ExteriorLightWarning, str]] = ..., hazard_lights_warning: _Optional[_Union[Health.ExteriorLightWarning, str]] = ..., reverse_lights_warning: _Optional[_Union[Health.ExteriorLightWarning, str]] = ..., low_voltage_battery_warning: _Optional[_Union[Health.LowVoltageBatteryWarning, str]] = ..., front_left_tyre_pressure_kpa: _Optional[float] = ..., front_right_tyre_pressure_kpa: _Optional[float] = ..., rear_left_tyre_pressure_kpa: _Optional[float] = ..., rear_right_tyre_pressure_kpa: _Optional[float] = ...) -> None: ...

class GetHealthRequest(_message.Message):
    __slots__ = ("id", "vin")
    ID_FIELD_NUMBER: _ClassVar[int]
    VIN_FIELD_NUMBER: _ClassVar[int]
    id: str
    vin: str
    def __init__(self, id: _Optional[str] = ..., vin: _Optional[str] = ...) -> None: ...

class GetHealthResponse(_message.Message):
    __slots__ = ("id", "vin", "health")
    ID_FIELD_NUMBER: _ClassVar[int]
    VIN_FIELD_NUMBER: _ClassVar[int]
    HEALTH_FIELD_NUMBER: _ClassVar[int]
    id: str
    vin: str
    health: Health
    def __init__(self, id: _Optional[str] = ..., vin: _Optional[str] = ..., health: _Optional[_Union[Health, _Mapping]] = ...) -> None: ...
