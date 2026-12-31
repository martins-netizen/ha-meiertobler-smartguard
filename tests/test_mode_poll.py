"""Order the actual 5004 reads against a real HA select service call."""

import asyncio
from unittest.mock import patch

import pytest
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

from custom_components.meiertobler_smartguard.const import DOMAIN, HK60_MODE_SELECT_KEY

from .conftest import TEST_GLOBAL_DEVICE_ID
from .test_api import FakeResponse
from .test_mode_service import select
from .test_operating_readings import PREFIX, RoutedSession

IDENTITY = "/api/v1/system/device/identity"
CONFIG = f"{PREFIX}/1/2/config"
POINTS = f"{PREFIX}/1/2/datapoints"
MODE = f"{POINTS}/5004"
DEVICE = {
    "globalDeviceId": TEST_GLOBAL_DEVICE_ID,
    "serialNumber": PREFIX.split("/")[-1],
    "deviceType": 1001,
}


@pytest.fixture
async def poll(hass, config_entry):
    session = RoutedSession()
    session.routes[IDENTITY] = FakeResponse(200, DEVICE)
    session.routes["/api/v1/system/device/versions"] = FakeResponse(200, {})
    with patch(
        "homeassistant.helpers.aiohttp_client.async_get_clientsession",
        return_value=session,
    ):
        assert await hass.config_entries.async_setup(config_entry.entry_id)
        await hass.async_block_till_done()
    registry = er.async_get(hass)

    def entity(domain, key):
        entity_id = registry.async_get_entity_id(
            domain, DOMAIN, f"{TEST_GLOBAL_DEVICE_ID}_{key}"
        )
        assert entity_id
        return entity_id

    mode = entity("select", HK60_MODE_SELECT_KEY)
    sensor = entity("sensor", "hk60_selected_mode")
    assert hass.states.is_state(mode, "auto")
    session.calls.clear()
    yield session, config_entry.runtime_data.coordinator, mode, sensor
    assert all(method == "GET" for method, _, _ in session.calls)
    assert await hass.config_entries.async_unload(config_entry.entry_id)


@pytest.mark.parametrize(
    ("pause", "expected"), [(5003, "normal"), (5004, "cooling"), (5005, "cooling")]
)
async def test_mode_read_order(hass, poll, pause, expected):
    """Only a poll that starts its 5004 read after the conflict can supersede it."""
    session, coordinator, mode, sensor = poll
    started, resume = asyncio.Event(), asyncio.Event()

    class HeldReply(FakeResponse):
        async def json(self, **kwargs):
            started.set()
            await resume.wait()
            return await super().json(**kwargs)

    path = f"{POINTS}/{pause}"
    session.routes[path] = HeldReply(200, session.routes[path]._payload)
    session.routes[f"{POINTS}/1001"] = FakeResponse(200, {"value": 27.5})
    task = hass.async_create_task(coordinator.async_refresh())
    try:
        await asyncio.wait_for(started.wait(), 5)
        session.routes[MODE] = FakeResponse(200, {"value": 5})
        with pytest.raises(HomeAssistantError) as error:
            await select(hass, mode, "heating")
        assert error.value.translation_key == "mode_conflict"
        assert hass.states.is_state(mode, "cooling")
        session.routes[MODE] = FakeResponse(200, {"value": 1})
    finally:
        resume.set()
        await task

    assert coordinator.last_update_success
    assert coordinator.data["hk60_flow_temperature"] == 27.5
    assert sum(url.endswith(MODE) for _, url, _ in session.calls) == 2
    assert hass.states.is_state(mode, expected)
    assert hass.states.is_state(sensor, expected)


@pytest.mark.parametrize(
    ("path", "bad"),
    [
        (MODE, {"value": 6}),
        (MODE, {"value": True}),
        (IDENTITY, {**DEVICE, "globalDeviceId": "replacement"}),
        (IDENTITY, {**DEVICE, "serialNumber": "other"}),
        (CONFIG, {"enabled": False}),
    ],
)
async def test_preflight_invalidates_only_mode_until_recovery(hass, poll, path, bad):
    session, coordinator, mode, sensor = poll
    original = session.routes[path]
    session.routes[path] = FakeResponse(200, bad)
    before = dict(coordinator.data)
    with pytest.raises(HomeAssistantError) as error:
        await select(hass, mode, "heating")
    assert error.value.translation_key == "write_failed"
    assert hass.states.is_state(mode, STATE_UNAVAILABLE)
    assert hass.states.is_state(sensor, STATE_UNAVAILABLE)
    before.pop("hk60_selected_mode")
    assert coordinator.data == before
    assert coordinator.last_update_success

    if path != MODE:
        # A plausible value on the old path cannot restore an unverified target.
        session.routes[MODE] = FakeResponse(200, {"value": 1})
        await coordinator.async_refresh()
        assert hass.states.is_state(mode, STATE_UNAVAILABLE)
        assert hass.states.is_state(sensor, STATE_UNAVAILABLE)
    session.routes[path] = original
    session.routes[MODE] = FakeResponse(200, {"value": 4})
    await coordinator.async_refresh()
    assert coordinator.last_update_success
    assert hass.states.is_state(mode, "heating")
    assert hass.states.is_state(sensor, "heating")


async def test_recovery_requires_valid_mode_and_verified_target(hass, poll):
    """An unknown code must not silently end the identity recheck."""
    session, coordinator, mode, sensor = poll
    session.routes[MODE] = FakeResponse(200, {"value": 6})
    with pytest.raises(HomeAssistantError):
        await select(hass, mode, "heating")
    await coordinator.async_refresh()
    assert hass.states.is_state(mode, STATE_UNAVAILABLE)
    session.routes[IDENTITY] = FakeResponse(200, {**DEVICE, "serialNumber": "other"})
    session.routes[MODE] = FakeResponse(200, {"value": 1})
    await coordinator.async_refresh()
    assert hass.states.is_state(mode, STATE_UNAVAILABLE)
    assert hass.states.is_state(sensor, STATE_UNAVAILABLE)
    session.routes[IDENTITY] = FakeResponse(200, DEVICE)
    await coordinator.async_refresh()
    assert hass.states.is_state(mode, "normal")
    session.calls.clear()
    await coordinator.async_refresh()
    assert len(session.calls) == 51
    assert not any(url.endswith(IDENTITY) for _, url, _ in session.calls)


async def test_late_conflict_cannot_overwrite_a_newer_poll(hass, poll):
    """The first 5004 request here belongs to the select service."""
    session, coordinator, mode, sensor = poll
    started, resume, polling = asyncio.Event(), asyncio.Event(), asyncio.Event()

    class HeldMode(FakeResponse):
        async def json(self, **kwargs):
            started.set()
            await resume.wait()
            return await super().json(**kwargs)

    class PollStarted(FakeResponse):
        async def json(self, **kwargs):
            polling.set()
            return await super().json(**kwargs)

    session.routes[MODE] = HeldMode(200, {"value": 5})
    command = hass.async_create_task(select(hass, mode, "heating"))
    await asyncio.wait_for(started.wait(), 5)
    session.routes[MODE] = FakeResponse(200, {"value": 1})
    session.routes[f"{POINTS}/5003"] = PollStarted(200, {"value": 1})
    refresh = hass.async_create_task(coordinator.async_refresh())
    try:
        await asyncio.wait_for(polling.wait(), 5)
    finally:
        resume.set()
    with pytest.raises(HomeAssistantError) as error:
        await command
    assert error.value.translation_key == "mode_conflict"
    await refresh
    assert hass.states.is_state(mode, "normal")
    assert hass.states.is_state(sensor, "normal")


async def test_recovery_check_superseded_by_a_publication(hass, poll):
    session, coordinator, mode, sensor = poll
    session.routes[MODE] = FakeResponse(200, {"value": 6})
    with pytest.raises(HomeAssistantError):
        await select(hass, mode, "heating")

    class ChangedTarget(FakeResponse):
        async def json(self, **kwargs):
            coordinator.publish_mode(5)
            return await super().json(**kwargs)

    session.routes[IDENTITY] = ChangedTarget(200, DEVICE)
    session.routes[MODE] = FakeResponse(200, {"value": 1})
    session.calls.clear()
    await coordinator.async_refresh()
    assert not any(url.endswith(MODE) for _, url, _ in session.calls)
    assert hass.states.is_state(mode, "cooling")
    assert hass.states.is_state(sensor, "cooling")
