"""Invalidate a night binding at the last S1 read before transmission."""

from dataclasses import replace
from unittest.mock import patch

import pytest
from homeassistant.helpers import entity_registry as er

from custom_components.meiertobler_smartguard.const import HeatingCircuit

from .test_binding_extra import notices
from .test_blueprint import BLUEPRINT_INPUTS, _trigger
from .test_blueprint import _unload_test_automation as _unload_test_automation
from .test_blueprint_reload import MARKER
from .test_mode_service import mode_gateway as mode_gateway
from .test_s2_handover import rig as rig

pytestmark = pytest.mark.usefixtures("_unload_test_automation")


@pytest.mark.parametrize("action", ["select_heating", "return_auto"])
@pytest.mark.parametrize(
    "change", ["circuit", "serial", "override_helper", "enable_helper"]
)
async def test_changed_binding_during_preflight(
    hass, config_entry, rig, action, change
):
    """Even with valid 5004 and unchanged states, the original binding must hold."""
    gateway, mode, posts = rig
    returning = action == "return_auto"
    if returning:
        await _trigger(hass, "select_heating")
        assert posts == [4] and hass.states.is_state(MARKER, "on")
    assert not notices(hass)
    gateway.events.clear()
    runtime = config_entry.runtime_data
    read = runtime.client.async_read_datapoint

    async def change_binding(*args, **kwargs):
        value = await read(*args, **kwargs)
        if change == "circuit":
            runtime.coordinator.circuit = HeatingCircuit.HK70
        elif change == "serial":
            runtime.identity = replace(runtime.identity, serial_number="different")
        else:
            er.async_get(hass).async_update_entity(
                BLUEPRINT_INPUTS[change], new_unique_id="replacement"
            )
        return value

    with patch.object(runtime.client, "async_read_datapoint", change_binding):
        await _trigger(hass, action)
    assert gateway.events == ["identity", "config", "5004"]
    assert posts == ([4] if returning else [])
    assert hass.states.is_state(mode, "heating" if returning else "auto")
    assert hass.states.is_state(MARKER, "on" if returning else "off")
    assert notices(hass)
