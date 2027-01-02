"""Morning priority must be independent of the automation being paused."""

import pytest

from .test_blueprint import _trigger
from .test_blueprint import _unload_test_automation as _unload_test_automation
from .test_mode_service import mode_gateway as mode_gateway
from .test_mode_service import select
from .test_s2_handover import MARKER
from .test_s2_handover import rig as rig

pytestmark = pytest.mark.usefixtures("_unload_test_automation")
AUTOMATION = "automation.smartguard_blueprint_test"


@pytest.mark.parametrize("disabled", [True, False])
@pytest.mark.parametrize("intervention", ["auto", "normal", "heating"])
async def test_morning_mode(hass, rig, disabled, intervention):
    gateway, mode, posts = rig

    async def toggle(action):
        await hass.services.async_call(
            "automation", f"turn_{action}", {"entity_id": AUTOMATION}, blocking=True
        )
        await hass.async_block_till_done()
        assert hass.states.is_state(AUTOMATION, action)

    await _trigger(hass, "select_heating")
    assert posts == [4] and hass.states.is_state(MARKER, "on")
    if disabled:
        await toggle("off")
    if intervention == "heating":
        await select(hass, mode, "normal")
        await hass.async_block_till_done()
    await select(hass, mode, intervention)
    await hass.async_block_till_done()
    assert hass.states.is_state(mode, intervention)
    if disabled:
        await toggle("on")
    before = list(posts)
    marker = hass.states.get(MARKER).state
    await _trigger(hass, "return_auto")
    print("MATRIX", intervention, disabled, marker, before, list(posts), gateway.mode)
    assert posts == before
    assert gateway.mode == {"auto": 0, "normal": 1, "heating": 4}[intervention]
    assert marker == "off"
