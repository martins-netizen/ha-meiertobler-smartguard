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

# While detached, a callback only tracks continuity. None means it was lost.
# A missing key permits the initial restored marker check.
_PAUSED: HassKey[dict[tuple[str, str], CALLBACK_TYPE | None]] = HassKey(
    "meiertobler_smartguard_night_paused"
)

TRIGGER_SCHEMA = cv.TRIGGER_BASE_SCHEMA.extend(
    {
        probatio.Required(CONF_PLATFORM): DOMAIN,
        probatio.Required("mode_select"): cv.entity_domain("select"),
        probatio.Required("override_helper"): cv.entity_domain("input_boolean"),
    }
)


@callback
def _pause(hass: HomeAssistant, key: tuple[str, str], watch: NightWatch) -> None:
    """Observe an existing marker without retaining the old action or request."""
    pauses = hass.data.setdefault(_PAUSED, {})
    mode, marker = key
    if watch.pending or watch.needs_claim or hass.states.is_state(marker, STATE_OFF):
        pauses[key] = None
        return

    @callback
    def changed(event: Event[EventStateChangedData]) -> None:
        """Stop listening as soon as this pair loses its right to return."""
        new = event.data["new_state"]
        if new is None:
            return
        if (event.data["entity_id"] == mode and new.state in _OTHER_MODES) or (
            event.data["entity_id"] == marker and new.state == STATE_OFF
        ):
            pauses[key] = None
            unsubscribe()

    unsubscribe = async_track_state_change_event(hass, [mode, marker], changed)
    pauses[key] = unsubscribe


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
    watch = watches.setdefault(key, NightWatch())
    pauses = hass.data.setdefault(_PAUSED, {})
    if key in pauses:
        unsubscribe_pause = pauses.pop(key)
        if unsubscribe_pause is None:
            watch.needs_claim = True
        else:
            unsubscribe_pause()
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
            watch.needs_claim = True
        elif watch.needs_claim or (
            selection is not None and selection.state in _OTHER_MODES
        ):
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
                request = hass.data[REQUESTS].get(new.context.id)
                watch.needs_claim = not (
                    (watch.changes, new.context.id) == watch.claiming
                    and request is not None
                    and request.watch is watch
                    and request.is_live()
                )
                watch.claiming = None
                if watch.needs_claim:
                    watch.pending = True
            reconcile()
        else:
            if new is not None and new.state == STATE_OFF:
                # An immediate off/on pair can already look on in hass.states.
                watch.needs_claim = True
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
            _pause(hass, key, watch)
        unsubscribe()
        unregister()

    return detach
