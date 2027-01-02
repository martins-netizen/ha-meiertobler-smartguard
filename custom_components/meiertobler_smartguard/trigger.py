"""Tell the night blueprint when a restored ownership marker is stale."""

from __future__ import annotations

import probatio
from homeassistant.const import (
    ATTR_DOMAIN,
    ATTR_SERVICE,
    CONF_PLATFORM,
    EVENT_SERVICE_REGISTERED,
    SERVICE_TURN_OFF,
    STATE_OFF,
    STATE_ON,
)
from homeassistant.core import (
    CALLBACK_TYPE,
    Event,
    EventStateChangedData,
    HassJob,
    HomeAssistant,
    State,
    callback,
)
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.trigger import TriggerActionType, TriggerInfo
from homeassistant.helpers.typing import ConfigType
from homeassistant.util.hass_dict import HassKey

from .const import DOMAIN, HK60_SELECTED_MODE_OPTIONS
from .night import REQUESTS, WATCHES, NightWatch

_OTHER_MODES = frozenset(HK60_SELECTED_MODE_OPTIONS) - {"heating"}

# Retain only unresolved vetoes across automation reloads. Never retain requests.
_REVOKED: HassKey[set[tuple[str, str]]] = HassKey("meiertobler_smartguard_revoked")

TRIGGER_SCHEMA = cv.TRIGGER_BASE_SCHEMA.extend(
    {
        probatio.Required(CONF_PLATFORM): DOMAIN,
        probatio.Required("mode_select"): cv.entity_domain("select"),
        probatio.Required("override_helper"): cv.entity_domain("input_boolean"),
    }
)


async def async_attach_trigger(
    hass: HomeAssistant,
    config: ConfigType,
    action: TriggerActionType,
    trigger_info: TriggerInfo,
) -> CALLBACK_TYPE:
    """Remember a different selection until this automation can clear its marker."""
    mode = config["mode_select"]
    marker = config["override_helper"]
    job = HassJob(action)
    watches = hass.data.setdefault(WATCHES, {})
    key = (mode, marker)
    # Duplicate attachments must neither replace a veto nor grant ownership.
    revoked = hass.data.setdefault(_REVOKED, set())
    watch = watches.setdefault(key, NightWatch(pending=key in revoked))
    revoked.discard(key)
    watch.attachments += 1

    @callback
    def reconcile() -> None:
        """Notify the blueprint only when its existing helper can be cleared."""
        if (
            watch.pending
            and hass.states.is_state(marker, STATE_ON)
            and (current := hass.states.get(mode)) is not None
            and current.state in HK60_SELECTED_MODE_OPTIONS
            and hass.services.has_service("input_boolean", SERVICE_TURN_OFF)
        ):
            # Only an observed off resets pending, even if the action fails.
            hass.async_run_hass_job(
                job, {"trigger": {**trigger_info["trigger_data"], "platform": DOMAIN}}
            )

    @callback
    def observe(selection: State | None) -> None:
        """Unknown states cannot establish or undo a known contradiction."""
        if hass.states.is_state(marker, STATE_OFF):
            watch.pending = False
        elif selection is not None and selection.state in _OTHER_MODES:
            watch.pending = True
        reconcile()

    @callback
    def changed(event: Event[EventStateChangedData]) -> None:
        """Use the event value even if a second change is already in flight."""
        new = event.data["new_state"]
        if event.data["entity_id"] == mode:
            old = event.data["old_state"]
            if old is None or new is None or old.state != new.state:
                watch.changes += 1
            observe(new)
        elif new is not None and new.state == STATE_ON:
            if watch.claiming is not None:
                # An off marker can conceal a change while turn_on is in flight.
                if (watch.changes, new.context.id) != watch.claiming or (
                    new.context.id not in hass.data[REQUESTS]
                ):
                    watch.pending = True
                watch.claiming = None
            reconcile()
        else:
            observe(hass.states.get(mode))

    @callback
    def registered(event: Event) -> None:
        """A helper can restore before the turn-off service is registered."""
        if (
            event.data[ATTR_DOMAIN] == "input_boolean"
            and event.data[ATTR_SERVICE] == SERVICE_TURN_OFF
        ):
            reconcile()

    unsubscribe = async_track_state_change_event(hass, [mode, marker], changed)
    unregister = hass.bus.async_listen(EVENT_SERVICE_REGISTERED, registered)
    observe(hass.states.get(mode))

    @callback
    def detach() -> None:
        watch.attachments -= 1
        if not watch.attachments:
            watches.pop(key)
            if watch.pending or watch.claiming is not None:
                revoked.add(key)
        unsubscribe()
        unregister()

    return detach
