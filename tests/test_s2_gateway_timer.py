"""A restored marker must not claim a subsequent manual change to Heating."""

import json
from unittest.mock import patch

import pytest
from homeassistant.core import State
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component

from custom_components.meiertobler_smartguard.const import DOMAIN

from .conftest import TEST_GLOBAL_DEVICE_ID
from .ha_helpers import mock_restore_cache
from .test_api import FakeResponse
from .test_blueprint import BLUEPRINT_INPUTS, _at, _substitute_blueprint
from .test_blueprint import _unload_test_automation as _unload_test_automation
from .test_mode_poll import MODE
from .test_mode_poll import poll as poll

pytestmark = pytest.mark.usefixtures("_unload_test_automation")


@pytest.mark.parametrize("start_first", [False, True])
@pytest.mark.parametrize("gap", [False, True])
async def test_delayed_ack_does_not_override_manual_heating(
    hass, poll, start_first, gap, freezer
):
    """A pending cleanup vetoes morning Auto even without a fresh state event."""
    await hass.config.async_set_time_zone("UTC")
    freezer.move_to("2027-01-01T05:59:55+00:00")
    session, coordinator, mode_id, _ = poll
    marker = BLUEPRINT_INPUTS["override_helper"]
    if start_first:
        await hass.async_start()
    status_id = er.async_get(hass).async_get_entity_id(
        "sensor", DOMAIN, f"{TEST_GLOBAL_DEVICE_ID}_hk60_operating_status"
    )
    assert status_id
    assert await async_setup_component(hass, "persistent_notification", {})
    session.routes[MODE] = FakeResponse(200, {"value": 4})
    await coordinator.async_refresh()
    assert hass.states.is_state(mode_id, "heating")
    mock_restore_cache(hass, [State(marker, "on")])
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
    hass.states.async_set(
        BLUEPRINT_INPUTS["indoor_temperature"], "23", {"unit_of_measurement": "°C"}
    )
    automation = _substitute_blueprint(
        {**BLUEPRINT_INPUTS, "mode_select": mode_id, "operating_status": status_id}
    )
    automation.update(alias="SmartGuard blueprint test", id="smartguard_blueprint_test")
    assert await async_setup_component(hass, "automation", {"automation": [automation]})
    if not start_first:
        await hass.async_start()
    await hass.async_block_till_done()
    calls = []
    direct = []
    blocked = []
    original = hass.services.async_call

    def post(url, **kw):
        assert url.path == MODE
        requested_mode = json.loads(kw["data"])["value"]
        calls.append(requested_mode)
        session.routes[MODE] = FakeResponse(200, {"value": requested_mode})
        return FakeResponse(204, None)

    async def withhold_off(registry, domain, service, *args, **kwargs):
        if gap and domain == "input_boolean" and service == "turn_off":
            blocked.append(service)
            return None
        return await original(domain, service, *args, **kwargs)

    with patch.object(session, "post", post):
        assert hass.states.is_state(marker, "on")
        with patch.object(type(hass.services), "async_call", withhold_off):
            session.routes[MODE] = FakeResponse(200, {"value": 1})
            await coordinator.async_refresh()
            await hass.async_block_till_done()
            assert hass.states.is_state(mode_id, "normal")
            await hass.services.async_call(
                "select",
                "select_option",
                {"entity_id": mode_id, "option": "heating"},
                blocking=True,
            )
            await hass.async_block_till_done()
            assert calls == [4]
            assert hass.states.is_state(mode_id, "heating")
        night = (hass.states.get(marker).state, hass.states.get(mode_id).state)
        automation = hass.data["automation"].get_entity(
            "automation.smartguard_blueprint_test"
        )
        assert automation is not None
        with patch.object(
            automation, "async_trigger", wraps=automation.async_trigger
        ) as fired:
            await _at(hass, freezer, "2027-01-01T06:00:00+00:00")
            direct = [
                x.args[0]["trigger"]["id"]
                for x in fired.call_args_list
                if x.args and "trigger" in x.args[0]
            ]
            assert "return_auto" in direct
        morning = (hass.states.get(marker).state, hass.states.get(mode_id).state)
        print(
            "REAL SELECT", start_first, gap, len(blocked), night, calls, morning, direct
        )
        assert calls == [4]
        assert hass.states.is_state(mode_id, "heating")
