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
    HeatingCircuit,
)

if TYPE_CHECKING:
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

    def publish_mode(self, actual: int | None) -> None:
        """Publish a readback without resetting the poll timer or other availability."""
        self._mode_revision += 1
        self.data = self.data.copy()
        key = HK60_SELECTED_MODE_DATA_POINT.key
        if actual is None:
            self.data.pop(key, None)
        else:
            self.data[key] = actual
        self.async_update_listeners()

    async def _async_update_data(self) -> SmartGuardSnapshot:
        """Fetch the latest verified datapoints."""
        try:
            revision = self._mode_revision
            data = await self.client.async_read_all(self.serial_number, self.circuit)
            if revision != self._mode_revision:
                # An older in-flight poll cannot undo a newer readback.
                key = HK60_SELECTED_MODE_DATA_POINT.key
                data.pop(key, None)
                if key in self.data:
                    data[key] = self.data[key]
            return data
        except SmartGuardError as err:
            raise UpdateFailed("SmartGuard communication failed") from err
