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
from .test_blueprint import BLUEPRINT_INPUTS, _substitute_blueprint, _trigger
from .test_blueprint import _unload_test_automation as _unload_test_automation
from .test_mode_poll import MODE
from .test_mode_poll import poll as poll

pytestmark = pytest.mark.usefixtures("_unload_test_automation")


@pytest.mark.parametrize(
    "path",
    [
        "normal_at_setup",
        "normal_seen_later",
        "owned_heating",
        "manual_after_reenable",
        "manual_ha_service",
    ],
)
@pytest.mark.parametrize("start_first", [False, True])
async def test_restored_ownership_with_real_select(hass, poll, path, start_first):
    """Normal is observed either before or after the automation attaches."""
    session, coordinator, mode_id, _sensor_id = poll
    mode_at_setup = 1 if path in ("normal_at_setup", "manual_ha_service") else 4
    marker = BLUEPRINT_INPUTS["override_helper"]
    if start_first:
        await hass.async_start()
    status_id = er.async_get(hass).async_get_entity_id(
        "sensor", DOMAIN, f"{TEST_GLOBAL_DEVICE_ID}_hk60_operating_status"
    )
    assert status_id
    assert await async_setup_component(hass, "persistent_notification", {})
    session.routes[MODE] = FakeResponse(200, {"value": mode_at_setup})
    await coordinator.async_refresh()
    assert hass.states.is_state(mode_id, "heating" if mode_at_setup == 4 else "normal")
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

    def post(url, **kw):
        assert url.path == MODE
        requested_mode = json.loads(kw["data"])["value"]
        calls.append(requested_mode)
        session.routes[MODE] = FakeResponse(200, {"value": requested_mode})
        return FakeResponse(204, None)

    with patch.object(session, "post", post):
        recent = (hass.states.get(marker).state, hass.states.get(mode_id).state)

        async def toggle(action):
            await hass.services.async_call(
                "automation",
                action,
                {"entity_id": "automation.smartguard_blueprint_test"},
                blocking=True,
            )
            await hass.async_block_till_done()

        if path == "manual_after_reenable":
            await toggle("turn_off")
        if path in ("normal_seen_later", "manual_after_reenable"):
            session.routes[MODE] = FakeResponse(200, {"value": 1})
            await coordinator.async_refresh()
            await hass.async_block_till_done()
        if path == "manual_after_reenable":
            await toggle("turn_on")
        before = (hass.states.get(marker).state, hass.states.get(mode_id).state)
        if path == "manual_ha_service":
            await hass.services.async_call(
                "select",
                "select_option",
                {"entity_id": mode_id, "option": "heating"},
                blocking=True,
            )
            await hass.async_block_till_done()
            assert calls == [4]
        elif path != "owned_heating":
            session.routes[MODE] = FakeResponse(200, {"value": 4})
            await coordinator.async_refresh()
            await hass.async_block_till_done()
        assert hass.states.is_state(mode_id, "heating")
        night = (hass.states.get(marker).state, hass.states.get(mode_id).state)
        await _trigger(hass, "return_auto")
        morning = (hass.states.get(marker).state, hass.states.get(mode_id).state)
        assert recent == (
            ("off", "normal") if mode_at_setup == 1 else ("on", "heating")
        )
        assert before == (
            ("on", "heating") if path == "owned_heating" else ("off", "normal")
        )
        assert night == ("on" if path == "owned_heating" else "off", "heating")
        if path == "owned_heating":
            assert calls == [0] and morning == ("off", "auto")
        else:
            assert calls == ([4] if path == "manual_ha_service" else [])
            assert morning == ("off", "heating")
