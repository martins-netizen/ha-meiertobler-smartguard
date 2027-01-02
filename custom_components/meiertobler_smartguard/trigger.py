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
from homeassistant.helpers.trigger import TriggerActionType, TriggerInfo
from homeassistant.helpers.typing import ConfigType
from homeassistant.util.hass_dict import HassKey

from .binding import EntityKey, NightBinding
from .cleanup import resolve_warning
from .const import DOMAIN, HK60_SELECTED_MODE_OPTIONS
from .night import REQUESTS, WATCHES, NightWatch

_OTHER_MODES = frozenset(HK60_SELECTED_MODE_OPTIONS) - {"heating"}

# While detached, a callback only tracks continuity. None means it was lost.
# A missing key permits the initial restored marker check.
_PAUSED: HassKey[dict[tuple[str, str], CALLBACK_TYPE | None]] = HassKey(
    "meiertobler_smartguard_night_paused"
)

_HISTORY: HassKey[dict[tuple[str, str], NightBinding]] = HassKey(
    "meiertobler_smartguard_night_history"
)

# A partial overlap can consume the old observer while its marker is still
# on. Remember the displaced row independently until an off reattachment.
_RETIRED: HassKey[set[EntityKey]] = HassKey("meiertobler_smartguard_retired_markers")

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
    binding = watch.binding
    hass.data.setdefault(_HISTORY, {})[key] = binding
    if (
        binding.conflict
        or watch.pending
        or watch.needs_claim
        or hass.states.is_state(binding.names[1], STATE_OFF)
    ):
        pauses[key] = None
        return

    @callback
    def changed(event: Event[EventStateChangedData]) -> None:
        """Stop listening as soon as this pair loses its right to return."""
        new = event.data["new_state"]
        if new is None:
            return
        mode, marker = binding.names[:2]
        if (event.data["entity_id"] == mode and new.state in _OTHER_MODES) or (
            event.data["entity_id"] == marker and new.state == STATE_OFF
        ):
            pauses[key] = None
            unsubscribe()

    unsubscribe = binding.listen(hass, changed)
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
    variables = trigger_info.get("variables") or {}
    enable = variables.get("night_enable")
    names = (*key, enable) if isinstance(enable, str) else key
    binding = NightBinding.capture(hass, names)
    # The alias can detect an edit of all three inputs. It never grants ownership.
    binding.alias = trigger_info.get("name")
    watch = watches.setdefault(key, NightWatch(binding))
    binding = watch.binding
    pauses = hass.data.setdefault(_PAUSED, {})
    history = hass.data.setdefault(_HISTORY, {})
    retired = hass.data.setdefault(_RETIRED, set())
    for previous, old in list(history.items()):
        if not binding.overlaps(old):
            continue
        history.pop(previous)
        stop = pauses.pop(previous)
        if stop is not None:
            stop()
        else:
            watch.needs_claim = True
        if old.keys[1] != binding.keys[1]:
            retired.add(old.keys[1])
        if old.keys != binding.keys or old.conflict:
            # Never carry the old claim across a changed association, even back
            # to the original target. Reattach with the marker off to start over.
            watch.needs_claim = True
            if not hass.states.is_state(marker, STATE_OFF):
                binding.conflict = True
        else:
            binding.device = old.device
    if binding.keys[1] in retired:
        watch.needs_claim = True
        if hass.states.is_state(marker, STATE_OFF):
            retired.remove(binding.keys[1])
        else:
            binding.conflict = True
    for active in watches.values():
        if active is not watch and binding.overlaps(active.binding):
            active.binding.conflict = binding.conflict = True
    if watch.attachments:
        binding.conflict = True
    watch.attachments += 1
    binding.current(hass)  # Capture the loaded device before any scheduled run.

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
        if hass.states.is_state(binding.names[1], STATE_OFF):
            resolve_warning(hass, binding.names[0], binding.names[1])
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
        if event.data["entity_id"] == binding.names[0]:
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
            observe(hass.states.get(binding.names[0]))

    @callback
    def registered(event: Event) -> None:
        """A helper can restore before the turn-off service is registered."""
        if (
            event.data[ATTR_DOMAIN] == "input_boolean"
            and event.data[ATTR_SERVICE] == SERVICE_TURN_OFF
        ):
            reconcile()

    unsubscribe = binding.listen(hass, changed)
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
