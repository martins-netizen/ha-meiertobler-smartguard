"""Runtime data types for SmartGuard config entries."""

from __future__ import annotations

from dataclasses import dataclass, field

from homeassistant.config_entries import ConfigEntry

from .api import SmartGuardApiClient, SmartGuardIdentity, SmartGuardVersions
from .const import CONF_READ_ONLY
from .coordinator import SmartGuardCoordinator


@dataclass(slots=True)
class SmartGuardRuntimeData:
    """Runtime objects owned by one config entry."""

    client: SmartGuardApiClient
    coordinator: SmartGuardCoordinator
    identity: SmartGuardIdentity
    versions: SmartGuardVersions = field(default_factory=SmartGuardVersions)

    def entity_unique_id(self, key: str) -> str:
        """Return the registry identifier for this gateway and entity key."""
        return f"{self.identity.global_device_id}_{key}"


type SmartGuardConfigEntry = ConfigEntry[SmartGuardRuntimeData]


def is_read_only(entry: SmartGuardConfigEntry) -> bool:
    """Preserve legacy entries and fail closed on invalid stored values."""
    return entry.data.get(CONF_READ_ONLY, False) is not False
