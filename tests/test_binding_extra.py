"""Night ownership follows registry identity, never a reused HA address."""

import asyncio
import json
from pathlib import Path
from unittest.mock import patch

import pytest
from homeassistant.components.persistent_notification.helpers import (
    _async_get_or_create_notifications as notices,
)
from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_state_change_event

from custom_components.meiertobler_smartguard.api import (
    SmartGuardApiClient,
    SmartGuardIdentity,
    SmartGuardVersions,
)
from custom_components.meiertobler_smartguard.const import (
    CONF_HOST,
    DOMAIN,
    HK60_MODE_SELECT_KEY,
    MODEL,
)
from custom_components.meiertobler_smartguard.trigger import async_attach_trigger

from . import test_blueprint_reload as loader
from .conftest import TEST_IDENTITY
from .ha_helpers import MockConfigEntry
from .test_blueprint import BLUEPRINT_INPUTS, _trigger
from .test_blueprint import _unload_test_automation as _unload_test_automation
from .test_blueprint_reload import MARKER, _reload
from .test_mode_service import Gateway, select
from .test_mode_service import mode_gateway as mode_gateway
from .test_night_continuity import _deliver, _withheld_confirmation
from .test_s2_handover import rig as rig

pytestmark = pytest.mark.usefixtures("_unload_test_automation")


async def _rename(hass, old, new):
    registry = er.async_get(hass)
    before = registry.async_get(old)
    registry.async_update_entity(old, new_entity_id=new)
    await hass.async_block_till_done()
    assert registry.async_get(new).id == before.id and hass.states.get(old) is None


async def _load(hass, inputs):
    with patch.object(loader, "BLUEPRINT_INPUTS", inputs):
        await _reload(hass, True)


@pytest.mark.parametrize("field", ["override_helper", "enable_helper", "mode_select"])
@pytest.mark.parametrize("manual", ["none", "before", "after"])
async def test_rename_during_pause(hass, rig, field, manual):
    """Both a valid claim and a manual veto survive a pure rename."""
    gateway, mode, posts = rig
    inputs = dict(BLUEPRINT_INPUTS, mode_select=mode)
    await _trigger(hass, "select_heating")
    assert posts == [4] and hass.states.is_state(MARKER, "on")
    await _reload(hass, False)
    for when in ("before", "after"):
        if when == "after":
            old = inputs[field]
            inputs[field] = old + "_renamed"
            await _rename(hass, old, inputs[field])
        if manual == when:
            for option in ("normal", "heating"):
                await select(hass, inputs["mode_select"], option)
                await hass.async_block_till_done()
    assert hass.states.is_state(inputs["override_helper"], "on")
    await _load(hass, inputs)
    await _trigger(hass, "return_auto")
    await _trigger(hass, "return_auto")
    assert posts == ([4, 0] if manual == "none" else [4, 1, 4])
    assert gateway.mode == posts[-1]


async def _load_helpers(hass):
    config = {
        "smartguard_night_heating": {"initial": True},
        "smartguard_night_heating_owned": {},
        "another": {"initial": True},
    }
    path = Path(hass.config.path("configuration.yaml"))
    await hass.async_add_executor_job(
        path.write_text, json.dumps({"input_boolean": config}), "utf-8"
    )
    await hass.services.async_call("input_boolean", "reload", blocking=True)
    await hass.async_block_till_done()


@pytest.mark.parametrize("field", ["override_helper", "enable_helper"])
async def test_another_helper_at_same_address(hass, rig, field):
    gateway, mode, posts = rig
    await _trigger(hass, "select_heating")
    assert posts == [4] and not notices(hass)
    await _reload(hass, False)
    original = BLUEPRINT_INPUTS[field]
    await _load_helpers(hass)
    await _rename(hass, original, original + "_previous")
    await _rename(hass, "input_boolean.another", original)
    assert hass.states.is_state(original, "on") and hass.states.is_state(MARKER, "on")
    await _load(hass, dict(BLUEPRINT_INPUTS, mode_select=mode))
    await _trigger(hass, "return_auto")
    assert posts == [4] and gateway.mode == 4
    assert notices(hass)


@pytest.fixture
async def another_gateway(hass, rig):
    other = Gateway()
    other.device_id = "second-controller"
    other.mode = 4
    identity = SmartGuardIdentity(
        global_device_id=other.device_id,
        serial_number=TEST_IDENTITY.serial_number,
        device_type=TEST_IDENTITY.device_type,
    )
    entry = MockConfigEntry(
        domain=DOMAIN,
        title=MODEL,
        data={CONF_HOST: "192.0.2.20"},
        unique_id=identity.global_device_id,
    )
    entry.add_to_hass(hass)
    with (
        patch.object(SmartGuardApiClient, "async_get_identity", return_value=identity),
        patch.object(
            SmartGuardApiClient, "async_get_versions", return_value=SmartGuardVersions()
        ),
        patch.object(SmartGuardApiClient, "async_read_all", other.snapshot),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    mode = er.async_get(hass).async_get_entity_id(
        "select", DOMAIN, f"{entry.unique_id}_{HK60_MODE_SELECT_KEY}"
    )
    client = entry.runtime_data.client
    try:
        with (
            patch.object(client, "_session", other),
            patch.object(client, "async_read_all", other.snapshot),
        ):
            assert hass.states.is_state(mode, "heating")
            yield other, mode
    finally:
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("case", ["reuse", "back", "late", "direct", "intermediate"])
async def test_no_transfer_between_gateways(hass, rig, another_gateway, case):
    first, mode, posts = rig
    second, target = another_gateway
    if case == "late":
        context = await _withheld_confirmation(hass)
    else:
        await _trigger(hass, "select_heating")
        assert hass.states.is_state(MARKER, "on") and not notices(hass)
    assert posts == [4] and second.mode == 4
    await _reload(hass, False)
    if case == "intermediate":
        # A different observer takes the same Select but a different marker.
        # It must not consume and erase the first marker's history.
        async def ignore(*args, **kwargs):
            pass

        hass.states.async_set("input_boolean.temporary", "off")
        stop = await async_attach_trigger(
            hass,
            {"mode_select": mode, "override_helper": "input_boolean.temporary"},
            ignore,
            {"trigger_data": {"id": "other"}},
        )
        stop()
    if case == "reuse":
        await _rename(hass, mode, mode + "_previous")
        await _rename(hass, target, mode)
        target = mode
    await _load(hass, dict(BLUEPRINT_INPUTS, mode_select=target))
    if case == "late":
        await _deliver(hass, context)
    if case == "back":
        await _load(hass, dict(BLUEPRINT_INPUTS, mode_select=mode))
    await _trigger(hass, "return_auto")
    assert posts == [4] and "POST" not in second.events
    assert first.mode == second.mode == 4
    assert notices(hass)


async def test_new_cycle_only_after_reset_and_reload(hass, rig, another_gateway):
    """Changing targets never grants a return, even on the way back."""
    first, mode, posts = rig
    second, target = another_gateway
    await _trigger(hass, "select_heating")
    await _load(hass, dict(BLUEPRINT_INPUTS, mode_select=target))
    await _trigger(hass, "return_auto")
    assert any(key.endswith("_mapping") for key in notices(hass))
    assert posts == [4] and "POST" not in second.events
    await hass.services.async_call(
        "input_boolean", "turn_off", {"entity_id": MARKER}, blocking=True
    )
    await select(hass, mode, "auto")
    await hass.async_block_till_done()
    await _load(hass, dict(BLUEPRINT_INPUTS, mode_select=mode))
    await _trigger(hass, "select_heating")
    await _trigger(hass, "return_auto")
    assert posts == [4, 0, 4, 0] and first.mode == 0 and second.mode == 4
    assert "POST" not in second.events


@pytest.mark.parametrize("shared", [True, False])
async def test_competing_or_unrelated_binding(hass, rig, shared):
    """A second observer using a different pair cannot silently inherit a claim."""
    _, mode, posts = rig
    await _trigger(hass, "select_heating")

    async def ignore(*args, **kwargs):
        pass

    detach = await async_attach_trigger(
        hass,
        {
            "mode_select": mode if shared else "select.other",
            "override_helper": "input_boolean.second",
        },
        ignore,
        {"trigger_data": {"id": "second"}},
    )
    detach()
    await _reload(hass, False)
    await _load(hass, dict(BLUEPRINT_INPUTS, mode_select=mode))
    await _trigger(hass, "return_auto")
    assert posts == ([4] if shared else [4, 0])
    assert bool(notices(hass)) == shared


async def test_active_rename_requires_updated_configuration(hass, rig):
    """A stale address cannot be used, but the same registry row can return."""
    _, mode, posts = rig
    await _trigger(hass, "select_heating")
    await _rename(hass, mode, mode + "_new")
    await _trigger(hass, "return_auto")
    assert posts == [4] and notices(hass)
    await _load(hass, dict(BLUEPRINT_INPUTS, mode_select=mode + "_new"))
    await _trigger(hass, "return_auto")
    assert posts == [4, 0]


async def test_auto_response_after_reassigning_marker(hass, rig, config_entry):
    """An already transmitted return cannot switch off a replacement marker."""
    _, _, posts = rig
    await _trigger(hass, "select_heating")
    await _load_helpers(hass)
    assert hass.states.is_state(MARKER, "on")
    client = config_entry.runtime_data.client
    write = client.async_set_hk60_selected_mode

    async def delay(*args, **kwargs):
        result = await write(*args, **kwargs)
        # Wait for just the two registry moves. Waiting for all HA tasks
        # here would also wait for this outstanding service call.
        registry = er.async_get(hass)

        async def replace(old, new):
            moved = asyncio.Event()

            @callback
            def check(_):
                if hass.states.is_state(new, "on") and hass.states.get(old) is None:
                    moved.set()

            stop = async_track_state_change_event(hass, (old, new), check)
            try:
                registry.async_update_entity(old, new_entity_id=new)
                await asyncio.wait_for(moved.wait(), 10)
            finally:
                stop()

        await replace(MARKER, MARKER + "_previous")
        await replace("input_boolean.another", MARKER)
        return result

    with patch.object(client, "async_set_hk60_selected_mode", delay):
        await _trigger(hass, "return_auto")
    assert posts == [4, 0] and notices(hass)
    assert hass.states.is_state(MARKER, "on")
    assert hass.states.is_state(MARKER + "_previous", "on")


async def test_return_after_intermediate_assignment_requires_new_claim(hass, rig):
    """Release a displaced marker only with a fresh off attachment."""
    _, mode, posts = rig
    await _trigger(hass, "select_heating")
    await _load_helpers(hass)
    await _load(
        hass,
        dict(
            BLUEPRINT_INPUTS, mode_select=mode, override_helper="input_boolean.another"
        ),
    )
    await hass.services.async_call(
        "input_boolean", "turn_off", {"entity_id": MARKER}, blocking=True
    )
    await _load(hass, dict(BLUEPRINT_INPUTS, mode_select=mode))
    await _trigger(hass, "return_auto")
    assert posts == [4]
    await select(hass, mode, "auto")
    await _trigger(hass, "select_heating")
    await _trigger(hass, "return_auto")
    assert posts == [4, 0, 4, 0]
