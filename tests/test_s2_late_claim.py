"""A late answer from an earlier, unconfirmed turn_on should not grant ownership."""

from unittest.mock import patch

import pytest
from homeassistant.components.persistent_notification.helpers import (
    _async_get_or_create_notifications,
)

from .test_blueprint import _setup_automation, _trigger
from .test_blueprint import _unload_test_automation as _unload_test_automation
from .test_blueprint_reload import AUTOMATION, MARKER, MODE, _reload

pytestmark = pytest.mark.usefixtures("_unload_test_automation")


@pytest.mark.parametrize("cycle", ["stable", "reenable", "reload"])
async def test_late_ack_after_reattach(hass, cycle):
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
    await hass.async_block_till_done()
    hass.states.async_set(MODE, "heating")
    await hass.async_block_till_done()
    if cycle == "reload":
        await _reload(hass, False)
        await _reload(hass, True)
    if cycle == "reenable":
        for action in ("turn_off", "turn_on"):
            await original(
                "automation", action, {"entity_id": AUTOMATION}, blocking=True
            )
            await hass.async_block_till_done()
    assert hass.states.is_state(MARKER, "off")
    await original(
        "input_boolean",
        "turn_on",
        {"entity_id": MARKER},
        context=held[0],
        blocking=True,
    )
    await hass.async_block_till_done()
    marker_at_return = hass.states.get(MARKER).state
    await _trigger(hass, "return_auto")
    print(cycle, marker_at_return, [call.data["option"] for call in writes])
    assert [call.data["option"] for call in writes] == ["heating"]
