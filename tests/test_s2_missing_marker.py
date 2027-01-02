"""No live device. Drop an actual HA helper while the emulated S1 POST is pending."""

import asyncio
import json
from pathlib import Path
from unittest.mock import patch

import pytest
from homeassistant.components.persistent_notification.helpers import (
    _async_get_or_create_notifications,
)
from homeassistant.setup import async_setup_component

from .test_api import FakeResponse
from .test_blueprint import BLUEPRINT_INPUTS, _substitute_blueprint, _trigger
from .test_blueprint import _unload_test_automation as _unload_test_automation
from .test_mode_service import mode_gateway as mode_gateway

pytestmark = pytest.mark.usefixtures("_unload_test_automation")
MARKER = BLUEPRINT_INPUTS["override_helper"]


async def reload_helpers(hass, include_marker):
    path = Path(hass.config.path("configuration.yaml"))
    cfg = {"smartguard_night_heating": {"initial": True}}
    if include_marker:
        cfg["smartguard_night_heating_owned"] = {}
    await hass.async_add_executor_job(
        path.write_text, json.dumps({"input_boolean": cfg}), "utf-8"
    )
    await hass.services.async_call("input_boolean", "reload", blocking=True)
    assert (hass.states.get(MARKER) is not None) == include_marker


@pytest.mark.parametrize("remove", [False, True])
async def test_notice_if_marker_disappears_during_write(hass, mode_gateway, remove):
    gateway, mode_id = mode_gateway
    await hass.async_start()
    assert await async_setup_component(hass, "persistent_notification", {})
    notices = _async_get_or_create_notifications(hass)
    assert await async_setup_component(hass, "input_boolean", {"input_boolean": {}})
    await reload_helpers(hass, True)
    hass.states.async_set(BLUEPRINT_INPUTS["operating_status"], "cooling")
    hass.states.async_set(
        BLUEPRINT_INPUTS["indoor_temperature"], "23", {"unit_of_measurement": "°C"}
    )
    automation = _substitute_blueprint({**BLUEPRINT_INPUTS, "mode_select": mode_id})
    automation.update(alias="SmartGuard blueprint test", id="smartguard_blueprint_test")
    assert await async_setup_component(hass, "automation", {"automation": [automation]})
    await hass.async_block_till_done()

    sent = asyncio.Event()
    resume = asyncio.Event()
    original = gateway.post

    class WaitForReply(FakeResponse):
        async def __aenter__(self):
            sent.set()
            await resume.wait()
            return self

    def delay_response(url, **kwargs):
        reply = original(url, **kwargs)
        return WaitForReply(reply.status, None)

    with patch.object(gateway, "post", delay_response):
        night = hass.async_create_task(_trigger(hass, "select_heating"))
        try:
            await asyncio.wait_for(sent.wait(), timeout=4)
            assert gateway.mode == 4
            assert len(notices) == 1
            await reload_helpers(hass, not remove)
        finally:
            resume.set()
            await night
    assert gateway.events.count("POST") == 1
    assert hass.states.is_state(mode_id, "heating")
    marker = hass.states.get(MARKER)
    count = len(notices)
    print("NIGHT", remove, gateway.mode, marker and marker.state, count, gateway.events)
    if remove:
        await reload_helpers(hass, True)
        await hass.async_block_till_done()
        assert hass.states.is_state(MARKER, "off")
    await _trigger(hass, "return_auto")
    print(
        "MORNING",
        remove,
        gateway.mode,
        hass.states.get(MARKER).state,
        len(notices),
        gateway.events,
    )
    assert (count, len(notices)) == (int(remove), int(remove))
    assert gateway.events.count("POST") == (1 if remove else 2)
    assert gateway.mode == (4 if remove else 0)
