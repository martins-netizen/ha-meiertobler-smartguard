"""Constants and verified datapoint definitions for SmartGuard."""

from __future__ import annotations

from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Literal

DOMAIN = "meiertobler_smartguard"
CONF_HOST = "host"
CONF_READ_ONLY = "read_only"
CONF_HEATING_CIRCUIT = "heating_circuit"
MANUFACTURER = "Meier Tobler"
MODEL = "SmartGuard 2.0"
EXPECTED_DEVICE_TYPE = "1001"
DEFAULT_UPDATE_INTERVAL_SECONDS = 60
DEFAULT_REQUEST_TIMEOUT_SECONDS = 10

# UTC serialization limits, not a claim about the gateway's supported date range.
# The meaning of epoch zero/unset dates has not been verified.
MAX_TIMESTAMP_SECONDS = 253402300799
HOLIDAY_TIMESTAMP_KEYS = ("hk60_holiday_start", "hk60_holiday_end")

DataPointKind = Literal[
    "temperature",
    "temperature_delta",
    "duration",
    "enum",
    "counter",
    "boolean",
    "timestamp",
    "integer",
]


class HeatingCircuit(StrEnum):
    """Heating and cooling circuit slots on the SmartGuard controller."""

    HK50 = "hk50"
    HK60 = "hk60"
    HK70 = "hk70"


HEATING_CIRCUIT_PATHS: dict[HeatingCircuit, tuple[int, int]] = {
    HeatingCircuit.HK50: (1, 1),
    HeatingCircuit.HK60: (1, 2),
    HeatingCircuit.HK70: (1, 3),
}


@dataclass(frozen=True, slots=True)
class SmartGuardDataPoint:
    """Describe one verified SmartGuard datapoint."""

    key: str
    datapoint_id: int
    kind: DataPointKind
    subsystem_path: tuple[int, int] | None = None
    minimum: float | None = None
    maximum: float | None = None

    def path(self, serial_number: str) -> str:
        """Return the API path for this datapoint."""
        base = f"/api/v1/{EXPECTED_DEVICE_TYPE}/{serial_number}"
        if self.subsystem_path is not None:
            group, unit = self.subsystem_path
            base = f"{base}/{group}/{unit}"
        return f"{base}/datapoints/{self.datapoint_id}"


HK60_MODE_SELECT_KEY = "hk60_selected_mode_select"
HK60_SELECTED_MODE_DATA_POINT = SmartGuardDataPoint(
    "hk60_selected_mode",
    5004,
    "enum",
    (1, 2),
)

GLOBAL_DATA_POINTS: tuple[SmartGuardDataPoint, ...] = (
    SmartGuardDataPoint("source_inlet_temperature", 101001, "temperature"),
    SmartGuardDataPoint("condenser_inlet_temperature", 101008, "temperature"),
    SmartGuardDataPoint("condenser_outlet_temperature", 101009, "temperature"),
)
_HK60_DATA_POINTS: tuple[SmartGuardDataPoint, ...] = (
    SmartGuardDataPoint("hk60_flow_temperature", 1001, "temperature", (1, 2)),
    SmartGuardDataPoint("hk60_operating_status", 5003, "enum", (1, 2)),
    HK60_SELECTED_MODE_DATA_POINT,
    SmartGuardDataPoint("hk60_effective_mode", 5005, "enum", (1, 2)),
    SmartGuardDataPoint("hk60_season_status", 5009, "enum", (1, 2)),
)
# The manufacturer documents the same basic datapoints for all three slots.
CIRCUIT_DATA_POINTS: dict[HeatingCircuit, tuple[SmartGuardDataPoint, ...]] = {
    circuit: (
        _HK60_DATA_POINTS
        if circuit == HeatingCircuit.HK60
        else tuple(
            replace(
                point,
                key=f"{circuit.value}_{point.key.removeprefix('hk60_')}",
                subsystem_path=subsystem_path,
            )
            for point in _HK60_DATA_POINTS
        )
    )
    for circuit, subsystem_path in HEATING_CIRCUIT_PATHS.items()
}
DATA_POINTS = (*GLOBAL_DATA_POINTS, *_HK60_DATA_POINTS)

# Manufacturer: SmartGuard, Netzwerk und Datenzugangspunkte, pages 9, 18-20.
# These modules are optional and must report enabled=true before polling.
OPTIONAL_DATA_POINTS: tuple[SmartGuardDataPoint, ...] = (
    SmartGuardDataPoint("buffer_temperature", 1001, "temperature", (2, 1), -50, 125),
    SmartGuardDataPoint("buffer_heater_status", 3191, "boolean", (2, 1)),
    SmartGuardDataPoint("buffer_heater_manual", 3106, "boolean", (2, 1)),
    SmartGuardDataPoint(
        "buffer_heater_operating_hours", 3192, "counter", (2, 1), 0, 2**31 - 1
    ),
    SmartGuardDataPoint("dhw_temperature", 1001, "temperature", (3, 1), -50, 125),
    SmartGuardDataPoint("dhw_heater_status", 4191, "boolean", (3, 1)),
    SmartGuardDataPoint(
        "dhw_heater_operating_hours", 4192, "counter", (3, 1), 0, 2**31 - 1
    ),
    SmartGuardDataPoint("hk60_room_target_heating", 5201, "temperature", (1, 2), 5, 30),
    SmartGuardDataPoint("hk60_room_target_cooling", 5202, "temperature", (1, 2), 5, 30),
    SmartGuardDataPoint(
        "controller_outdoor_temperature", 1115, "temperature", None, -50, 125
    ),
    SmartGuardDataPoint("controller_smart_grid_status", 2703, "enum", None, 0, 4),
    SmartGuardDataPoint("controller_heat_pump_profile", 1101, "integer", minimum=0),
    SmartGuardDataPoint("controller_generator_fault", 1004, "boolean"),
    SmartGuardDataPoint("controller_priority1_fault", 1005, "boolean"),
    SmartGuardDataPoint("controller_priority2_fault", 1006, "boolean"),
    SmartGuardDataPoint("buffer_heating_request", 1004, "boolean", (2, 1)),
    # HK60 UI bindings, confirmed by read-only API checks. The broad temperature
    # bounds are plausibility guards; threshold/damping bounds match UI inputs.
    SmartGuardDataPoint(
        "hk60_flow_target_temperature", 52204, "temperature", (1, 2), -50, 125
    ),
    SmartGuardDataPoint(
        "hk60_design_outdoor_temperature", 5221, "temperature", (1, 2), -60, 60
    ),
    SmartGuardDataPoint(
        "hk60_heating_on_temperature", 5271, "temperature", (1, 2), 5, 30
    ),
    SmartGuardDataPoint(
        "hk60_heating_off_temperature", 5272, "temperature", (1, 2), 5, 30
    ),
    SmartGuardDataPoint("hk60_heating_on_damping", 5273, "duration", (1, 2), 1, 48),
    SmartGuardDataPoint("hk60_heating_off_damping", 5274, "duration", (1, 2), 1, 48),
    SmartGuardDataPoint(
        "hk60_cooling_on_temperature", 5276, "temperature", (1, 2), 5, 30
    ),
    SmartGuardDataPoint(
        "hk60_cooling_off_temperature", 5277, "temperature", (1, 2), 5, 30
    ),
    SmartGuardDataPoint("hk60_cooling_on_damping", 5278, "duration", (1, 2), 1, 48),
    SmartGuardDataPoint("hk60_cooling_off_damping", 5279, "duration", (1, 2), 1, 48),
    # Manufacturer p. 20; all four were independently verified through GETs.
    SmartGuardDataPoint(
        "hk60_heating_temperature_boost", 5071, "temperature_delta", (1, 2), 0, 16
    ),
    SmartGuardDataPoint(
        "hk60_design_flow_temperature", 5222, "temperature", (1, 2), 10, 80
    ),
    SmartGuardDataPoint(
        "hk60_minimum_flow_normal", 5223, "temperature", (1, 2), 20, 90
    ),
    SmartGuardDataPoint(
        "hk60_minimum_flow_reduced", 5225, "temperature", (1, 2), 15, 90
    ),
    SmartGuardDataPoint(
        "hk60_maximum_flow_heating", 5224, "temperature", (1, 2), 20, 90
    ),
    SmartGuardDataPoint(
        "hk60_silent_cooling_flow_temperature", 5252, "temperature", (1, 2), 15, 25
    ),
    SmartGuardDataPoint(
        "hk60_dynamic_cooling_flow_at_25", 5256, "temperature", (1, 2), 5, 25
    ),
    SmartGuardDataPoint(
        "hk60_dynamic_cooling_flow_at_30", 5257, "temperature", (1, 2), 5, 25
    ),
    SmartGuardDataPoint(
        "hk60_dynamic_cooling_minimum_flow", 5258, "temperature", (1, 2), 5, 25
    ),
    # UI date conversion and two read-only checks confirm integer Unix seconds.
    SmartGuardDataPoint(
        "hk60_holiday_start", 5226, "timestamp", (1, 2), 1, MAX_TIMESTAMP_SECONDS
    ),
    SmartGuardDataPoint(
        "hk60_holiday_end", 5227, "timestamp", (1, 2), 1, MAX_TIMESTAMP_SECONDS
    ),
)

# Labels are metadata from /config, never numeric datapoints or identifiers.
MODULE_LABEL_KEYS: dict[tuple[int, int] | None, str] = {
    None: "controller_label",
    (1, 1): "hk50_label",
    (1, 2): "hk60_label",
    (1, 3): "hk70_label",
    (2, 1): "buffer_label",
    (3, 1): "dhw_label",
}
MODULE_LABEL_DEFAULT_NAMES: dict[str, tuple[str, str]] = {
    "controller_label": ("", ""),
    "hk50_label": ("HK50", "HK50"),
    "hk60_label": ("HK60", "HK60"),
    "hk70_label": ("HK70", "HK70"),
    "buffer_label": ("Heating buffer", "Heizpuffer"),
    "dhw_label": ("Hot water", "Warmwasser"),
}
CIRCUIT_MODULE_NAMES: dict[str, str] = {
    "hk50_label": "HK50",
    "hk60_label": "HK60",
    "hk70_label": "HK70",
}
ENTITY_MODULE_LABEL_KEYS: dict[str, str] = {
    point.key: MODULE_LABEL_KEYS[point.subsystem_path]
    for points in (
        GLOBAL_DATA_POINTS,
        *CIRCUIT_DATA_POINTS.values(),
        OPTIONAL_DATA_POINTS,
    )
    for point in points
}
ENTITY_MODULE_LABEL_KEYS.update(
    {key: key for key in MODULE_LABEL_KEYS.values()}
)
ENTITY_MODULE_LABEL_KEYS[HK60_MODE_SELECT_KEY] = "hk60_label"
LABEL_MODULE_IDS: dict[str, str] = {
    key: "controller" if path is None else f"{path[0]}/{path[1]}"
    for path, key in MODULE_LABEL_KEYS.items()
}

_CIRCUIT_ENUM_STATES: dict[str, dict[int, str]] = {
    "operating_status": {
        0: "standby",
        1: "heating",
        2: "cooling",
    },
    "selected_mode": {
        0: "auto",
        1: "normal",
        2: "reduced",
        3: "frost_protection",
        4: "heating",
        5: "cooling",
    },
    "effective_mode": {
        0: "normal",
        1: "reduced",
        2: "away",
        3: "frost_protection",
    },
    "season_status": {
        0: "transition",
        1: "heating_season",
        2: "cooling_season",
    },
}
ENUM_STATES: dict[str, dict[int, str]] = {
    **{
        f"{circuit.value}_{suffix}": states
        for circuit in HeatingCircuit
        for suffix, states in _CIRCUIT_ENUM_STATES.items()
    },
    "controller_smart_grid_status": {
        0: "none",
        1: "normal",
        2: "push",
        3: "eco",
        4: "forced",
    },
}

HK60_SELECTED_MODE_TO_VALUE: dict[str, int] = {
    option: value
    for value, option in ENUM_STATES[HK60_SELECTED_MODE_DATA_POINT.key].items()
}
HK60_SELECTED_MODE_OPTIONS: tuple[str, ...] = tuple(HK60_SELECTED_MODE_TO_VALUE)
