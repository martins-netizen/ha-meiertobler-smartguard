"""Tests for optional measurements and independent failure handling."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from custom_components.meiertobler_smartguard.api import (
    SmartGuardApiClient,
    SmartGuardInvalidResponseError,
)
from custom_components.meiertobler_smartguard.const import (
    DATA_POINTS,
    DOMAIN,
    MODULE_LABEL_KEYS,
    OPTIONAL_DATA_POINTS,
)
from tests.ha_helpers import MockConfigEntry

from .conftest import TEST_GLOBAL_DEVICE_ID, TEST_SNAPSHOT
from .test_api import FakeResponse, FakeSession

EXTRA_VALUES = {
    "buffer_temperature": 28.25,
    "buffer_heater_status": False,
    "buffer_heater_operating_hours": 0,
    "dhw_temperature": 48.5,
    "dhw_heater_status": True,
    "dhw_heater_operating_hours": 12,
    "hk60_room_target_heating": 20.5,
    "hk60_room_target_cooling": 25.5,
    "controller_outdoor_temperature": 7.25,
    "controller_smart_grid_status": 0,
    "controller_generator_fault": False,
    "controller_priority1_fault": True,
    "controller_priority2_fault": False,
    "buffer_heating_request": False,
    "buffer_heater_manual": True,
    "controller_heat_pump_profile": 1020,
    "hk60_maximum_flow_heating": 46.5,
    "hk60_silent_cooling_flow_temperature": 19.5,
    "hk60_dynamic_cooling_flow_at_25": 18.0,
    "hk60_dynamic_cooling_flow_at_30": 17.0,
    "hk60_dynamic_cooling_minimum_flow": 16.0,
    "hk60_flow_target_temperature": 34.75,
    "hk60_design_outdoor_temperature": -12.0,
    "hk60_heating_on_temperature": 16.0,
    "hk60_heating_off_temperature": 21.0,
    "hk60_heating_on_damping": 4.0,
    "hk60_heating_off_damping": 12.0,
    "hk60_cooling_on_temperature": 26.0,
    "hk60_cooling_off_temperature": 22.0,
    "hk60_cooling_on_damping": 9.0,
    "hk60_cooling_off_damping": 3.0,
    "hk60_heating_temperature_boost": 0.0,
    "hk60_design_flow_temperature": 39.0,
    "hk60_minimum_flow_normal": 23.0,
    "hk60_minimum_flow_reduced": 17.0,
    "hk60_holiday_start": 1893499200,  # Synthetic 2030 fixture; not a real absence.
    "hk60_holiday_end": 1893585600,
}

HK60_TEMPERATURE_SETTINGS = (
    "hk60_maximum_flow_heating",
    "hk60_silent_cooling_flow_temperature",
    "hk60_dynamic_cooling_flow_at_25",
    "hk60_dynamic_cooling_flow_at_30",
    "hk60_dynamic_cooling_minimum_flow",
)


def _core_responses() -> list[FakeResponse]:
    return [
        FakeResponse(200, {"value": TEST_SNAPSHOT[point.key]}) for point in DATA_POINTS
    ]


def _buffer_responses(*, missing_temperature: bool = False) -> list[FakeResponse]:
    """Build one enabled buffer module response without depending on point order."""
    return [
        FakeResponse(200, {"enabled": True}),
        *(
            FakeResponse(503, None)
            if missing_temperature and point.key == "buffer_temperature"
            else FakeResponse(200, {"value": EXTRA_VALUES[point.key]})
            for point in OPTIONAL_DATA_POINTS
            if point.subsystem_path == (2, 1)
        ),
    ]


async def test_enabled_optional_modules_use_documented_read_only_paths() -> None:
    """Optional values retain their exact types and never invoke a write."""
    responses = _core_responses()
    for subsystem in ((2, 1), (3, 1), (1, 2), None, (1, 1), (1, 3)):
        responses.append(FakeResponse(200, {"enabled": True, "label": "Private label"}))
        responses.extend(
            FakeResponse(200, {"value": EXTRA_VALUES[point.key]})
            for point in OPTIONAL_DATA_POINTS
            if point.subsystem_path == subsystem
        )
    session = FakeSession(responses)
    client = SmartGuardApiClient("192.0.2.10", session)

    snapshot = await client.async_read_all("654321")

    assert snapshot == {**TEST_SNAPSHOT, **EXTRA_VALUES, **{key: "Private label" for key in MODULE_LABEL_KEYS.values()}}
    assert snapshot["buffer_heater_status"] is False
    assert snapshot["buffer_heater_manual"] is True
    assert type(snapshot["controller_heat_pump_profile"]) is int
    assert type(snapshot["buffer_heater_operating_hours"]) is int
    assert all(method == "GET" for method, _, _ in session.calls)
    assert {url.split("/654321/", 1)[1] for url in session.urls[8:]} == {
        "2/1/config",
        "2/1/datapoints/1001",
        "2/1/datapoints/3191",
        "2/1/datapoints/3192",
        "2/1/datapoints/1004",
        "2/1/datapoints/3106",
        "3/1/config",
        "3/1/datapoints/1001",
        "3/1/datapoints/4191",
        "3/1/datapoints/4192",
        "1/1/config",
        "1/3/config",
        "1/2/config",
        "1/2/datapoints/5201",
        "1/2/datapoints/5202",
        "1/2/datapoints/52204",
        "1/2/datapoints/5221",
        "1/2/datapoints/5271",
        "1/2/datapoints/5272",
        "1/2/datapoints/5273",
        "1/2/datapoints/5274",
        "1/2/datapoints/5276",
        "1/2/datapoints/5277",
        "1/2/datapoints/5278",
        "1/2/datapoints/5279",
        "1/2/datapoints/5071",
        "1/2/datapoints/5222",
        "1/2/datapoints/5223",
        "1/2/datapoints/5224",
        "1/2/datapoints/5225",
        "1/2/datapoints/5226",
        "1/2/datapoints/5227",
        "1/2/datapoints/5252",
        "1/2/datapoints/5256",
        "1/2/datapoints/5257",
        "1/2/datapoints/5258",
        "config",
        "datapoints/1115",
        "datapoints/1101",
        "datapoints/2703",
        "datapoints/1004",
        "datapoints/1005",
        "datapoints/1006",
    }


@pytest.mark.parametrize(
    "config", [{"enabled": False}, {}, {"enabled": "true"}, {"enabled": 1}]
)
async def test_disabled_or_unconfirmed_modules_are_not_polled(
    config: dict[str, object],
) -> None:
    """Only the actual boolean true can enable optional module reads."""
    session = FakeSession(
        _core_responses() + [FakeResponse(200, config) for _ in range(6)]
    )
    client = SmartGuardApiClient("192.0.2.10", session)

    assert await client.async_read_all("654321") == TEST_SNAPSHOT
    assert len(session.urls) == 14


async def test_missing_and_transient_optional_modules_retry_on_next_update() -> None:
    """A 404 or timeout never breaks core values or permanently hides a module."""
    session = FakeSession(
        _core_responses()
        + [FakeResponse(404, None), TimeoutError()]
        + [FakeResponse(200, {"enabled": False}) for _ in range(4)]
        + _core_responses()
        + _buffer_responses()
        + [FakeResponse(200, {"enabled": False}) for _ in range(5)]
    )
    client = SmartGuardApiClient("192.0.2.10", session)

    assert await client.async_read_all("654321") == TEST_SNAPSHOT
    updated = await client.async_read_all("654321")
    assert updated["buffer_temperature"] == EXTRA_VALUES["buffer_temperature"]
    assert updated["buffer_heater_status"] is False
    assert updated["buffer_heater_manual"] is True
    assert updated["buffer_heater_operating_hours"] == 0


async def test_one_missing_optional_value_does_not_hide_other_readings() -> None:
    """An unavailable temperature is omitted while status and hours stay valid."""
    session = FakeSession(
        [
            *_core_responses(),
            *_buffer_responses(missing_temperature=True),
            *[FakeResponse(200, {"enabled": False}) for _ in range(5)],
        ]
    )
    snapshot = await SmartGuardApiClient("192.0.2.10", session).async_read_all("654321")

    assert "buffer_temperature" not in snapshot
    assert snapshot == {
        **TEST_SNAPSHOT,
        "buffer_heater_status": False,
        "buffer_heater_operating_hours": 0,
        "buffer_heating_request": False,
        "buffer_heater_manual": True,
    }


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("buffer_temperature", -273.15),
        ("buffer_temperature", -50.1),
        ("dhw_temperature", 125.1),
        ("dhw_temperature", True),
        ("dhw_temperature", "25"),
        ("dhw_temperature", float("nan")),
        ("dhw_temperature", float("inf")),
        ("dhw_temperature", 10**400),
        ("buffer_heater_status", 0),
        ("buffer_heater_status", 1),
        ("dhw_heater_status", "false"),
        ("buffer_heater_operating_hours", -1),
        ("buffer_heater_operating_hours", 0.5),
        ("dhw_heater_operating_hours", False),
        ("dhw_heater_operating_hours", 2**31),
        ("hk60_maximum_flow_heating", 90.1),
        ("hk60_silent_cooling_flow_temperature", 14.9),
        ("hk60_dynamic_cooling_flow_at_25", 25.1),
        ("hk60_dynamic_cooling_flow_at_30", float("nan")),
        ("hk60_dynamic_cooling_minimum_flow", "10"),
        ("controller_heat_pump_profile", 1020.0),
        ("controller_heat_pump_profile", "1020"),
        ("controller_heat_pump_profile", True),
        ("buffer_heater_manual", 1),
    ],
)
async def test_invalid_optional_values_are_rejected(key: str, value: object) -> None:
    """Reject sentinel temperatures, coercions and invalid counter values."""
    point = next(point for point in OPTIONAL_DATA_POINTS if point.key == key)
    session = FakeSession([FakeResponse(200, {"value": value})])
    client = SmartGuardApiClient("192.0.2.10", session)

    with pytest.raises(SmartGuardInvalidResponseError):
        await client.async_read_datapoint("654321", point)


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("buffer_temperature", -50),
        ("dhw_temperature", 125),
        ("buffer_heater_operating_hours", 0),
        ("dhw_heater_operating_hours", 2**31 - 1),
        ("buffer_heater_status", False),
        ("buffer_heater_manual", False),
        ("hk60_maximum_flow_heating", 90),
        ("hk60_silent_cooling_flow_temperature", 15),
        ("hk60_dynamic_cooling_flow_at_25", 25),
        ("hk60_dynamic_cooling_flow_at_30", 5),
        ("hk60_dynamic_cooling_minimum_flow", 5),
    ],
)
async def test_documented_boundary_values_remain_valid(key: str, value: object) -> None:
    """Off and zero are valid data, including documented numeric boundaries."""
    point = next(point for point in OPTIONAL_DATA_POINTS if point.key == key)
    session = FakeSession([FakeResponse(200, {"value": value})])
    assert (
        await SmartGuardApiClient("192.0.2.10", session).async_read_datapoint(
            "654321", point
        )
        == value
    )


async def test_optional_entities_appear_recover_and_unload(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_api: dict[str, AsyncMock],
) -> None:
    """Late discovery, valid off/zero, unavailability and recovery work in HA."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    coordinator = config_entry.runtime_data.coordinator

    def entity_id(key: str) -> str | None:
        point = next(point for point in OPTIONAL_DATA_POINTS if point.key == key)
        platform = "binary_sensor" if point.kind == "boolean" else "sensor"
        return registry.async_get_entity_id(
            platform, DOMAIN, f"{TEST_GLOBAL_DEVICE_ID}_{key}"
        )

    assert all(entity_id(key) is None for key in EXTRA_VALUES)
    coordinator.async_set_updated_data({**TEST_SNAPSHOT, **EXTRA_VALUES})
    await hass.async_block_till_done()
    ids = {key: entity_id(key) for key in EXTRA_VALUES}
    assert all(ids.values())
    for key in ("buffer_heater_operating_hours", "dhw_heater_operating_hours"):
        assert registry.async_get(ids[key]).disabled_by is er.RegistryEntryDisabler.INTEGRATION
        registry.async_update_entity(ids[key], disabled_by=None)
    mock_api["read_all"].return_value = {**TEST_SNAPSHOT, **EXTRA_VALUES}
    assert await hass.config_entries.async_reload(config_entry.entry_id)
    await hass.async_block_till_done()
    coordinator = config_entry.runtime_data.coordinator
    assert hass.states.get(ids["buffer_heater_status"]).state == "off"
    assert hass.states.get(ids["dhw_heater_status"]).state == "on"
    assert hass.states.get(ids["buffer_heater_manual"]).state == "on"
    assert registry.async_get(ids["buffer_heater_manual"]).entity_category.value == "diagnostic"
    profile = hass.states.get(ids["controller_heat_pump_profile"])
    assert profile.state == str(EXTRA_VALUES["controller_heat_pump_profile"])
    assert "unit_of_measurement" not in profile.attributes
    assert "state_class" not in profile.attributes
    assert registry.async_get(ids["controller_heat_pump_profile"]).entity_category.value == "diagnostic"
    for key in HK60_TEMPERATURE_SETTINGS:
        state = hass.states.get(ids[key])
        assert float(state.state) == EXTRA_VALUES[key]
        assert state.attributes["device_class"] == "temperature"
        assert state.attributes["unit_of_measurement"] == "°C"
        assert "state_class" not in state.attributes
        assert registry.async_get(ids[key]).entity_category.value == "diagnostic"
    hours = hass.states.get(ids["buffer_heater_operating_hours"])
    assert hours.state == "0"
    assert hours.attributes["unit_of_measurement"] == "h"
    assert hours.attributes["state_class"] == "total_increasing"
    assert (
        hass.states.get(ids["dhw_temperature"]).attributes["unit_of_measurement"]
        == "°C"
    )

    coordinator.async_set_updated_data(TEST_SNAPSHOT.copy())
    await hass.async_block_till_done()
    assert all(hass.states.get(eid).state == "unavailable" for eid in ids.values())
    coordinator.async_set_updated_data({**TEST_SNAPSHOT, **EXTRA_VALUES})
    await hass.async_block_till_done()
    assert hass.states.get(ids["buffer_heater_status"]).state == "off"
    assert (
        sum(
            entity.config_entry_id == config_entry.entry_id
            for entity in registry.entities.values()
        )
        == 46
    )
    mock_api["set_mode"].assert_not_awaited()

    assert await hass.config_entries.async_unload(config_entry.entry_id)
    await hass.async_block_till_done()
    assert all(
        (state := hass.states.get(eid)) is None or state.state == "unavailable"
        for eid in ids.values()
    )
    coordinator.async_set_updated_data({**TEST_SNAPSHOT, **EXTRA_VALUES})
    await hass.async_block_till_done()
    assert all(
        (state := hass.states.get(eid)) is None or state.state == "unavailable"
        for eid in ids.values()
    )
