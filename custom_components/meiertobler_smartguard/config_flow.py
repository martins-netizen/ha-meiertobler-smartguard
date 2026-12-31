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
    CONF_READ_ONLY,
    DOMAIN,
    ENUM_STATES,
    MODEL,
    HeatingCircuit,
)
from .data import is_read_only
from .entity import _circuit_display_name
from .holiday_flow import SmartGuardHolidayOptionsFlow

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class _DiscoveredGateway:
    """Hold the identity and readable circuits from the submitted address."""

    host: str
    client: SmartGuardApiClient
    identity: SmartGuardIdentity
    circuits: dict[HeatingCircuit, str | None]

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
    _previous_read_only: bool | None = None
    _read_only = False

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
        if self._previous_read_only is None:
            self._previous_read_only = entry is not None and is_read_only(entry)
            self._read_only = self._previous_read_only
        if user_input is None:
            return self._show_host_form(
                step_id, entry.data[CONF_HOST] if entry is not None else None
            )

        self._read_only = user_input.get(CONF_READ_ONLY, self._read_only) is not False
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

        try:
            circuits = await client.async_discover_heating_circuits(
                identity.serial_number
            )
        except Exception as err:
            return self._show_host_form(step_id, host, {"base": _validation_error(err)})
        if not circuits:
            return self._show_host_form(step_id, host, {"base": "no_heating_circuit"})

        self._gateway = _DiscoveredGateway(host, client, identity, circuits)
        if len(circuits) == 1:
            return await self.async_step_confirm_heating_circuit()
        return await self.async_step_heating_circuit()

    def _show_host_form(
        self,
        step_id: str,
        host: str | None,
        errors: dict[str, str] | None = None,
    ) -> ConfigFlowResult:
        """Return the initial form with the current address prefilled."""
        schema = probatio.Schema(
            {
                probatio.Required(CONF_HOST): TextSelector(),
                probatio.Required(CONF_READ_ONLY, default=self._read_only): BooleanSelector(),
            }
        )
        return self.async_show_form(
            step_id=step_id,
            data_schema=self.add_suggested_values_to_schema(
                schema, {CONF_HOST: host} if host is not None else None
            ),
            errors=errors,
            last_step=False,
        )

    async def async_step_confirm_heating_circuit(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm the only circuit that passed discovery."""
        circuit = next(iter(self._gateway.circuits))
        errors: dict[str, str] = {}
        if user_input is not None:
            result = await self._async_save_circuit(circuit)
            if not isinstance(result, str):
                return result
            errors["base"] = result

        return self.async_show_form(
            step_id="confirm_heating_circuit",
            description_placeholders={
                "circuit": self._gateway.circuit_display_name(circuit)
            },
            errors=errors,
            last_step=True,
        )

    async def async_step_heating_circuit(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Choose among the circuits that passed discovery."""
        entry = (
            self._get_reconfigure_entry()
            if self.source == SOURCE_RECONFIGURE
            else None
        )
        suggested = (
            entry.data.get(CONF_HEATING_CIRCUIT, HeatingCircuit.HK60.value)
            if entry is not None
            else None
        )
        errors: dict[str, str] = {}
        if user_input is not None:
            circuit = HeatingCircuit(user_input[CONF_HEATING_CIRCUIT])
            result = await self._async_save_circuit(circuit)
            if not isinstance(result, str):
                return result
            errors["base"] = result
            suggested = circuit.value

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
            data_schema=self.add_suggested_values_to_schema(
                schema,
                {CONF_HEATING_CIRCUIT: suggested}
                if isinstance(suggested, str) and suggested in self._gateway.circuits
                else None,
            ),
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

        data: dict[str, Any] = {
            CONF_HOST: gateway.host,
            CONF_HEATING_CIRCUIT: circuit.value,
        }
        if self._read_only:
            data[CONF_READ_ONLY] = True
        if self.source == SOURCE_RECONFIGURE:
            self._abort_if_unique_id_mismatch(reason="wrong_device")
            if is_read_only(self._get_reconfigure_entry()) != self._previous_read_only:
                return self.async_abort(reason="access_changed")
            if CONF_READ_ONLY in self._get_reconfigure_entry().data:
                data[CONF_READ_ONLY] = self._read_only
            return self.async_update_reload_and_abort(
                self._get_reconfigure_entry(), data_updates=data
            )
        self._abort_if_unique_id_configured()
        return self.async_create_entry(title=MODEL, data=data)
