"""Independent S2 regression cases. HA services run against the in-memory S1 gateway."""

import asyncio
import json
from unittest.mock import patch

import pytest
from homeassistant.components.persistent_notification.helpers import (
    _async_get_or_create_notifications,
)
from homeassistant.setup import async_setup_component

from .test_blueprint import BLUEPRINT_INPUTS, _at, _substitute_blueprint, _trigger
from .test_blueprint import _unload_test_automation as _unload_test_automation
from .test_mode_service import mode_gateway as mode_gateway
from .test_mode_service import select

pytestmark = pytest.mark.usefixtures("_unload_test_automation")
MARKER = BLUEPRINT_INPUTS["override_helper"]


@pytest.fixture
async def rig(hass, mode_gateway, request):
    gateway, mode = mode_gateway
    await hass.config.async_set_time_zone("Europe/Zurich")
    if "freezer" in request.fixturenames:
        request.getfixturevalue("freezer").move_to("2026-12-31T21:59:00+00:00")
    await hass.async_start()
    assert await async_setup_component(hass, "persistent_notification", {})
    assert await async_setup_component(
        hass,
        "input_boolean",
        {
            "input_boolean": {
                "smartguard_night_heating": {"initial": True},
                "smartguard_night_heating_owned": {},
            }
        },
    )
    hass.states.async_set(BLUEPRINT_INPUTS["operating_status"], "cooling")
    hass.states.async_set(
        BLUEPRINT_INPUTS["indoor_temperature"], "23", {"unit_of_measurement": "°C"}
    )
    automation = _substitute_blueprint({**BLUEPRINT_INPUTS, "mode_select": mode})
    automation.update(alias="SmartGuard blueprint test", id="smartguard_blueprint_test")
    assert await async_setup_component(hass, "automation", {"automation": [automation]})
    await hass.async_block_till_done()
    assert hass.states.is_state(MARKER, "off")
    assert hass.states.is_state(mode, "auto")
    posts = []
    post = gateway.post

    def record(url, **kw):
        posts.append(json.loads(kw["data"])["value"])
        return post(url, **kw)

    with patch.object(gateway, "post", record):
        yield gateway, mode, posts


async def during_service(
    hass, trigger_id, target_domain, target_service, intervening_action
):
    """Insert an independent confirmed HA change at an asynchronous boundary."""
    waiting, resume = asyncio.Event(), asyncio.Event()
    original = hass.services.async_call

    async def hold(registry, domain, service, *args, **kwargs):
        if (domain, service) == (
            target_domain,
            target_service,
        ) and not waiting.is_set():
            waiting.set()
            await resume.wait()
        return await original(domain, service, *args, **kwargs)

    with patch.object(type(hass.services), "async_call", hold):
        task = hass.async_create_task(_trigger(hass, trigger_id))
        try:
            await asyncio.wait_for(waiting.wait(), 6)
            await intervening_action()
        finally:
            resume.set()
            await task


@pytest.mark.parametrize("when", ["during", "after"])
async def test_normal_during_acquisition(hass, rig, when):
    """A different selection before or after turn_on invalidates the claim."""
    gateway, mode, posts = rig

    async def manual_normal():
        assert hass.states.is_state(mode, "heating")
        await select(hass, mode, "normal")
        assert hass.states.is_state(mode, "normal")

    if when == "during":
        await during_service(
            hass, "select_heating", "input_boolean", "turn_on", manual_normal
        )
    else:
        await _trigger(hass, "select_heating")
        assert hass.states.is_state(MARKER, "on")
        await manual_normal()
        await hass.async_block_till_done()
    before = hass.states.get(MARKER).state
    assert posts == [4, 1]
    await select(hass, mode, "heating")
    await hass.async_block_till_done()
    assert posts == [4, 1, 4]
    await _trigger(hass, "return_auto")
    print("ACQUIRE", when, before, posts, gateway.mode)
    assert posts == [4, 1, 4]
    assert gateway.mode == 4


@pytest.mark.parametrize("phase", ["night", "morning"])
@pytest.mark.parametrize("when", ["before", "during"])
async def test_change_before_dispatch(hass, rig, phase, when):
    """S1 must not turn a new, confirmed Normal into the blueprint's source mode."""
    gateway, mode, posts = rig
    if phase == "morning":
        await _trigger(hass, "select_heating")
        assert posts == [4] and hass.states.is_state(MARKER, "on")
    trigger = "return_auto" if phase == "morning" else "select_heating"

    async def manual_normal():
        await select(hass, mode, "normal")
        assert hass.states.is_state(mode, "normal") and gateway.mode == 1

    if when == "during":
        await during_service(
            hass, trigger, "persistent_notification", "create", manual_normal
        )
    else:
        await manual_normal()
        await hass.async_block_till_done()
        await _trigger(hass, trigger)
    print("DISPATCH", phase, when, posts, gateway.mode)
    assert posts == ([4, 1] if phase == "morning" else [1])
    assert gateway.mode == 1


@pytest.mark.parametrize("fail_count", [0, 1, 2])
async def test_scheduled_return_without_ack(hass, rig, freezer, fail_count):
    """The actual morning timer cannot rely on an unacknowledged marker."""
    gateway, mode, posts = rig
    await _at(hass, freezer, "2026-12-31T22:00:00+00:00")
    assert posts == [4] and hass.states.is_state(MARKER, "on")
    original = hass.services.async_call
    failures = []

    async def withhold(registry, domain, service, *args, **kwargs):
        if (domain, service) == ("input_boolean", "turn_off") and len(
            failures
        ) < fail_count:
            failures.append(service)
            return None
        return await original(domain, service, *args, **kwargs)

    with patch.object(type(hass.services), "async_call", withhold):
        await select(hass, mode, "normal")
        await hass.async_block_till_done()
        await select(hass, mode, "heating")
        await hass.async_block_till_done()
        assert posts == [4, 1, 4]
    before = hass.states.get(MARKER).state
    await _at(hass, freezer, "2027-01-01T05:00:00+00:00")
    print(
        "SCHEDULED",
        fail_count,
        len(failures),
        before,
        posts,
        gateway.mode,
        len(_async_get_or_create_notifications(hass)),
    )
    assert posts == [4, 1, 4]
    assert gateway.mode == 4
