"""Data update coordinator for SmartGuard."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import TYPE_CHECKING

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import SmartGuardApiClient, SmartGuardError, SmartGuardSnapshot
from .const import (
    DEFAULT_UPDATE_INTERVAL_SECONDS,
    DOMAIN,
    HK60_SELECTED_MODE_DATA_POINT,
    HK60_SELECTED_MODE_TO_VALUE,
    HeatingCircuit,
)

if TYPE_CHECKING:
    from .api import SmartGuardIdentity
    from .data import SmartGuardConfigEntry

_LOGGER = logging.getLogger(__name__)


class SmartGuardCoordinator(DataUpdateCoordinator[SmartGuardSnapshot]):
    """Coordinate one sequential SmartGuard refresh for all entities."""

    def __init__(
        self,
        hass: HomeAssistant,
        config_entry: SmartGuardConfigEntry,
        client: SmartGuardApiClient,
        serial_number: str,
        circuit: HeatingCircuit = HeatingCircuit.HK60,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            config_entry=config_entry,
            update_interval=timedelta(seconds=DEFAULT_UPDATE_INTERVAL_SECONDS),
            always_update=False,
        )
        self.client = client
        self.serial_number = serial_number
        self.circuit = circuit
        self._mode_revision = 0
        self._unverified_target: SmartGuardIdentity | None = None

    def publish_mode(
        self, actual: int | None, *, recheck: SmartGuardIdentity | None = None
    ) -> None:
        """Publish a readback without resetting the poll timer or other availability."""
        self._mode_revision += 1
        self._unverified_target = recheck
        self.data = self.data.copy()
        key = HK60_SELECTED_MODE_DATA_POINT.key
        if actual is None:
            self.data.pop(key, None)
        else:
            self.data[key] = actual
        self.async_update_listeners()

    async def _async_update_data(self) -> SmartGuardSnapshot:
        """Fetch the latest verified datapoints."""
        revision = self._mode_revision

        async def before_hk60_mode() -> bool:
            """Order this poll at the start of its own 5004 request."""
            nonlocal revision
            revision = self._mode_revision
            if self._unverified_target is not None:
                try:
                    await self.client.async_require_hk60(self._unverified_target)
                except SmartGuardError:
                    return False
                if revision != self._mode_revision:
                    return False
            return True

        try:
            data = await self.client.async_read_all(
                self.serial_number, self.circuit, before_hk60_mode=before_hk60_mode
            )
        except SmartGuardError as err:
            raise UpdateFailed("SmartGuard communication failed") from err

        key = HK60_SELECTED_MODE_DATA_POINT.key
        if revision != self._mode_revision:
            # A publication during or after this GET wins over its late result.
            data.pop(key, None)
            if key in self.data:
                data[key] = self.data[key]
        elif self._unverified_target is not None:
            value = data.get(key)
            if type(value) is int and value in HK60_SELECTED_MODE_TO_VALUE.values():
                self._unverified_target = None
            else:
                data.pop(key, None)
        return data
