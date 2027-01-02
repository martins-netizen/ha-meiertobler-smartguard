"""S2 - automation cancellation while HA dispatch and S1 are in progress."""

import asyncio
from unittest.mock import patch

import pytest

from custom_components.meiertobler_smartguard.night import REQUESTS
from custom_components.meiertobler_smartguard.select import SmartGuardModeSelect

from .test_blueprint import _trigger
from .test_blueprint import _unload_test_automation as _unload_test_automation
from .test_mode_service import mode_gateway as mode_gateway
from .test_s2_handover import MARKER
from .test_s2_handover import rig as rig

pytestmark = pytest.mark.usefixtures("_unload_test_automation")


@pytest.mark.parametrize("where", ["entity", "lock", "get"])
@pytest.mark.parametrize("cancel", [True, False, None])
async def test_stop_during_select(hass, rig, config_entry, where, cancel):
    _gw, _mode, posts = rig
    reached, release = asyncio.Event(), asyncio.Event()
    client = config_entry.runtime_data.client
    obj, method = {
        "entity": (SmartGuardModeSelect, "async_select_option"),
        "lock": (client._write_lock, "acquire"),
        "get": (client, "_async_read_mode"),
    }[where]
    real = getattr(obj, method)
    events = []

    async def slow(*args, **kwargs):
        if not reached.is_set():
            assert hass.data[REQUESTS]
            reached.set()
            try:
                await release.wait()
            finally:
                events.append(
                    (asyncio.current_task().cancelling(), len(hass.data[REQUESTS]))
                )
        return await real(*args, **kwargs)

    with patch.object(obj, method, slow):
        t = hass.async_create_task(_trigger(hass, "select_heating"))
        try:
            await asyncio.wait_for(reached.wait(), 5)
            if cancel is not None:
                task = hass.async_create_task(
                    hass.services.async_call(
                        "automation",
                        "turn_off",
                        {
                            "entity_id": "automation.smartguard_blueprint_test",
                            "stop_actions": cancel,
                        },
                        blocking=True,
                    )
                )
                await asyncio.wait([task], timeout=0.1)
        finally:
            release.set()
            try:
                await t
            except asyncio.CancelledError:
                assert cancel is True
            if cancel is not None:
                await task
    print("ABORT", where, cancel, events, posts, hass.states.get(MARKER).state)
    assert posts == ([4] if cancel is None else [])
    assert not hass.data[REQUESTS]
    assert not client._write_lock.locked()
