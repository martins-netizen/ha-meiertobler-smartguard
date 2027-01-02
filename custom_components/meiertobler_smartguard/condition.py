"""Synchronous checkpoints for the optional SmartGuard night blueprint."""

from typing import Unpack, cast

import probatio
from homeassistant.core import Context, HomeAssistant
from homeassistant.helpers.condition import (
    Condition,
    ConditionCheckParams,
    ConditionConfig,
)
from homeassistant.helpers.typing import ConfigType

from .cleanup import prepare_warning
from .const import HK60_SELECTED_MODE_OPTIONS
from .night import REQUESTS, WATCHES, start_request

_SCHEMA = probatio.Schema(
    {
        probatio.Required("options"): {
            probatio.Required("step"): probatio.In(
                (
                    "start",
                    "dispatch",
                    "claim",
                    "confirmed",
                    "cleanup",
                    "cleanup_notice",
                    "mapping",
                    "release",
                )
            ),
        }
    }
)


class NightCondition(Condition):
    """Check the attached observer and the current run of the night blueprint."""

    @classmethod
    async def async_validate_config(
        cls, hass: HomeAssistant, config: ConfigType
    ) -> ConfigType:
        """Validate the checkpoint name."""
        return cast(ConfigType, _SCHEMA(config))

    def __init__(self, hass: HomeAssistant, config: ConditionConfig) -> None:
        super().__init__(hass, config)
        assert config.options is not None
        self._step: str = config.options["step"]

    def _async_check(self, **kwargs: Unpack[ConditionCheckParams]) -> bool:
        """Only the original running automation can complete its handover."""
        variables = kwargs.get("variables") or {}
        context = variables.get("context")
        mode = variables.get("mode_select_entity")
        marker = variables.get("override_helper_entity")
        if not isinstance(mode, str) or not isinstance(marker, str):
            return False
        key = (mode, marker)
        hass = self._hass
        watch = hass.data.get(WATCHES, {}).get(key)
        if self._step == "mapping":
            return (
                watch is None
                or watch.attachments != 1
                or not watch.binding.current(hass)
            )
        if (
            watch is None
            or watch.attachments != 1
            or not isinstance(context, Context)
            or not watch.binding.current(hass)
        ):
            return False
        if self._step == "cleanup_notice":
            return not hass.states.is_state(marker, "off") and prepare_warning(
                hass, mode, marker, context.id
            )
        if self._step == "cleanup":
            state = hass.states.get(mode)
            return (
                (watch.pending or watch.needs_claim)
                and hass.states.is_state(marker, "on")
                and state is not None
                and state.state in HK60_SELECTED_MODE_OPTIONS
            )
        if self._step == "start":
            night_inputs: tuple[str, ...] = ()
            trigger = variables.get("trigger")
            if not isinstance(trigger, dict):
                return False
            if trigger.get("id") == "select_heating":
                night_inputs = tuple(
                    variables.get(field, "")
                    for field in (
                        "enable_helper_entity",
                        "operating_status_entity",
                        "indoor_temperature_entity",
                    )
                )
                if not all(night_inputs):
                    return False
            elif trigger.get("id") != "return_auto":
                return False
            return start_request(hass, context, key, watch, night_inputs)

        request = hass.data.get(REQUESTS, {}).get(context.id)
        if request is None or request.watch is not watch:
            return False
        if self._step == "dispatch":
            return request.may_send()

        if self._step == "release":
            return request.target == "auto" and request.is_live()

        # A context can survive several quick polls. Require exactly one transition.
        if watch.changes != request.changes + 1 or not hass.states.is_state(
            mode, "heating"
        ):
            return False
        if self._step == "claim":
            if not hass.states.is_state(marker, "off"):
                return False
            watch.needs_claim = True
            watch.claiming = (watch.changes, context.id)
            return True
        return (
            not watch.pending
            and not watch.needs_claim
            and hass.states.is_state(marker, "on")
        )


async def async_get_conditions(hass: HomeAssistant) -> dict[str, type[Condition]]:
    """Register the local blueprint condition."""
    return {"night_guard": NightCondition}
