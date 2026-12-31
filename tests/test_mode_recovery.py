"""Exercise mode publication and recovery with the loaded HA integration."""

import asyncio
from contextlib import asynccontextmanager

import pytest
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.exceptions import HomeAssistantError

from .test_api import FakeResponse
from .test_mode_poll import CONFIG, DEVICE, IDENTITY, MODE, POINTS
from .test_mode_poll import poll as poll
from .test_mode_service import select


@asynccontextmanager
async def hold_poll_before_mode(hass, session, coordinator):
    """Pause at 5003 so the service finishes before the poll reads 5004."""
    paused, resume = asyncio.Event(), asyncio.Event()

    class Hold(FakeResponse):
        async def json(self, **kwargs):
            paused.set()
            await resume.wait()
            return await super().json(**kwargs)

    path = f"{POINTS}/5003"
    original = session.routes[path]
    session.routes[path] = Hold(200, original._payload)
    task = hass.async_create_task(coordinator.async_refresh())
    try:
        await asyncio.wait_for(paused.wait(), 5)
        yield
    finally:
        session.routes[path] = original
        resume.set()
        await task
    await hass.async_block_till_done()


@pytest.mark.parametrize("preflight", [5, 6])
@pytest.mark.parametrize(("final", "change_flow"), [(0, False), (0, True), (1, False)])
async def test_publish_final_mode_once(hass, poll, preflight, final, change_flow):
    """HA must see the last mode even if the snapshot returns to its start."""
    session, coordinator, mode, sensor = poll
    initial = coordinator.data.copy()
    interval = coordinator.update_interval
    published = []

    def observe():
        published.append(coordinator.data.get("hk60_selected_mode"))

    remove = coordinator.async_add_listener(observe)
    try:
        if change_flow:
            session.routes[f"{POINTS}/1001"] = FakeResponse(200, {"value": 27.5})
        async with hold_poll_before_mode(hass, session, coordinator):
            session.routes[MODE] = FakeResponse(200, {"value": preflight})
            with pytest.raises(HomeAssistantError) as err:
                await select(hass, mode, "heating")
            assert err.value.translation_key == (
                "mode_conflict" if preflight == 5 else "write_failed"
            )
            for entity in (mode, sensor):
                assert hass.states.is_state(
                    entity, "cooling" if preflight == 5 else STATE_UNAVAILABLE
                )
            session.routes[MODE] = FakeResponse(200, {"value": final})

        assert (initial == coordinator.data) == (final == 0 and not change_flow)
        assert len(session.calls) == 51 + 3 + (2 if preflight == 6 else 0)
        for attempt in range(3):
            if attempt:
                session.calls.clear()
                await coordinator.async_refresh()
                assert len(session.calls) == 51
            assert coordinator.last_update_success
            assert coordinator.update_interval == interval
            assert coordinator.data["hk60_selected_mode"] == final
            assert published == [5 if preflight == 5 else None, final]
            for entity in (mode, sensor):
                assert hass.states.is_state(entity, "auto" if final == 0 else "normal")
    finally:
        remove()


@pytest.mark.parametrize("source", ["poll", "service"])
@pytest.mark.parametrize(
    ("path", "defect"),
    [
        (IDENTITY, {**DEVICE, "globalDeviceId": "replacement"}),
        (IDENTITY, {**DEVICE, "serialNumber": "replacement"}),
        (IDENTITY, {**DEVICE, "deviceType": 1002}),
        (CONFIG, {"enabled": False}),
    ],
)
async def test_recovery_requires_original_active_target(
    hass, poll, source, path, defect
):
    """A plausible number alone cannot restore a previously invalid mode."""
    session, coordinator, mode, sensor = poll
    session.routes[MODE] = FakeResponse(200, {"value": 6})
    if source == "service":
        with pytest.raises(HomeAssistantError):
            await select(hass, mode, "heating")
    else:
        await coordinator.async_refresh()
        assert len(session.calls) == 51
    for entity in (mode, sensor):
        assert hass.states.is_state(entity, STATE_UNAVAILABLE)

    backup = session.routes[path]
    session.routes[path] = FakeResponse(200, defect)
    session.routes[MODE] = FakeResponse(200, {"value": 1})
    for _ in range(2):
        session.calls.clear()
        await coordinator.async_refresh()
        assert coordinator.last_update_success
        assert coordinator.data["hk60_flow_temperature"] == 25.0
        for entity in (mode, sensor):
            assert hass.states.is_state(entity, STATE_UNAVAILABLE)
        assert sum(url.endswith(IDENTITY) for _, url, _ in session.calls) == 1
        assert not any(url.endswith(MODE) for _, url, _ in session.calls)

    session.routes[path] = backup
    session.routes[MODE] = FakeResponse(200, {"value": 0})
    for budget in (53, 51):
        session.calls.clear()
        await coordinator.async_refresh()
        assert len(session.calls) == budget
        for entity in (mode, sensor):
            assert hass.states.is_state(entity, "auto")


async def test_malformed_poll_cannot_bypass_recovery(hass, poll):
    """An aborted refresh must also recheck the target on recovery."""
    session, coordinator, mode, sensor = poll
    session.routes[MODE] = FakeResponse(200, {"value": True})
    await coordinator.async_refresh()
    assert not coordinator.last_update_success
    session.routes[MODE] = FakeResponse(200, {"value": 1})
    session.routes[IDENTITY] = FakeResponse(200, {**DEVICE, "serialNumber": "other"})
    await coordinator.async_refresh()
    assert coordinator.last_update_success
    for entity in (mode, sensor):
        assert hass.states.is_state(entity, STATE_UNAVAILABLE)
    session.routes[IDENTITY] = FakeResponse(200, DEVICE)
    await coordinator.async_refresh()
    for entity in (mode, sensor):
        assert hass.states.is_state(entity, "normal")
