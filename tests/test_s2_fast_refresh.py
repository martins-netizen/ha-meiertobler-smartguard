"""Exercise a forced second read before HA expires the entity's action context."""

import asyncio
from unittest.mock import patch

import pytest
from homeassistant.const import EVENT_CALL_SERVICE, EVENT_STATE_CHANGED
from homeassistant.core import callback
from homeassistant.setup import async_setup_component

from .test_blueprint import BLUEPRINT_INPUTS, _substitute_blueprint, _trigger
from .test_blueprint import _unload_test_automation as _unload_test_automation
from .test_mode_service import mode_gateway as mode_gateway
from .test_mode_service import select

pytestmark = pytest.mark.usefixtures("_unload_test_automation")
MARKER = BLUEPRINT_INPUTS["override_helper"]


@pytest.mark.parametrize("source", ["own", "independent_service", "external_read"])
async def test_normal_before_another_heating(hass, config_entry, mode_gateway, source):
    gateway, mode_id = mode_gateway
    await hass.async_start()
    assert await async_setup_component(hass, "persistent_notification", {})
    assert await async_setup_component(
        hass,
        "input_boolean",
        {
            "input_boolean": {
                "smartguard_night_heating": {"initial": True},
                "smartguard_night_heating_owned": {},
            }
        },
    )
    hass.states.async_set(BLUEPRINT_INPUTS["operating_status"], "cooling")
    hass.states.async_set(
        BLUEPRINT_INPUTS["indoor_temperature"], "23", {"unit_of_measurement": "°C"}
    )
    automation = _substitute_blueprint({**BLUEPRINT_INPUTS, "mode_select": mode_id})
    automation.update(alias="SmartGuard blueprint test", id="smartguard_blueprint_test")
    assert await async_setup_component(hass, "automation", {"automation": [automation]})
    await hass.async_block_till_done()

    coordinator = config_entry.runtime_data.coordinator
    seen, contexts = [], []

    @callback
    def changed(event):
        if event.data.get("entity_id") == mode_id and (
            state := event.data["new_state"]
        ):
            seen.append((state.state, state.context.id))

    @callback
    def service(event):
        if (
            event.data["domain"] == "select"
            and event.data["service"] == "select_option"
        ):
            contexts.append(event.context.id)

    remove = hass.bus.async_listen(EVENT_STATE_CHANGED, changed)
    remove_service = hass.bus.async_listen(EVENT_CALL_SERVICE, service)
    refreshed = asyncio.Event()

    async def snapshot(*args, **kwargs):
        if not refreshed.is_set():
            assert gateway.mode == 4
            if source != "own":
                gateway.mode = 1
            refreshed.set()
        return await gateway.snapshot()

    try:
        with patch.object(config_entry.runtime_data.client, "async_read_all", snapshot):
            night = hass.async_create_task(_trigger(hass, "select_heating"))
            try:
                await asyncio.wait_for(refreshed.wait(), timeout=5)
                await asyncio.sleep(0.05)
                if source != "own":
                    assert hass.states.is_state(mode_id, "normal")
                    assert hass.states.is_state(MARKER, "off")
                    if source == "external_read":
                        gateway.mode = 4
                        await coordinator.async_refresh()
                    else:
                        await select(hass, mode_id, "heating")
            finally:
                await night
    finally:
        remove()
        remove_service()

    before = hass.states.get(MARKER).state
    observed = [(mode, ctx == contexts[0]) for mode, ctx in seen]
    posts = gateway.events.count("POST")
    await _trigger(hass, "return_auto")
    extra = gateway.events.count("POST") - posts
    print(
        "CONTEXT", source, observed, before, "morning-posts", extra, "end", gateway.mode
    )
    assert (extra, gateway.mode) == ((1, 0) if source == "own" else (0, 4))
