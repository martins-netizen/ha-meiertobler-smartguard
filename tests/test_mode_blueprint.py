"""Exercise the actual night blueprint with a loaded SmartGuard select."""

import json
from unittest.mock import patch

import pytest
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component

from custom_components.meiertobler_smartguard.const import DOMAIN

from .conftest import TEST_GLOBAL_DEVICE_ID
from .test_api import FakeResponse
from .test_blueprint import BLUEPRINT_INPUTS, _substitute_blueprint, _trigger
from .test_blueprint import _unload_test_automation as _unload_test_automation
from .test_mode_poll import MODE, POINTS
from .test_mode_poll import poll as poll
from .test_mode_recovery import hold_poll_before_mode
from .test_mode_service import select

pytestmark = pytest.mark.usefixtures("_unload_test_automation")


@pytest.mark.parametrize("change_flow", [False, True])
async def test_no_night_ownership_after_intermediate_auto(hass, poll, change_flow):
    """Heating was already selected. An interim Auto must not claim it."""
    session, coordinator, mode_id, sensor_id = poll
    marker = BLUEPRINT_INPUTS["override_helper"]
    await hass.async_start()
    status_id = er.async_get(hass).async_get_entity_id(
        "sensor", DOMAIN, f"{TEST_GLOBAL_DEVICE_ID}_hk60_operating_status"
    )
    assert status_id
    assert await async_setup_component(hass, "persistent_notification", {})
    session.routes[f"{POINTS}/5003"] = FakeResponse(200, {"value": 2})
    session.routes[MODE] = FakeResponse(200, {"value": 4})
    await coordinator.async_refresh()
    assert hass.states.is_state(mode_id, "heating")
    assert await async_setup_component(
        hass,
        "input_boolean",
        {
            "input_boolean": {
                "smartguard_night_heating": {"initial": True},
                "smartguard_night_heating_owned": {"initial": False},
            }
        },
    )
    assert hass.states.is_state(status_id, "cooling")
    hass.states.async_set(
        BLUEPRINT_INPUTS["indoor_temperature"], "23", {"unit_of_measurement": "°C"}
    )
    automation = _substitute_blueprint(
        {**BLUEPRINT_INPUTS, "mode_select": mode_id, "operating_status": status_id}
    )
    automation.update(alias="SmartGuard blueprint test", id="smartguard_blueprint_test")
    assert await async_setup_component(hass, "automation", {"automation": [automation]})
    await hass.async_block_till_done()
    calls = []

    def post(url, **kw):
        assert url.path == MODE
        requested_mode = json.loads(kw["data"])["value"]
        calls.append(requested_mode)
        session.routes[MODE] = FakeResponse(200, {"value": requested_mode})
        return FakeResponse(204, None)

    # Capture every attempted write. No real HTTP is used.
    with patch.object(session, "post", post):
        initial = coordinator.data.copy()
        if change_flow:
            session.routes[f"{POINTS}/1001"] = FakeResponse(200, {"value": 27.5})
        async with hold_poll_before_mode(hass, session, coordinator):
            session.routes[MODE] = FakeResponse(200, {"value": 0})
            with pytest.raises(HomeAssistantError) as err:
                await select(hass, mode_id, "normal")
            assert err.value.translation_key == "mode_conflict"
            assert hass.states.is_state(mode_id, "auto")
            session.routes[MODE] = FakeResponse(200, {"value": 4})
        assert coordinator.data["hk60_selected_mode"] == 4
        assert (initial == coordinator.data) == (not change_flow)

        def state():
            return tuple(
                hass.states.get(key).state for key in (mode_id, sensor_id, marker)
            )

        before = state()
        assert not calls and hass.states.is_state(marker, "off")
        assert hass.states.is_state(status_id, "cooling")
        session.calls.clear()
        await _trigger(hass, "select_heating")
        night = state()
        await _trigger(hass, "return_auto")
        morning = state()
        assert calls == []
        assert before == night == morning == ("heating", "heating", "off")
        assert not session.calls
