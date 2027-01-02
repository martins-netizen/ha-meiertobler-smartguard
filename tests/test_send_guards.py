"""Check authorization across the actual S1 lock and final 5004 preflight."""

import asyncio
from unittest.mock import patch

import pytest

from .test_blueprint import BLUEPRINT_INPUTS, _at
from .test_blueprint import _unload_test_automation as _unload_test_automation
from .test_mode_service import mode_gateway as mode_gateway
from .test_s2_handover import MARKER
from .test_s2_handover import rig as rig

pytestmark = pytest.mark.usefixtures("_unload_test_automation")
NIGHT = "2026-12-31T22:00:00+00:00"
MORNING = "2027-01-01T05:00:00+00:00"


async def _intervene(hass, coordinator, gateway, change, morning):
    async def toggle(entity, action):
        await hass.services.async_call(
            "input_boolean", action, {"entity_id": entity}, blocking=True
        )

    if change == "none":
        return
    if change.startswith("enable"):
        await toggle(BLUEPRINT_INPUTS["enable_helper"], "turn_off")
        if change == "enable_round_trip":
            await toggle(BLUEPRINT_INPUTS["enable_helper"], "turn_on")
    elif change.startswith("marker"):
        await toggle(MARKER, "turn_off" if morning else "turn_on")
        if change == "marker_round_trip":
            await toggle(MARKER, "turn_on" if morning else "turn_off")
    elif change in ("disabled", "reenabled"):
        await hass.services.async_call(
            "automation",
            "turn_off",
            {
                "entity_id": "automation.smartguard_blueprint_test",
                "stop_actions": False,
            },
            blocking=True,
        )
        if change == "reenabled":
            await hass.services.async_call(
                "automation",
                "turn_on",
                {"entity_id": "automation.smartguard_blueprint_test"},
                blocking=True,
            )
    elif change == "cooling_ended":
        hass.states.async_set(BLUEPRINT_INPUTS["operating_status"], "heating")
    elif change == "mode_round_trip":
        # A local HA poll can observe the device changing twice while an
        # outstanding GET still holds the original, plausible source value.
        for code in (1, 4 if morning else 0):
            gateway.mode = code
            coordinator.publish_mode(code)
    else:
        assert change in ("too_warm", "wrong_unit")
        hass.states.async_set(
            BLUEPRINT_INPUTS["indoor_temperature"],
            "26" if change == "too_warm" else "23",
            {"unit_of_measurement": "°C" if change == "too_warm" else "°F"},
        )


@pytest.mark.parametrize("stage", ["lock", "preflight"])
@pytest.mark.parametrize(
    ("morning", "change"),
    [
        (False, "none"),
        (False, "disabled"),
        (False, "reenabled"),
        (False, "enable_off"),
        (False, "enable_round_trip"),
        (False, "marker_on"),
        (False, "cooling_ended"),
        (False, "too_warm"),
        (False, "wrong_unit"),
        (False, "mode_round_trip"),
        (True, "none"),
        (True, "disabled"),
        (True, "reenabled"),
        (True, "marker_off"),
        (True, "marker_round_trip"),
        (True, "mode_round_trip"),
    ],
)
async def test_permission_until_post(
    hass, rig, config_entry, freezer, stage, morning, change
):
    """A temporary loss of authority invalidates this particular timer run."""
    gateway, mode_id, posts = rig
    if morning:
        await _at(hass, freezer, NIGHT)
        assert posts == [4] and hass.states.is_state(MARKER, "on")
    client = config_entry.runtime_data.client
    lock = client._write_lock
    acquire = lock.acquire
    read_mode = client._async_read_mode
    reached = asyncio.Event()
    resume = asyncio.Event()

    async def wait_for_lock():
        reached.set()
        return await acquire()

    async def wait_for_mode(*args, **kwargs):
        mode = await read_mode(*args, **kwargs)
        if not reached.is_set():
            reached.set()
            await resume.wait()
        return mode

    if stage == "lock":
        await acquire()
        boundary = patch.object(lock, "acquire", wait_for_lock)
    else:
        boundary = patch.object(client, "_async_read_mode", wait_for_mode)

    with boundary:
        scheduled = hass.async_create_task(
            _at(hass, freezer, MORNING if morning else NIGHT)
        )
        try:
            await asyncio.wait_for(reached.wait(), timeout=5)
            assert lock.locked()
            assert posts == ([4] if morning else [])
            await _intervene(
                hass, config_entry.runtime_data.coordinator, gateway, change, morning
            )
        finally:
            if stage == "lock":
                lock.release()
            resume.set()
            await scheduled

    allowed = change == "none"
    expected = ([4] if morning else []) + ([0 if morning else 4] if allowed else [])
    assert posts == expected
    heating = morning != allowed
    assert gateway.mode == (4 if heating else 0)
    assert hass.states.is_state(mode_id, "heating" if heating else "auto")
    assert not lock.locked()
