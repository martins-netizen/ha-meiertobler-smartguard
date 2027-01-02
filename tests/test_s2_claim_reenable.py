"""Keep a real turn_on call waiting across a manual intervention and a re-enable."""

import pytest

from .test_blueprint import _trigger
from .test_blueprint import _unload_test_automation as _unload_test_automation
from .test_blueprint_reload import AUTOMATION, MARKER
from .test_mode_service import mode_gateway as mode_gateway
from .test_mode_service import select
from .test_s2_handover import during_service
from .test_s2_handover import rig as rig

pytestmark = pytest.mark.usefixtures("_unload_test_automation")


@pytest.mark.parametrize("reattach", [False, True])
async def test_ongoing_ack_after_reenable(hass, rig, reattach):
    gateway, mode, posts = rig

    async def manual():
        await select(hass, mode, "normal")
        await select(hass, mode, "heating")
        assert posts == [4, 1, 4]
        assert hass.states.is_state(mode, "heating")
        if reattach:
            await hass.services.async_call(
                "automation",
                "turn_off",
                {"entity_id": AUTOMATION, "stop_actions": False},
                blocking=True,
            )
            assert hass.states.is_state(AUTOMATION, "off")
            await hass.services.async_call(
                "automation", "turn_on", {"entity_id": AUTOMATION}, blocking=True
            )
            assert hass.states.is_state(AUTOMATION, "on")
        assert hass.states.is_state(MARKER, "off")

    await during_service(hass, "select_heating", "input_boolean", "turn_on", manual)
    marker_at_return = hass.states.get(MARKER).state
    await _trigger(hass, "return_auto")
    print("HANDOFF", reattach, marker_at_return, posts, gateway.mode)
    assert posts == [4, 1, 4] and gateway.mode == 4
