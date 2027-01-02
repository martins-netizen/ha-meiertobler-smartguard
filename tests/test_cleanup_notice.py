"""Scope SmartGuard cleanup warnings to their individual notification episode."""

from unittest.mock import patch

import pytest
from homeassistant.components import persistent_notification as pn
from homeassistant.components.persistent_notification.helpers import (
    _async_get_or_create_notifications,
)

from .test_blueprint import _setup_automation, _trigger
from .test_blueprint import _unload_test_automation as _unload_test_automation
from .test_blueprint_reload import MARKER, MODE
from .test_night_continuity import _bind

pytestmark = pytest.mark.usefixtures("_unload_test_automation")


async def _revoke(hass, *, skip=False, late=False):
    original = hass.services.async_call

    async def intercept(registry, domain, service, *args, **kwargs):
        if (domain, service) == ("input_boolean", "turn_off"):
            return None
        if (domain, service) == ("persistent_notification", "create"):
            if skip:
                return None
            if late:
                await original(
                    "input_boolean", "turn_off", {"entity_id": MARKER}, blocking=True
                )
        return await original(domain, service, *args, **kwargs)

    with patch.object(type(hass.services), "async_call", intercept):
        hass.states.async_set(MODE, "normal")
        await hass.async_block_till_done()


@pytest.mark.parametrize("case", ["own", "replaced", "user_dismissed", "delayed_off"])
async def test_reconcile_only_original_warning(hass, case):
    """Confirmed off must only retire the exact warning this incident created."""
    writes = await _setup_automation(hass, mode="heating", restore_owned=True)
    notices = _async_get_or_create_notifications(hass)
    await _revoke(hass)
    assert len(notices) == 1
    owned = next(iter(notices))
    assert owned.endswith("_cleanup")
    pn.async_create(hass, "Foreign warning", notification_id="other_cleanup")
    pn.async_create(
        hass, "Unconfirmed", notification_id="smartguard_" + MARKER.replace(".", "_")
    )
    if case == "replaced":
        pn.async_create(hass, "Newer warning", notification_id=owned)
    elif case == "user_dismissed":
        pn.async_dismiss(hass, owned)
        pn.async_create(hass, "Newer warning", notification_id=owned)
    hass.states.async_set(MODE, "unknown")
    await hass.async_block_till_done()
    assert owned in notices
    if case == "delayed_off":
        await hass.services.async_call(
            "input_boolean", "turn_off", {"entity_id": MARKER}, blocking=True
        )
    else:
        hass.states.async_set(MODE, "heating")
    await hass.async_block_till_done()
    assert not writes
    assert hass.states.is_state(MARKER, "off")
    expected = {"Foreign warning", "Unconfirmed"}
    if case in ("replaced", "user_dismissed"):
        expected.add("Newer warning")
    assert {n["message"] for n in notices.values()} == expected


@pytest.mark.parametrize("late", [True, False])
async def test_late_off_or_missing_alert_service(hass, late):
    """Handle off during creation and a call that never creates a notice."""
    writes = await _setup_automation(hass, mode="heating", restore_owned=True)
    notices = _async_get_or_create_notifications(hass)
    await _revoke(hass, skip=not late, late=late)
    assert not notices
    if not late:
        assert hass.states.is_state(MARKER, "on")
        hass.states.async_set(MODE, "unknown")
        await _revoke(hass)
        assert len(notices) == 1
        await _trigger(hass, "return_auto")
    assert hass.states.is_state(MARKER, "off")
    assert not notices and not writes


@pytest.mark.parametrize("reload", [None, True, False])
async def test_warning_after_recovery_and_next_night(hass, reload):
    """The old cleanup warning must not survive a confirmed recovery."""
    writes = await _setup_automation(hass)
    notices = _async_get_or_create_notifications(hass)
    await _trigger(hass, "select_heating")
    await _revoke(hass)
    assert len(notices) == 1 and hass.states.is_state(MARKER, "on")
    if reload is not None:
        await _bind(hass, reload, False)
        await _bind(hass, reload, True)
    else:
        await _trigger(hass, "return_auto")
    assert not notices and hass.states.is_state(MARKER, "off")
    hass.states.async_set(MODE, "auto")
    await hass.async_block_till_done()
    await _trigger(hass, "select_heating")
    await _trigger(hass, "return_auto")
    assert [c.data["option"] for c in writes] == ["heating", "heating", "auto"]
    assert not notices and hass.states.is_state(MARKER, "off")
