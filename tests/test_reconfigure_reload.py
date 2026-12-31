"""Check reconfiguration with the real config-entry lifecycle."""

from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.config_entries import SOURCE_RECONFIGURE, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from custom_components.meiertobler_smartguard.api import SmartGuardConnectionError
from custom_components.meiertobler_smartguard.const import (
    CONF_HEATING_CIRCUIT,
    CONF_HOST,
    DOMAIN,
    HeatingCircuit,
)
from tests.ha_helpers import MockConfigEntry

from .conftest import TEST_GLOBAL_DEVICE_ID, TEST_HOST, TEST_IDENTITY, TEST_SNAPSHOT


@pytest.mark.parametrize(
    ("start", "host", "circuit", "cancel", "expected_reloads"),
    [
        ("loaded", "new.local", HeatingCircuit.HK60, False, 1),
        ("loaded", TEST_HOST, HeatingCircuit.HK70, False, 1),
        ("loaded", TEST_HOST, HeatingCircuit.HK60, False, 0),
        ("loaded", "new.local", HeatingCircuit.HK60, True, 0),
        ("not_loaded", "new.local", HeatingCircuit.HK60, False, 1),
        ("retry", "new.local", HeatingCircuit.HK60, False, 1),
    ],
)
async def test_reconfigure_reload_owner(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    mock_api: dict[str, AsyncMock],
    caplog: pytest.LogCaptureFixture,
    start: str,
    host: str,
    circuit: HeatingCircuit,
    cancel: bool,
    expected_reloads: int,
) -> None:
    """Count only reloads and initial reads after the original setup."""
    entries = hass.config_entries
    original = {CONF_HOST: TEST_HOST, CONF_HEATING_CIRCUIT: "hk60"}
    entries.async_update_entry(config_entry, data=original)
    registry = er.async_get(hass)
    if start == "loaded":
        assert await entries.async_setup(config_entry.entry_id)
        await hass.async_block_till_done()
        entity_id = registry.async_get_entity_id(
            "sensor", DOMAIN, f"{TEST_GLOBAL_DEVICE_ID}_source_inlet_temperature"
        )
        assert entity_id
        registry.async_update_entity(entity_id, name="My inlet")
    elif start == "retry":
        mock_api["get_identity"].side_effect = SmartGuardConnectionError()
        assert not await entries.async_setup(config_entry.entry_id)
        assert config_entry.state is ConfigEntryState.SETUP_RETRY
        mock_api["get_identity"].side_effect = None
    await hass.async_block_till_done()

    snapshot = {
        key.replace("hk60_", f"{circuit.value}_"): value
        for key, value in TEST_SNAPSHOT.items()
    }
    mock_api["read_all"].reset_mock()
    mock_api["read_all"].return_value = snapshot
    caplog.clear()
    with (
        patch.object(entries, "async_reload", wraps=entries.async_reload) as reload_entry,
        patch(
            "custom_components.meiertobler_smartguard.config_flow.SmartGuardApiClient",
        ) as flow_client,
    ):
        # The discovery probe is independent of the coordinator's initial read.
        gateway = flow_client.return_value
        gateway.async_get_identity = AsyncMock(return_value=TEST_IDENTITY)
        gateway.async_discover_heating_circuits = AsyncMock(return_value={circuit: None})
        gateway.async_read_all = AsyncMock(return_value=snapshot)
        form = await entries.flow.async_init(
            DOMAIN,
            context={"source": SOURCE_RECONFIGURE, "entry_id": config_entry.entry_id},
            data={CONF_HOST: host},
        )
        if cancel:
            entries.flow.async_abort(form["flow_id"])
            gateway.async_read_all.assert_not_awaited()
        else:
            confirmation = {"confirm": True} if form["step_id"] == "confirm_circuit_change" else {}
            result = await entries.flow.async_configure(form["flow_id"], confirmation)
            assert result["reason"] == "reconfigure_successful"
            gateway.async_read_all.assert_awaited_once_with(
                TEST_IDENTITY.serial_number, circuit
            )
        await hass.async_block_till_done()

    assert reload_entry.await_count == expected_reloads
    assert mock_api["read_all"].await_count == expected_reloads
    assert "has an update listener" not in caplog.text
    assert config_entry.state is ConfigEntryState.LOADED
    assert config_entry.data == (
        original if cancel else {CONF_HOST: host, CONF_HEATING_CIRCUIT: circuit.value}
    )
    if start == "loaded":
        assert registry.async_get(entity_id).name == "My inlet"
    mock_api["set_mode"].assert_not_awaited()
