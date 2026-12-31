"""Tests for SmartGuard config-entry setup and unloading."""

from __future__ import annotations

from unittest.mock import ANY, AsyncMock, MagicMock, patch

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import ATTR_CONFIG_ENTRY_ID
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryError, ConfigEntryNotReady
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from custom_components.meiertobler_smartguard import (
    _async_update_listener,
    async_setup_entry,
    async_unload_entry,
)
from custom_components.meiertobler_smartguard.api import (
    SmartGuardConnectionError,
    SmartGuardVersions,
)
from custom_components.meiertobler_smartguard.const import (
    CONF_HEATING_CIRCUIT,
    CONF_HOST,
    DOMAIN,
    HeatingCircuit,
)
from tests.ha_helpers import MockConfigEntry

from .conftest import (
    TEST_GLOBAL_DEVICE_ID,
    TEST_HOST,
    TEST_IDENTITY,
    TEST_SNAPSHOT,
    TEST_VERSIONS,
)


async def test_setup_entry_through_home_assistant(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_api: dict[str, AsyncMock],
) -> None:
    """Home Assistant loads all nine entities from one mocked gateway snapshot."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert config_entry.state is ConfigEntryState.LOADED
    registry = er.async_get(hass)
    entry_entities = [
        entity
        for entity in registry.entities.values()
        if entity.config_entry_id == config_entry.entry_id
    ]
    assert len(entry_entities) == 9

    temperature_id = registry.async_get_entity_id(
        "sensor",
        config_entry.domain,
        f"{TEST_GLOBAL_DEVICE_ID}_source_inlet_temperature",
    )
    select_id = registry.async_get_entity_id(
        "select",
        config_entry.domain,
        f"{TEST_GLOBAL_DEVICE_ID}_hk60_selected_mode_select",
    )
    assert temperature_id is not None
    assert select_id is not None
    assert hass.states.get(temperature_id).state == "12.5"
    assert hass.states.get(select_id).state == "auto"
    mock_api["get_identity"].assert_awaited_once()
    mock_api["read_all"].assert_awaited_once_with(
        TEST_IDENTITY.serial_number, HeatingCircuit.HK60, before_hk60_mode=ANY
    )
    (device,) = dr.async_entries_for_config_entry(dr.async_get(hass), config_entry.entry_id)
    assert (DOMAIN, TEST_GLOBAL_DEVICE_ID) in device.identifiers
    assert device.hw_version == TEST_VERSIONS.hardware
    assert device.sw_version == TEST_VERSIONS.firmware
    assert device.serial_number == TEST_IDENTITY.serial_number

    await config_entry.runtime_data.coordinator.async_refresh()
    mock_api["get_versions"].assert_awaited_once_with()

    assert await hass.config_entries.async_unload(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.NOT_LOADED


async def test_parameters_without_hardware_or_firmware_do_not_block_setup(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_api: dict[str, AsyncMock],
) -> None:
    """Registry versions stay unset if only the parameter version was returned."""
    mock_api["get_versions"].return_value = SmartGuardVersions(parameters="4.2.0")
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    (device,) = dr.async_entries_for_config_entry(dr.async_get(hass), config_entry.entry_id)
    assert device.hw_version is None
    assert device.sw_version is None
    assert config_entry.runtime_data.versions.parameters == "4.2.0"


@pytest.mark.parametrize("circuit", [HeatingCircuit.HK50, HeatingCircuit.HK70])
async def test_alternate_circuit_exposes_only_selected_readings(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_api: dict[str, AsyncMock],
    circuit: HeatingCircuit,
) -> None:
    """Alternate circuits load their own sensors and offer no HK60 controls."""
    hass.config_entries.async_update_entry(
        config_entry, data={CONF_HOST: TEST_HOST, CONF_HEATING_CIRCUIT: circuit.value}
    )
    mock_api["read_all"].return_value = {
        key.replace("hk60_", f"{circuit.value}_"): value
        for key, value in TEST_SNAPSHOT.items()
    }
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    records = er.async_entries_for_config_entry(er.async_get(hass), config_entry.entry_id)
    assert len(records) == 8
    assert all(record.domain == "sensor" for record in records)
    assert all("_hk60_" not in record.unique_id for record in records)
    status_id = er.async_get(hass).async_get_entity_id(
        "sensor", DOMAIN, f"{TEST_GLOBAL_DEVICE_ID}_{circuit.value}_operating_status"
    )
    assert status_id is not None
    assert hass.states.get(status_id).state == "heating"
    mock_api["read_all"].assert_awaited_once_with(
        TEST_IDENTITY.serial_number, circuit, before_hk60_mode=ANY
    )
    assert await hass.services.async_call(
        DOMAIN,
        "get_write_capabilities",
        {ATTR_CONFIG_ENTRY_ID: config_entry.entry_id},
        blocking=True,
        return_response=True,
    ) == {"parameters": {}}
    options = await hass.config_entries.options.async_init(config_entry.entry_id)
    assert options["reason"] == "holiday_circuit_not_supported"
    mock_api["set_mode"].assert_not_awaited()


async def test_invalid_stored_circuit_fails_before_gateway_io() -> None:
    """An invalid stored circuit never falls back to a different target."""
    entry = MagicMock()
    entry.data = {CONF_HOST: TEST_HOST, CONF_HEATING_CIRCUIT: "hk80"}
    with pytest.raises(ConfigEntryError) as error:
        await async_setup_entry(MagicMock(), entry)
    assert error.value.translation_key == "invalid_circuit"


async def test_setup_entry_builds_runtime_and_forwards_platforms() -> None:
    """Successful setup owns runtime data and registers the reload listener."""
    hass = MagicMock()
    hass.config_entries.async_forward_entry_setups = AsyncMock()
    entry = MagicMock()
    entry.data = {CONF_HOST: TEST_HOST}
    entry.unique_id = TEST_GLOBAL_DEVICE_ID
    entry.add_update_listener.return_value = "listener-remover"

    with (
        patch(
            "homeassistant.helpers.aiohttp_client.async_get_clientsession",
            return_value="session",
        ),
        patch(
            "custom_components.meiertobler_smartguard.api.SmartGuardApiClient"
        ) as client_class,
        patch(
            "custom_components.meiertobler_smartguard.coordinator."
            "SmartGuardCoordinator"
        ) as coordinator_class,
    ):
        client = client_class.return_value
        client.async_get_identity = AsyncMock(return_value=TEST_IDENTITY)
        coordinator = coordinator_class.return_value
        coordinator.async_config_entry_first_refresh = AsyncMock()

        async def get_versions() -> SmartGuardVersions:
            coordinator.async_config_entry_first_refresh.assert_awaited_once_with()
            return TEST_VERSIONS

        client.async_get_versions = AsyncMock(side_effect=get_versions)
        assert await async_setup_entry(hass, entry)

    assert entry.runtime_data.client is client
    assert entry.runtime_data.coordinator is coordinator
    assert entry.runtime_data.identity is TEST_IDENTITY
    assert entry.runtime_data.versions is TEST_VERSIONS
    client.async_get_versions.assert_awaited_once_with()
    entry.async_on_unload.assert_called_once_with("listener-remover")
    entry.add_update_listener.assert_called_once_with(_async_update_listener)
    hass.config_entries.async_forward_entry_setups.assert_awaited_once()


async def test_setup_entry_defers_when_identity_is_unavailable() -> None:
    """Identity failures request Home Assistant's config-entry retry handling."""
    hass = MagicMock()
    entry = MagicMock()
    entry.data = {CONF_HOST: TEST_HOST}

    with (
        patch(
            "homeassistant.helpers.aiohttp_client.async_get_clientsession",
            return_value="session",
        ),
        patch(
            "custom_components.meiertobler_smartguard.api.SmartGuardApiClient"
        ) as client_class,
    ):
        client_class.return_value.async_get_identity = AsyncMock(
            side_effect=SmartGuardConnectionError()
        )
        with pytest.raises(ConfigEntryNotReady):
            await async_setup_entry(hass, entry)


async def test_unload_entry() -> None:
    """Unload delegates both integration platforms to Home Assistant."""
    hass = MagicMock()
    hass.config_entries.async_unload_platforms = AsyncMock(return_value=True)
    entry = MagicMock()

    assert await async_unload_entry(hass, entry)
    hass.config_entries.async_unload_platforms.assert_awaited_once()


async def test_update_listener_reloads_entry() -> None:
    """Changing entry data reloads the integration."""
    hass = MagicMock()
    hass.config_entries.async_reload = AsyncMock()
    entry = MagicMock()
    entry.entry_id = "entry-123"

    await _async_update_listener(hass, entry)

    hass.config_entries.async_reload.assert_awaited_once_with("entry-123")
