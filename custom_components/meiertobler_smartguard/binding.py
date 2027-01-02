"""Track the registry identities behind a night switch across automation reloads."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.core import (
    CALLBACK_TYPE,
    Event,
    EventStateChangedData,
    HomeAssistant,
    callback,
)
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import (
    async_track_entity_registry_updated_event,
    async_track_state_change_event,
)

from .api import SmartGuardIdentity
from .const import DOMAIN, HK60_MODE_SELECT_KEY, HeatingCircuit
from .data import SmartGuardRuntimeData

type EntityKey = tuple[str, ...]


def entity_key(hass: HomeAssistant, entity_id: str) -> EntityKey:
    """Keep the registry row and its source, independently of its editable name."""
    entry = er.async_get(hass).async_get(entity_id)
    if entry is None:
        return ("state", entity_id)
    return (
        entry.id,
        entry.platform,
        entry.unique_id,
        entry.config_entry_id or "",
        entry.device_id or "",
    )


@dataclass(slots=True)
class NightBinding:
    """One attachment's configured addresses and the entities they denoted."""

    configured: tuple[str, ...]
    names: tuple[str, ...]
    keys: tuple[EntityKey, ...]
    alias: str | None = None
    conflict: bool = False
    device: SmartGuardIdentity | None = None

    @classmethod
    def capture(cls, hass: HomeAssistant, names: tuple[str, ...]) -> NightBinding:
        return cls(names, names, tuple(entity_key(hass, name) for name in names))

    def overlaps(self, other: NightBinding) -> bool:
        """A previous name reused for a different row is also a conflict."""
        return bool(
            (self.alias is not None and self.alias == other.alias)
            or set(self.keys) & set(other.keys)
            or set(self.configured) & set(other.configured)
        )

    def current(self, hass: HomeAssistant) -> bool:
        """Verify registry ownership and the same loaded HK60 at each checkpoint."""
        if (
            self.conflict
            or len(set(self.names)) != len(self.names)
            or self.names != self.configured
            or self.keys != tuple(entity_key(hass, name) for name in self.configured)
        ):
            return False
        target = self.keys[0]
        if target[0] == "state":
            # State-only observations cannot authorize a registered SmartGuard Select.
            return not hass.config_entries.async_entries(DOMAIN)
        entry = hass.config_entries.async_get_entry(target[3])
        runtime = getattr(entry, "runtime_data", None)
        if not (
            isinstance(runtime, SmartGuardRuntimeData)
            and len(self.keys) == 3
            and all(helper[0] != "state" for helper in self.keys[1:])
            and target[1] == DOMAIN
            and target[2] == runtime.entity_unique_id(HK60_MODE_SELECT_KEY)
            and runtime.coordinator.circuit == HeatingCircuit.HK60
        ):
            return False
        if self.device is None:
            self.device = runtime.identity
        self.conflict = self.device != runtime.identity
        return not self.conflict

    @callback
    def listen(
        self,
        hass: HomeAssistant,
        observe: Callable[[Event[EventStateChangedData]], None],
    ) -> CALLBACK_TYPE:
        """Follow registry renames even while the automation has no live action."""
        unsubscribe: CALLBACK_TYPE

        @callback
        def subscribe() -> CALLBACK_TYPE:
            states = async_track_state_change_event(hass, self.names[:2], observe)
            registry = async_track_entity_registry_updated_event(
                hass, self.names, updated
            )

            @callback
            def stop() -> None:
                registry()
                states()

            return stop

        @callback
        def updated(event: Event[er.EventEntityRegistryUpdatedData]) -> None:
            nonlocal unsubscribe
            data = event.data
            name = data["entity_id"]
            old = (
                data.get("old_entity_id", name) if data["action"] == "update" else name
            )
            index = self.names.index(old)
            key = entity_key(hass, name)
            if key != self.keys[index]:
                if (
                    data["action"] == "create"
                    and self.keys[index][0] == "state"
                    and not hass.states.get(name)
                ):
                    # A helper may first be registered after the startup trigger.
                    self.keys = (*self.keys[:index], key, *self.keys[index + 1 :])
                else:
                    self.conflict = True
            if old != name:
                self.names = (*self.names[:index], name, *self.names[index + 1 :])
                unsubscribe()
                unsubscribe = subscribe()

        unsubscribe = subscribe()
        return lambda: unsubscribe()
