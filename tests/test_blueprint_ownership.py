"""Correlate delayed confirmations with the action that requested them."""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component

from .conftest import TEST_GLOBAL_DEVICE_ID, TEST_SNAPSHOT
from .test_blueprint import (
    BLUEPRINT_INPUTS,
    _setup_automation,
    _substitute_blueprint,
    _trigger,
)
from .test_blueprint import _unload_test_automation as _unload_test_automation

pytestmark = pytest.mark.usefixtures("_unload_test_automation")


@pytest.fixture
async def notices(hass):
    assert await async_setup_component(hass, "persistent_notification", {})
    messages = {}

    async def create(call):
        messages[call.data["notification_id"]] = call.data["message"]

    async def dismiss(call):
        messages.pop(call.data["notification_id"], None)

    hass.services.async_register("persistent_notification", "create", create)
    hass.services.async_register("persistent_notification", "dismiss", dismiss)
    return messages


@pytest.mark.parametrize("own", [True, False])
async def test_delayed_confirmation_context(hass, notices, own):
    issued = asyncio.Event()
    writes = await _setup_automation(hass, confirm_write=False, issued=issued)
    task = hass.async_create_task(_trigger(hass, "select_heating"))
    async with asyncio.timeout(3):
        await issued.wait()
    await asyncio.sleep(0.05)
    assert hass.states.is_state(BLUEPRINT_INPUTS["override_helper"], "off")
    hass.states.async_set(
        BLUEPRINT_INPUTS["mode_select"],
        "heating",
        context=writes[0].context if own else None,
    )
    await task
    assert hass.states.is_state(
        BLUEPRINT_INPUTS["override_helper"], "on" if own else "off"
    )
    assert bool(notices) is not own
    if not own:
        await _trigger(hass, "return_auto")
        assert len(writes) == 1


@pytest.mark.parametrize("morning", [True, False])
async def test_failed_service_leaves_visible_notice(hass, notices, morning):
    writes = await _setup_automation(
        hass, mode="heating" if morning else "auto", owned=morning, fail_write=True
    )
    await _trigger(hass, "return_auto" if morning else "select_heating")
    assert len(writes) == 1
    assert len(notices) == 1
    assert hass.states.is_state(
        BLUEPRINT_INPUTS["override_helper"], "on" if morning else "off"
    )


async def test_loaded_select_with_deferred_refresh(
    hass, notices, config_entry, mock_api
):
    """Exercise select.select_option with a loaded platform and delayed poll."""
    await hass.async_start()
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    entity_id = er.async_get(hass).async_get_entity_id(
        "select",
        config_entry.domain,
        f"{TEST_GLOBAL_DEVICE_ID}_hk60_selected_mode_select",
    )
    assert entity_id and hass.states.is_state(entity_id, "auto")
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
    hass.states.async_set(BLUEPRINT_INPUTS["operating_status"], "cooling")
    hass.states.async_set(
        BLUEPRINT_INPUTS["indoor_temperature"], "23", {"unit_of_measurement": "°C"}
    )
    automation = _substitute_blueprint({**BLUEPRINT_INPUTS, "mode_select": entity_id})
    automation.update(alias="SmartGuard blueprint test", id="smartguard_blueprint_test")
    assert await async_setup_component(hass, "automation", {"automation": [automation]})
    await hass.async_block_till_done()
    coordinator = config_entry.runtime_data.coordinator
    mock_api["set_mode"].return_value = 4

    async def defer():
        hass.loop.call_later(
            0.05,
            coordinator.async_set_updated_data,
            {**TEST_SNAPSHOT, "hk60_selected_mode": 4},
        )

    try:
        with patch.object(
            coordinator, "async_request_refresh", AsyncMock(side_effect=defer)
        ):
            await _trigger(hass, "select_heating")
            await asyncio.sleep(0.1)
        mock_api["set_mode"].assert_awaited_once()
        assert hass.states.is_state(entity_id, "heating")
        assert hass.states.is_state(BLUEPRINT_INPUTS["override_helper"], "on")
        assert not notices
    finally:
        assert await hass.config_entries.async_unload(config_entry.entry_id)


async def test_unavailable_morning_retains_marker_and_warns(hass, notices):
    writes = await _setup_automation(hass, mode="unavailable", owned=True)
    await _trigger(hass, "return_auto")
    assert not writes and len(notices) == 1
    assert hass.states.is_state(BLUEPRINT_INPUTS["override_helper"], "on")
