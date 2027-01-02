"""A failed cleanup must outlive automation reload within the same HA instance."""

from unittest.mock import patch

import pytest

from .test_blueprint import _setup_automation, _trigger
from .test_blueprint import _unload_test_automation as _unload_test_automation
from .test_blueprint_reload import AUTOMATION, MARKER, MODE, _reload

pytestmark = pytest.mark.usefixtures("_unload_test_automation")


@pytest.mark.parametrize("reload", [False, True])
async def test_open_veto_survives_reattachment(hass, reload):
    """Preserve a known contradiction through repeated source loss and reattach."""
    writes = await _setup_automation(hass, mode="heating", restore_owned=True)
    original = hass.services.async_call

    async def no_ack(registry, domain, service, *args, **kwargs):
        if (domain, service) == ("input_boolean", "turn_off"):
            return None
        return await original(domain, service, *args, **kwargs)

    with patch.object(type(hass.services), "async_call", no_ack):
        for selection in ("normal", "heating", "unavailable"):
            hass.states.async_set(MODE, selection)
            await hass.async_block_till_done()
        if reload:
            await _reload(hass, False)
            await _reload(hass, True)
        else:
            for action in ("turn_off", "turn_on"):
                await hass.services.async_call(
                    "automation", action, {"entity_id": AUTOMATION}, blocking=True
                )
                await hass.async_block_till_done()
        for selection in ("unknown", "unavailable", "heating"):
            hass.states.async_set(MODE, selection)
            await hass.async_block_till_done()
        assert hass.states.is_state(MARKER, "on")
    await _trigger(hass, "return_auto")
    assert not writes
    assert hass.states.is_state(MODE, "heating")
    assert hass.states.is_state(MARKER, "off")
