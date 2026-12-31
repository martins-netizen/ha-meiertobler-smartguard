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
        identity: SmartGuardIdentity,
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
        self._identity = identity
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

    async def _async_mode_target_ready(self) -> bool:
        """Recheck the original target after an invalid mode or failed poll."""
        current = self.data_or_none
        if self.last_update_success and (
            current is None or HK60_SELECTED_MODE_DATA_POINT.key in current
        ):
            return True
        try:
            await self.client.async_require_hk60(self._identity)
        except SmartGuardError:
            return False
        return True

    async def _async_update_data(self) -> SmartGuardSnapshot:
        """Fetch the latest verified datapoints."""
        initial = self.data_or_none
        key = HK60_SELECTED_MODE_DATA_POINT.key
        revision = self._mode_revision

        async def before_hk60_mode() -> bool:
            """Order this poll at the start of its own 5004 request."""
            nonlocal revision
            revision = self._mode_revision
            return (
                await self._async_mode_target_ready()
                and revision == self._mode_revision
            )

        try:
            data = await self.client.async_read_all(
                self._identity.serial_number,
                self.circuit,
                before_hk60_mode=before_hk60_mode,
            )
        except SmartGuardError as err:
            raise UpdateFailed("SmartGuard communication failed") from err

        if revision != self._mode_revision:
            # A publication during or after this GET wins over its late result.
            data.pop(key, None)
            if key in self.data:
                data[key] = self.data[key]
        elif self.circuit == HeatingCircuit.HK60:
            value = data.get(key)
            if (
                type(value) is not int
                or value not in HK60_SELECTED_MODE_TO_VALUE.values()
            ):
                data.pop(key, None)

        # HA compares the final snapshot with the one at refresh start. If a
        # service published an intermediate mode, entities may still show it.
        # Notify only for the round trip HA skips, without resetting the timer.
        if (
            self.last_update_success
            and self.data is not initial
            and data == initial
            and data != self.data
        ):
            self.data = data
            self.async_update_listeners()
        return data
