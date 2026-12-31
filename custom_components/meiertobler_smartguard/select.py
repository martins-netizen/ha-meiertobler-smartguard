"""Select entities for SmartGuard."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api import (
    SmartGuardError,
    SmartGuardModeError,
    SmartGuardWriteNotSentError,
    SmartGuardWriteRejectedError,
)
from .const import (
    DOMAIN,
    HK60_MODE_SELECT_KEY,
    HK60_SELECTED_MODE_DATA_POINT,
    HK60_SELECTED_MODE_OPTIONS,
    HK60_SELECTED_MODE_TO_VALUE,
    HeatingCircuit,
)
from .data import SmartGuardConfigEntry
from .entity import SmartGuardEntity

_VALUE_TO_OPTION = {
    value: option for option, value in HK60_SELECTED_MODE_TO_VALUE.items()
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SmartGuardConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the verified HK60 operating-mode select."""
    if entry.runtime_data.coordinator.circuit == HeatingCircuit.HK60:
        async_add_entities([SmartGuardModeSelect(entry)])


class SmartGuardModeSelect(SmartGuardEntity, SelectEntity):
    """Select the requested HK60 operating mode with readback verification."""

    _attr_translation_key = "hk60_selected_mode"

    def __init__(self, entry: SmartGuardConfigEntry) -> None:
        super().__init__(entry, HK60_MODE_SELECT_KEY)
        self._attr_options = list(HK60_SELECTED_MODE_OPTIONS)
        self._client = entry.runtime_data.client
        self._identity = entry.runtime_data.identity

    @property
    def current_option(self) -> str | None:
        """Return the current option held in coordinator memory."""
        value = self.coordinator.data.get(HK60_SELECTED_MODE_DATA_POINT.key)
        if isinstance(value, bool) or not isinstance(value, int):
            return None
        return _VALUE_TO_OPTION.get(value)

    @property
    def available(self) -> bool:
        """Require a known mode as well as a successful coordinator update."""
        return super().available and self.current_option is not None

    async def async_select_option(self, option: str) -> None:
        """Write an allowed option, verify it, and refresh all entities."""
        if option not in HK60_SELECTED_MODE_TO_VALUE:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="invalid_mode",
                translation_placeholders={"option": option},
            )

        current = self.current_option
        if current is None:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="write_failed")
        try:
            actual = await self._client.async_set_hk60_selected_mode(
                self._identity,
                HK60_SELECTED_MODE_TO_VALUE[option],
                expected=HK60_SELECTED_MODE_TO_VALUE[current],
            )
        except SmartGuardModeError as err:
            self.coordinator.publish_mode(
                err.actual, recheck=self._identity if err.actual is None else None
            )
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key=err.reason
            ) from err
        except SmartGuardWriteNotSentError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="mode_not_sent"
            ) from err
        except SmartGuardError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key=(
                    "mode_rejected"
                    if isinstance(err, SmartGuardWriteRejectedError)
                    else "write_failed"
                ),
            ) from err

        self.coordinator.publish_mode(actual)
        await self.coordinator.async_request_refresh()
