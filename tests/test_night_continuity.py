"""Check passive observation, stale acknowledgments and fresh cycles."""

from unittest.mock import patch

import pytest
from homeassistant.components.persistent_notification.helpers import (
    _async_get_or_create_notifications,
)

from .test_blueprint import _setup_automation, _trigger
from .test_blueprint import _unload_test_automation as _unload_test_automation
from .test_blueprint_reload import AUTOMATION, MARKER, MODE, _reload
from .test_s2_handover import during_service

pytestmark = pytest.mark.usefixtures("_unload_test_automation")


async def _bind(hass, reload, active):
    if reload:
        await _reload(hass, active)
    else:
        await hass.services.async_call(
            "automation",
            "turn_on" if active else "turn_off",
            {"entity_id": AUTOMATION, "stop_actions": False}
            if not active
            else {"entity_id": AUTOMATION},
            blocking=True,
        )
        await hass.async_block_till_done()


async def _withheld_confirmation(hass):
    """Start an override but keep its helper reply for later delivery."""
    original = hass.services.async_call
    held = []

    async def withhold(registry, domain, service, *args, **kwargs):
        if (domain, service) == ("input_boolean", "turn_on"):
            held.append(kwargs["context"])
            return None
        return await original(domain, service, *args, **kwargs)

    with patch.object(type(hass.services), "async_call", withhold):
        await _trigger(hass, "select_heating")
    assert len(held) == 1
    return held[0]


async def _deliver(hass, context):
    await hass.services.async_call(
        "input_boolean",
        "turn_on",
        {"entity_id": MARKER},
        context=context,
        blocking=True,
    )
    await hass.async_block_till_done()


@pytest.mark.parametrize("reload", [False, True])
@pytest.mark.parametrize(
    "seen",
    ["normal", "auto", "unavailable", "unknown", "missing", "display", "marker_off"],
)
async def test_gap_after_confirmed_return_right(hass, reload, seen):
    """A mode event counts even with no clock tick or intermediate service call."""
    writes = await _setup_automation(hass)
    await _trigger(hass, "select_heating")
    assert hass.states.is_state(MARKER, "on")
    await _bind(hass, reload, False)
    if seen == "marker_off":
        hass.states.async_set(MARKER, "off")
        hass.states.async_set(MARKER, "on")
    elif seen == "missing":
        hass.states.async_remove(MODE)
        hass.states.async_set(MODE, "heating")
    elif seen == "display":
        hass.states.async_set(MODE, "heating", {"friendly_name": "Updated"})
    else:
        hass.states.async_set(MODE, seen)
        hass.states.async_set(MODE, "heating")
    await hass.async_block_till_done()
    assert hass.states.is_state(MARKER, "on")
    assert len(writes) == 1
    await _bind(hass, reload, True)
    valid = seen in ("unknown", "unavailable", "missing", "display")
    assert hass.states.is_state(MARKER, "on" if valid else "off")
    await _trigger(hass, "return_auto")
    await _trigger(hass, "return_auto")
    assert [c.data["option"] for c in writes] == (
        ["heating", "auto"] if valid else ["heating"]
    )
    assert hass.states.is_state(MARKER, "off")


@pytest.mark.parametrize("reload", [False, True])
@pytest.mark.parametrize("delivery", ["disabled", "enabled", "after_second_gap"])
async def test_orphan_ack_never_proves_ownership(hass, reload, delivery):
    """An old acknowledgment must not authorize Auto even without a mode change."""
    writes = await _setup_automation(hass)
    context = await _withheld_confirmation(hass)
    await _bind(hass, reload, False)
    if delivery != "disabled":
        await _bind(hass, reload, True)
        if delivery == "after_second_gap":
            await _bind(hass, reload, False)
            await _bind(hass, reload, True)
    assert hass.states.is_state(MARKER, "off")
    await _deliver(hass, context)
    if delivery == "disabled":
        assert hass.states.is_state(MARKER, "on")
        await _bind(hass, reload, True)
    await _trigger(hass, "return_auto")
    assert hass.states.is_state(MARKER, "off")
    assert [c.data["option"] for c in writes] == ["heating"]
    assert _async_get_or_create_notifications(hass)

    # A new, uninterrupted switch can earn its own permission again.
    hass.states.async_set(MODE, "auto")
    await hass.async_block_till_done()
    await _trigger(hass, "select_heating")
    assert hass.states.is_state(MARKER, "on")
    await _trigger(hass, "return_auto")
    assert [c.data["option"] for c in writes] == ["heating", "heating", "auto"]
    assert not _async_get_or_create_notifications(hass)


async def test_detached_running_claim_cannot_complete(hass):
    """Even the original live context cannot validate a replaced observer."""
    writes = await _setup_automation(hass)

    async def interrupt():
        for action in ("turn_off", "turn_on"):
            args = {"entity_id": AUTOMATION}
            if action == "turn_off":
                args["stop_actions"] = False
            await hass.services.async_call("automation", action, args, blocking=True)

    await during_service(hass, "select_heating", "input_boolean", "turn_on", interrupt)
    await _trigger(hass, "return_auto")
    assert [c.data["option"] for c in writes] == ["heating"]
    assert _async_get_or_create_notifications(hass)


async def test_reply_from_earlier_night_after_next_completed_cycle(hass):
    """A fresh round trip cannot make an older, never confirmed marker valid."""
    writes = await _setup_automation(hass)
    context = await _withheld_confirmation(hass)
    assert hass.states.is_state(MARKER, "off")
    await _bind(hass, False, False)
    await _bind(hass, False, True)
    hass.states.async_set(MODE, "auto")
    await hass.async_block_till_done()
    await _trigger(hass, "select_heating")
    await _trigger(hass, "return_auto")
    assert [c.data["option"] for c in writes] == ["heating", "heating", "auto"]
    assert hass.states.is_state(MARKER, "off")
    hass.states.async_set(MODE, "heating")
    await hass.async_block_till_done()
    await _deliver(hass, context)
    await _trigger(hass, "return_auto")
    assert len(writes) == 3
    assert hass.states.is_state(MODE, "heating")
    assert hass.states.is_state(MARKER, "off")


async def test_manually_reset_marker_while_attached(hass):
    """A helper toggle cannot turn a manual selection into an owned switch."""
    writes = await _setup_automation(hass)
    await _trigger(hass, "select_heating")
    for action in ("turn_off", "turn_on"):
        await hass.services.async_call(
            "input_boolean", action, {"entity_id": MARKER}, blocking=True
        )
        await hass.async_block_till_done()
    await _trigger(hass, "return_auto")
    assert [c.data["option"] for c in writes] == ["heating"]
    assert hass.states.is_state(MARKER, "off")


@pytest.mark.parametrize("missing", [False, True])
async def test_start_without_a_restored_claim(hass, missing):
    """Heating alone never authorizes recovery, even if a helper is late."""
    writes = await _setup_automation(hass, mode="heating")
    if missing:
        hass.states.async_remove(MARKER)
        await hass.async_block_till_done()
    await _trigger(hass, "return_auto")
    assert not writes
    assert bool(_async_get_or_create_notifications(hass)) == missing
    assert hass.states.is_state(MODE, "heating")
