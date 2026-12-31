"""Config flow for Meier Tobler SmartGuard."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

import probatio
from homeassistant.config_entries import (
    SOURCE_RECONFIGURE,
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
)
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    BooleanSelector,
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
)

from .api import (
    SmartGuardApiClient,
    SmartGuardConnectionError,
    SmartGuardIdentity,
    SmartGuardInvalidResponseError,
    SmartGuardTimeoutError,
    SmartGuardUnsupportedDeviceError,
    normalize_host,
)
from .const import (
    CONF_HEATING_CIRCUIT,
    CONF_HOST,
    DOMAIN,
    ENUM_STATES,
    MODEL,
    HeatingCircuit,
)
from .entity import _circuit_display_name
from .holiday_flow import SmartGuardHolidayOptionsFlow

_LOGGER = logging.getLogger(__name__)
_HOST_SCHEMA = probatio.Schema({probatio.Required(CONF_HOST): TextSelector()})
_CHANGE_SCHEMA = probatio.Schema(
    {probatio.Required("confirm", default=False): BooleanSelector()}
)


def _configured_circuit(entry: ConfigEntry | None) -> HeatingCircuit | None:
    """Resolve legacy HK60 entries and allow repair of invalid saved values."""
    if entry is None:
        return None
    try:
        return HeatingCircuit(entry.data.get(CONF_HEATING_CIRCUIT, HeatingCircuit.HK60))
    except ValueError:
        return None


@dataclass(frozen=True, slots=True)
class _DiscoveredGateway:
    """Hold the identity and readable circuits from the submitted address."""

    host: str
    client: SmartGuardApiClient
    identity: SmartGuardIdentity
    circuits: dict[HeatingCircuit, str | None]
    unreadable: set[HeatingCircuit]

    def discovery_summary(self) -> dict[str, str]:
        """Describe missing slots using only technical identifiers."""
        disabled = set(HeatingCircuit) - self.circuits.keys() - self.unreadable
        return {
            "disabled": ", ".join(sorted(disabled)).upper() or "—",
            "unreadable": ", ".join(sorted(self.unreadable)).upper() or "—",
        }

    def circuit_display_name(self, circuit: HeatingCircuit) -> str:
        """Display the technical circuit and its optional local label."""
        return _circuit_display_name(circuit.value.upper(), self.circuits[circuit])


def _validation_error(error: Exception) -> str:
    """Map gateway validation failures to translated form errors."""
    if isinstance(error, (SmartGuardConnectionError, SmartGuardTimeoutError)):
        return "cannot_connect"
    if isinstance(error, SmartGuardUnsupportedDeviceError):
        return "unsupported_device"
    if isinstance(error, SmartGuardInvalidResponseError):
        return "invalid_response"
    _LOGGER.exception("Unexpected exception during SmartGuard configuration")
    return "unknown"


class SmartGuardConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a SmartGuard config flow."""

    VERSION = 1
    MINOR_VERSION = 1

    _gateway: _DiscoveredGateway
    _previous: HeatingCircuit | None
    _selected: HeatingCircuit

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: ConfigEntry,
    ) -> SmartGuardHolidayOptionsFlow:
        """Open the guided holiday editor for an existing entry."""
        return SmartGuardHolidayOptionsFlow()

    async def async_step_user(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Set up a SmartGuard gateway."""
        return await self._async_step_host(user_input)

    async def async_step_reconfigure(
        self,
        user_input: dict[str, Any] | None = None,
    ) -> ConfigFlowResult:
        """Change the address or circuit while preserving the gateway identity."""
        return await self._async_step_host(user_input, self._get_reconfigure_entry())

    async def _async_step_host(
        self,
        user_input: dict[str, Any] | None,
        entry: ConfigEntry | None = None,
    ) -> ConfigFlowResult:
        """Validate the gateway and offer its readable circuits."""
        step_id = "user" if entry is None else "reconfigure"
        if user_input is None:
            return self._show_host_form(
                step_id, entry.data[CONF_HOST] if entry is not None else None
            )

        submitted_host = user_input[CONF_HOST]
        try:
            host = normalize_host(submitted_host)
        except ValueError:
            return self._show_host_form(
                step_id, submitted_host, {CONF_HOST: "invalid_host"}
            )

        try:
            client = SmartGuardApiClient(host, async_get_clientsession(self.hass))
            identity = await client.async_get_identity()
        except Exception as err:
            return self._show_host_form(step_id, host, {"base": _validation_error(err)})

        await self.async_set_unique_id(identity.global_device_id)
        if entry is None:
            self._abort_if_unique_id_configured()
        else:
            self._abort_if_unique_id_mismatch(reason="wrong_device")

        unreadable: set[HeatingCircuit] = set()
        try:
            circuits = await client.async_discover_heating_circuits(
                identity.serial_number, unreadable=unreadable
            )
        except Exception as err:
            return self._show_host_form(step_id, host, {"base": _validation_error(err)})
        if not circuits:
            error = "circuits_unreadable" if unreadable else "no_heating_circuit"
            return self._show_host_form(step_id, host, {"base": error})

        self._gateway = _DiscoveredGateway(host, client, identity, circuits, unreadable)
        self._previous = _configured_circuit(entry)
        if len(circuits) > 1:
            return await self.async_step_heating_circuit()
        self._selected = next(iter(circuits))
        if self._previous is not None and self._previous != self._selected:
            return await self.async_step_confirm_circuit_change()
        return await self.async_step_confirm_heating_circuit()

    def _show_host_form(
        self,
        step_id: str,
        host: str | None,
        errors: dict[str, str] | None = None,
    ) -> ConfigFlowResult:
        """Return the initial form with the current address prefilled."""
        return self.async_show_form(
            step_id=step_id,
            data_schema=self.add_suggested_values_to_schema(
                _HOST_SCHEMA, {CONF_HOST: host} if host is not None else None
            ),
            errors=errors,
            last_step=False,
        )

    async def async_step_confirm_heating_circuit(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm the only circuit that passed discovery."""
        circuit = self._selected
        errors: dict[str, str] = {}
        if user_input is not None:
            result = await self._async_save_circuit(circuit)
            if not isinstance(result, str):
                return result
            errors["base"] = result

        return self.async_show_form(
            step_id="confirm_heating_circuit",
            description_placeholders={
                "circuit": self._gateway.circuit_display_name(circuit),
                **self._gateway.discovery_summary(),
            },
            errors=errors,
            last_step=True,
        )

    async def async_step_heating_circuit(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose among the circuits that passed discovery."""
        suggested = self._previous
        errors: dict[str, str] = {}
        if user_input is not None:
            circuit = HeatingCircuit(user_input[CONF_HEATING_CIRCUIT])
            if self._previous is not None and self._previous != circuit:
                self._selected = circuit
                return await self.async_step_confirm_circuit_change()
            result = await self._async_save_circuit(circuit)
            if not isinstance(result, str):
                return result
            errors["base"] = result
            suggested = circuit

        schema = probatio.Schema(
            {
                probatio.Required(CONF_HEATING_CIRCUIT): SelectSelector(
                    SelectSelectorConfig(
                        options=[
                            SelectOptionDict(
                                value=circuit.value,
                                label=self._gateway.circuit_display_name(circuit),
                            )
                            for circuit in self._gateway.circuits
                        ],
                        mode=SelectSelectorMode.DROPDOWN,
                    )
                )
            }
        )
        return self.async_show_form(
            step_id="heating_circuit",
            description_placeholders=self._gateway.discovery_summary(),
            data_schema=self.add_suggested_values_to_schema(
                schema,
                {CONF_HEATING_CIRCUIT: suggested.value}
                if suggested is not None and suggested in self._gateway.circuits
                else None,
            ),
            errors=errors,
            last_step=self._previous is None,
        )

    async def async_step_confirm_circuit_change(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Explain the loss of controls before switching an existing entry."""
        assert self._previous is not None
        errors: dict[str, str] = {}
        if user_input is not None:
            if user_input.get("confirm") is not True:
                errors["base"] = "confirm_change"
            else:
                result = await self._async_save_circuit(self._selected)
                if not isinstance(result, str):
                    return result
                errors["base"] = result

        return self.async_show_form(
            step_id="confirm_circuit_change",
            data_schema=_CHANGE_SCHEMA,
            description_placeholders={
                "previous": self._previous.value.upper(),
                "circuit": self._gateway.circuit_display_name(self._selected),
                **self._gateway.discovery_summary(),
            },
            errors=errors,
            last_step=True,
        )

    async def _async_save_circuit(
        self, circuit: HeatingCircuit
    ) -> ConfigFlowResult | str:
        """Recheck the same gateway and the chosen circuit before saving."""
        gateway = self._gateway
        try:
            identity = await gateway.client.async_get_identity()
            if identity != gateway.identity:
                return self.async_abort(reason="gateway_changed")
            circuits = await gateway.client.async_discover_heating_circuits(
                identity.serial_number
            )
            if circuit not in circuits:
                return "heating_circuit_unavailable"
            snapshot = await gateway.client.async_read_all(
                identity.serial_number, circuit
            )
        except Exception as err:
            return _validation_error(err)

        status_key = f"{circuit.value}_operating_status"
        status = snapshot.get(status_key)
        if type(status) is not int or status not in ENUM_STATES[status_key]:
            return "heating_circuit_unavailable"

        if (
            self.source == SOURCE_RECONFIGURE
            and _configured_circuit(self._get_reconfigure_entry()) != self._previous
        ):
            return self.async_abort(reason="circuit_changed")

        data = {CONF_HOST: gateway.host, CONF_HEATING_CIRCUIT: circuit.value}
        if self.source == SOURCE_RECONFIGURE:
            self._abort_if_unique_id_mismatch(reason="wrong_device")
            return self.async_update_reload_and_abort(
                self._get_reconfigure_entry(), data_updates=data
            )
        self._abort_if_unique_id_configured()
        return self.async_create_entry(title=MODEL, data=data)
