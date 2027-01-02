"""Exercise the lifetime of the local guard and the helper acknowledgement."""

from unittest.mock import patch

import pytest
from homeassistant.components.persistent_notification.helpers import (
    _async_get_or_create_notifications,
)
from homeassistant.core import Context
from homeassistant.helpers import condition
from homeassistant.helpers.translation import async_get_translations

from custom_components.meiertobler_smartguard.const import DOMAIN
from custom_components.meiertobler_smartguard.night import REQUESTS, WATCHES
from custom_components.meiertobler_smartguard.trigger import async_attach_trigger

from .test_blueprint import BLUEPRINT_INPUTS, _setup_automation, _trigger
from .test_blueprint import _unload_test_automation as _unload_test_automation
from .test_mode_service import mode_gateway as mode_gateway
from .test_mode_service import select
from .test_s2_handover import MARKER, during_service
from .test_s2_handover import rig as rig

pytestmark = pytest.mark.usefixtures("_unload_test_automation")
MODE = BLUEPRINT_INPUTS["mode_select"]


@pytest.mark.parametrize("language", ["en", "de"])
async def test_condition_contract(hass, language):
    """Only a matching live run with a registered watch can pass."""
    key = f"{DOMAIN}.night_guard"
    guard = await condition.async_from_config(
        hass, {"condition": key, "options": {"step": "dispatch"}}
    )
    desc = (await condition.async_get_all_descriptions(hass))[key]
    assert desc["fields"]["step"]["required"]
    labels = await async_get_translations(hass, language, "conditions", {DOMAIN})
    assert labels[f"component.{DOMAIN}.conditions.night_guard.name"]
    assert not guard.async_check()
    variables = {
        "mode_select_entity": MODE,
        "override_helper_entity": MARKER,
        "context": Context(),
    }
    assert not guard.async_check(variables=variables)
    await _setup_automation(hass)
    assert not guard.async_check(variables=variables)


async def test_late_ack_after_manual_change(hass):
    """A late marker cannot restore a claim after its issuing run has ended."""
    writes = await _setup_automation(hass)
    original = hass.services.async_call
    held = []

    async def delay(registry, domain, service, *args, **kwargs):
        if (domain, service) == ("input_boolean", "turn_on"):
            held.append(kwargs["context"])
            return None
        return await original(domain, service, *args, **kwargs)

    with patch.object(type(hass.services), "async_call", delay):
        await _trigger(hass, "select_heating")
    assert len(held) == 1 and hass.states.is_state(MARKER, "off")
    assert _async_get_or_create_notifications(hass)
    hass.states.async_set(MODE, "normal")
    hass.states.async_set(MODE, "heating")
    await hass.async_block_till_done()
    await original(
        "input_boolean",
        "turn_on",
        {"entity_id": MARKER},
        context=held[0],
        blocking=True,
    )
    await hass.async_block_till_done()
    await _trigger(hass, "return_auto")
    assert [call.data["option"] for call in writes] == ["heating"]


async def test_failed_clear_keeps_notice_and_veto(hass):
    """A failed marker action must not silently authorize another mode change."""
    writes = await _setup_automation(hass, mode="heating", owned=True)
    notices = _async_get_or_create_notifications(hass)
    original = hass.services.async_call

    async def no_ack(registry, domain, service, *args, **kwargs):
        if (domain, service) == ("input_boolean", "turn_off"):
            return None
        return await original(domain, service, *args, **kwargs)

    with patch.object(type(hass.services), "async_call", no_ack):
        await _trigger(hass, "return_auto")
        assert hass.states.is_state(MARKER, "on")
        assert notices
        hass.states.async_set(MODE, "heating")
        await hass.async_block_till_done()
        await _trigger(hass, "return_auto")
        assert notices
    assert [call.data["option"] for call in writes] == ["auto"]


async def test_duplicate_observer_cannot_replace_a_veto(hass):
    """An ambiguous marker pair must never revive a revoked permission."""
    writes = await _setup_automation(hass, mode="heating", owned=True)
    original_watch = hass.data[WATCHES][MODE, MARKER]
    original_watch.pending = True

    async def ignore(*args, **kwargs):
        pass

    detach = await async_attach_trigger(
        hass,
        {"mode_select": MODE, "override_helper": MARKER},
        ignore,
        {"trigger_data": {"id": "other"}},
    )
    try:
        await _trigger(hass, "return_auto")
        assert not writes
    finally:
        detach()
    assert hass.data[WATCHES][MODE, MARKER] is original_watch


async def test_select_cannot_rebind_the_source(hass, rig):
    """Change the mode after dispatch validation but before HA resolves Select."""
    gateway, mode, posts = rig
    captured = []

    async def manual():
        captured.extend(hass.data[REQUESTS].values())
        await select(hass, mode, "normal")

    await during_service(hass, "select_heating", "select", "select_option", manual)
    assert posts == [1] and gateway.mode == 1
    assert not captured[0].may_send()
    assert not hass.data[REQUESTS]


@pytest.mark.parametrize("trigger", [None, {"id": "manual"}, {"id": "select_heating"}])
async def test_incomplete_start_cannot_issue_a_request(hass, trigger):
    """Editor evaluation outside a complete blueprint run fails closed."""
    await _setup_automation(hass)
    guard = await condition.async_from_config(
        hass, {"condition": f"{DOMAIN}.night_guard", "options": {"step": "start"}}
    )
    assert not guard.async_check(
        variables={
            "context": Context(),
            "trigger": trigger,
            "mode_select_entity": MODE,
            "override_helper_entity": MARKER,
        }
    )
    assert not hass.data.get(REQUESTS)


async def test_claim_interrupted_by_a_round_trip(hass, rig):
    """The original claimant cannot inherit manual Heating during turn_on."""
    gateway, mode, posts = rig

    async def manual():
        await select(hass, mode, "normal")
        await select(hass, mode, "heating")

    await during_service(hass, "select_heating", "input_boolean", "turn_on", manual)
    assert hass.states.is_state(MARKER, "off")
    await _trigger(hass, "return_auto")
    assert posts == [4, 1, 4] and gateway.mode == 4


async def test_pending_cleanup_remains_visible(hass, rig):
    """Do not dismiss an unacknowledged cleanup with no other pending action."""
    gateway, mode, posts = rig
    await _trigger(hass, "select_heating")
    notices = _async_get_or_create_notifications(hass)
    assert not notices
    original = hass.services.async_call

    async def no_ack(registry, domain, service, *args, **kwargs):
        if (domain, service) == ("input_boolean", "turn_off"):
            return None
        return await original(domain, service, *args, **kwargs)

    with patch.object(type(hass.services), "async_call", no_ack):
        await select(hass, mode, "normal")
        await hass.async_block_till_done()
        await select(hass, mode, "heating")
        await hass.async_block_till_done()
        assert len(notices) == 1
        await _trigger(hass, "return_auto")
        assert len(notices) == 1
    assert posts == [4, 1, 4] and gateway.mode == 4


async def test_display_change_is_not_a_second_mode_transition(hass):
    """An attribute update during helper handover preserves legitimate ownership."""
    writes = await _setup_automation(hass)

    async def rename():
        heating = hass.states.get(MODE)
        assert heating.state == "heating"
        hass.states.async_set(
            MODE, "heating", {"friendly_name": "New name"}, context=heating.context
        )

    await during_service(hass, "select_heating", "input_boolean", "turn_on", rename)
    assert hass.states.is_state(MARKER, "on")
    await _trigger(hass, "return_auto")
    assert [call.data["option"] for call in writes] == ["heating", "auto"]
    assert hass.states.is_state(MARKER, "off")
