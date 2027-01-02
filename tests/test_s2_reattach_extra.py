"""Scope of ownership while the automation is disabled in a running HA core."""

import pytest

from .test_blueprint import _at, _trigger
from .test_blueprint import _unload_test_automation as _unload_test_automation
from .test_mode_service import mode_gateway as mode_gateway
from .test_mode_service import select
from .test_s2_handover import MARKER
from .test_s2_handover import rig as rig

pytestmark = pytest.mark.usefixtures("_unload_test_automation")
AUTOMATION = "automation.smartguard_blueprint_test"


@pytest.mark.parametrize("scheduled", [False, True])
@pytest.mark.parametrize("path", ["own", "after", "split", "both"])
async def test_manual_selection_during_detach(hass, rig, path, freezer, scheduled):
    gateway, mode, posts = rig

    async def toggle(action):
        await hass.services.async_call(
            "automation", f"turn_{action}", {"entity_id": AUTOMATION}, blocking=True
        )
        await hass.async_block_till_done()
        assert hass.states.is_state(AUTOMATION, action)

    async def manual(option):
        await select(hass, mode, option)
        await hass.async_block_till_done()
        assert hass.states.is_state(mode, option)

    if scheduled:
        await _at(hass, freezer, "2026-12-31T22:00:00+00:00")
    else:
        await _trigger(hass, "select_heating")
    assert posts == [4] and hass.states.is_state(MARKER, "on")
    if scheduled:
        await _at(hass, freezer, "2026-12-31T23:15:00+00:00")
    await toggle("off")
    if path in ("both", "split"):
        await manual("normal")
    if scheduled:
        await _at(hass, freezer, "2026-12-31T23:16:00+00:00")
    if path == "both":
        await manual("heating")
    if scheduled:
        await _at(hass, freezer, "2026-12-31T23:17:00+00:00")
    await toggle("on")
    if path == "after":
        await manual("normal")
    if path in ("after", "split"):
        await manual("heating")
    assert hass.states.is_state(mode, "heating")
    before = hass.states.get(MARKER).state
    assert posts == ([4] if path == "own" else [4, 1, 4])
    if scheduled:
        await _at(hass, freezer, "2027-01-01T05:00:00+00:00")
    else:
        await _trigger(hass, "return_auto")
    print("REATTACH", path, scheduled, before, list(posts), gateway.mode)
    assert posts == ([4, 0] if path == "own" else [4, 1, 4])
    assert gateway.mode == (0 if path == "own" else 4)
