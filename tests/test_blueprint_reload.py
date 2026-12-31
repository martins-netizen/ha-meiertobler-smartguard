"""Exercise restored ownership at HA automation and helper lifecycle boundaries."""

import json
from pathlib import Path
from unittest.mock import patch

import pytest
from homeassistant.core import State
from homeassistant.setup import async_setup_component

from .ha_helpers import mock_restore_cache
from .test_blueprint import (
    BLUEPRINT_INPUTS,
    BLUEPRINT_PATH,
    _setup_automation,
    _substitute_blueprint,
    _trigger,
)
from .test_blueprint import _unload_test_automation as _unload_test_automation

pytestmark = pytest.mark.usefixtures("_unload_test_automation")
AUTOMATION = "automation.smartguard_blueprint_test"
MARKER = BLUEPRINT_INPUTS["override_helper"]
MODE = BLUEPRINT_INPUTS["mode_select"]


async def _reload(hass, install):
    """Reload through HA's service and the isolated configuration directory."""

    def write_config():
        config = Path(hass.config.path("configuration.yaml"))
        automations = []
        if install:
            path = f"martins_netizen/{BLUEPRINT_PATH.name}"
            target = config.parent / "blueprints" / "automation" / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(BLUEPRINT_PATH.read_bytes())
            automations.append(
                {
                    "id": "smartguard_blueprint_test",
                    "alias": "SmartGuard blueprint test",
                    "use_blueprint": {"path": path, "input": BLUEPRINT_INPUTS},
                }
            )
        config.write_text(json.dumps({"automation": automations}), encoding="utf-8")

    await hass.async_add_executor_job(write_config)
    await hass.services.async_call("automation", "reload", blocking=True)
    await hass.async_block_till_done()
    assert hass.states.is_state(AUTOMATION, "on") is install


@pytest.mark.parametrize("reload", [False, True], ids=["reenable", "reload"])
@pytest.mark.parametrize(
    "mode",
    [
        "normal",
        "auto",
        "reduced",
        "frost_protection",
        "cooling",
        "heating",
        "unknown",
        "unavailable",
    ],
)
async def test_mode_changed_while_detached(hass, reload, mode):
    """A manual return to Heating after reattachment is not owned."""
    writes = await _setup_automation(hass, mode="heating", restore_owned=True)
    assert hass.states.is_state(MARKER, "on")
    if reload:
        await _reload(hass, False)
    else:
        await hass.services.async_call(
            "automation", "turn_off", {"entity_id": AUTOMATION}, blocking=True
        )
        await hass.async_block_till_done()
        assert hass.states.is_state(AUTOMATION, "off")
    hass.states.async_set(MODE, mode)
    await hass.async_block_till_done()
    assert hass.states.is_state(MARKER, "on")
    if reload:
        await _reload(hass, True)
    else:
        await hass.services.async_call(
            "automation", "turn_on", {"entity_id": AUTOMATION}, blocking=True
        )
        await hass.async_block_till_done()
        assert hass.states.is_state(AUTOMATION, "on")

    assert not writes
    if mode in ("heating", "unknown", "unavailable"):
        assert hass.states.is_state(MARKER, "on")
        await _trigger(hass, "return_auto")
        assert [call.data["option"] for call in writes] == (
            ["auto"] if mode == "heating" else []
        )
        assert hass.states.is_state(MARKER, "off" if mode == "heating" else "on")
        return

    cleared = hass.states.is_state(MARKER, "off")
    hass.states.async_set(MODE, "heating")
    await hass.async_block_till_done()
    await _trigger(hass, "return_auto")
    assert not writes
    assert cleared and hass.states.is_state(MARKER, "off")
    assert hass.states.is_state(MODE, "heating")


@pytest.mark.parametrize("mode", ["cooling", "heating", "unknown", "unavailable", None])
async def test_late_restored_helper(hass, mode):
    """A real input_boolean is restored only after the automation has loaded."""
    await hass.async_start()
    mock_restore_cache(hass, [State(MARKER, "on")])
    if mode is not None:
        hass.states.async_set(MODE, mode)
    writes = []

    async def select_option(call):
        writes.append(call.data["option"])

    hass.services.async_register("select", "select_option", select_option)
    automation = _substitute_blueprint()
    automation.update(alias="SmartGuard blueprint test", id="smartguard_blueprint_test")
    assert await async_setup_component(hass, "automation", {"automation": [automation]})
    await hass.async_block_till_done()
    assert hass.states.is_state(AUTOMATION, "on")
    assert hass.states.get(MARKER) is None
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
    await hass.async_block_till_done()
    assert hass.states.is_state(MARKER, "off" if mode == "cooling" else "on")
    assert writes == []


@pytest.mark.parametrize("initial", ["unknown", "unavailable"])
@pytest.mark.parametrize("selection", ["reduced", "heating", "unknown"])
async def test_marker_becomes_available_after_mode(hass, initial, selection):
    """When the restored helper returns, the earlier mode event may be over."""
    writes = await _setup_automation(hass, mode="heating", restore_owned=True)
    hass.states.async_set(MARKER, initial)
    hass.states.async_set(MODE, selection)
    await hass.async_block_till_done()
    assert hass.states.is_state(MARKER, initial)
    hass.states.async_set(MARKER, "on")
    await hass.async_block_till_done()
    assert not writes
    assert hass.states.is_state(MARKER, "off" if selection == "reduced" else "on")


@pytest.mark.parametrize(
    "first", ["auto", "normal", "reduced", "frost_protection", "cooling"]
)
async def test_known_mode_at_setup_stays_manual(hass, first):
    """A later manual switch is never a morning return target."""
    writes = await _setup_automation(hass, mode=first, restore_owned=True)
    assert not writes
    assert hass.states.is_state(MARKER, "off")
    hass.states.async_set(MODE, "heating")
    await hass.async_block_till_done()
    await _trigger(hass, "return_auto")
    assert hass.states.is_state(MODE, "heating")
    assert not writes


async def test_marker_added_by_helper_reload(hass):
    """A restored YAML helper can appear long after input_boolean was set up."""
    await hass.async_start()
    mock_restore_cache(hass, [State(MARKER, "on")])
    assert await async_setup_component(hass, "input_boolean", {"input_boolean": {}})
    hass.states.async_set(MODE, "normal")
    automation = _substitute_blueprint()
    automation.update(alias="SmartGuard blueprint test", id="smartguard_blueprint_test")
    assert await async_setup_component(hass, "automation", {"automation": [automation]})
    await hass.async_block_till_done()
    assert hass.states.get(MARKER) is None
    path = Path(hass.config.path("configuration.yaml"))
    await hass.async_add_executor_job(
        path.write_text,
        json.dumps({"input_boolean": {"smartguard_night_heating_owned": {}}}),
        "utf-8",
    )
    await hass.services.async_call("input_boolean", "reload", blocking=True)
    await hass.async_block_till_done()
    assert hass.states.is_state(MARKER, "off")


@pytest.mark.parametrize("initial", ["normal", "unknown", "heating"])
async def test_manual_change_while_no_marker(hass, initial):
    """A return must remain possible for owned Heating, not for known Normal."""
    await hass.async_start()
    marker = BLUEPRINT_INPUTS["override_helper"]
    mode = BLUEPRINT_INPUTS["mode_select"]
    mock_restore_cache(hass, [State(marker, "on")])
    assert await async_setup_component(hass, "persistent_notification", {})
    hass.states.async_set(mode, initial)
    calls = []

    async def select_option(call):
        calls.append(call.data["option"])
        hass.states.async_set(mode, calls[-1], context=call.context)

    hass.services.async_register("select", "select_option", select_option)
    cfg = _substitute_blueprint()
    cfg.update(alias="SmartGuard blueprint test", id="smartguard_blueprint_test")
    assert await async_setup_component(hass, "automation", {"automation": [cfg]})
    await hass.async_block_till_done()
    assert hass.states.get(marker) is None
    hass.states.async_set(mode, "heating")
    await hass.async_block_till_done()
    assert await async_setup_component(
        hass,
        "input_boolean",
        {"input_boolean": {"smartguard_night_heating_owned": {}}},
    )
    await hass.async_block_till_done()
    restored = hass.states.get(marker).state
    assert not calls
    await _trigger(hass, "return_auto")
    assert restored == ("off" if initial == "normal" else "on")
    assert calls == ([] if initial == "normal" else ["auto"])


async def test_unknown_mode_defers_clearing_until_verified(hass):
    """Keep a known contradiction when either entity temporarily disappears."""
    writes = await _setup_automation(hass, mode="heating", restore_owned=True)
    hass.states.async_set(MARKER, "unavailable")
    hass.states.async_set(MODE, "normal")
    await hass.async_block_till_done()
    hass.states.async_remove(MODE)
    hass.states.async_set(MARKER, "on")
    await hass.async_block_till_done()
    assert hass.states.is_state(MARKER, "on")
    hass.states.async_set(MODE, "unknown")
    await hass.async_block_till_done()
    assert hass.states.is_state(MARKER, "on")
    hass.states.async_set(MODE, "heating")
    await hass.async_block_till_done()
    assert hass.states.is_state(MARKER, "off")
    await _trigger(hass, "return_auto")
    assert not writes


async def test_clear_failure_does_not_restore_ownership(hass):
    """Only an actual off state confirms helper cleanup."""
    writes = await _setup_automation(hass, mode="heating", restore_owned=True)
    original = hass.services.async_call
    blocked = []

    async def fail_first(registry, domain, service, *args, **kwargs):
        if domain == "input_boolean" and service == "turn_off" and not blocked:
            blocked.append(service)
            return None
        return await original(domain, service, *args, **kwargs)

    with patch.object(type(hass.services), "async_call", fail_first):
        hass.states.async_set(MODE, "normal")
        await hass.async_block_till_done()
        assert blocked and hass.states.is_state(MARKER, "on")
    hass.states.async_set(MODE, "heating")
    await hass.async_block_till_done()
    assert hass.states.is_state(MARKER, "off")
    await _trigger(hass, "return_auto")
    assert not writes
