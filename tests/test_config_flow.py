"""Tests for the SmartGuard configuration flows."""

from __future__ import annotations

from collections.abc import Iterator
from unittest.mock import MagicMock, patch

import pytest
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType, InvalidData

from custom_components.meiertobler_smartguard.api import (
    SmartGuardConnectionError,
    SmartGuardIdentity,
    SmartGuardInvalidResponseError,
    SmartGuardTimeoutError,
    SmartGuardUnsupportedDeviceError,
)
from custom_components.meiertobler_smartguard.const import (
    CONF_HEATING_CIRCUIT,
    CONF_HOST,
    DOMAIN,
    MODEL,
    HeatingCircuit,
)
from tests.ha_helpers import MockConfigEntry

from .conftest import TEST_GLOBAL_DEVICE_ID, TEST_HOST, TEST_IDENTITY


@pytest.fixture
def flow_client() -> Iterator[MagicMock]:
    """Use one mocked gateway client for discovery and the final readback."""
    with (
        patch(
            "custom_components.meiertobler_smartguard.config_flow.SmartGuardApiClient",
            autospec=True,
        ) as client_class,
        patch(
            "custom_components.meiertobler_smartguard.async_setup_entry",
            return_value=True,
        ),
    ):
        client = client_class.return_value
        client.async_get_identity.return_value = TEST_IDENTITY
        client.async_discover_heating_circuits.return_value = {
            HeatingCircuit.HK50: "Radiators",
        }
        client.async_read_all.return_value = {"hk50_operating_status": 0}
        yield client


@pytest.mark.parametrize("circuit", tuple(HeatingCircuit))
async def test_user_confirms_the_only_detected_circuit(
    hass: HomeAssistant, flow_client: MagicMock, circuit: HeatingCircuit
) -> None:
    """A standby circuit is detected and is only saved after confirmation."""
    flow_client.async_discover_heating_circuits.return_value = {
        circuit: f"{circuit.value.upper()}: Radiators"
    }
    flow_client.async_read_all.return_value = {f"{circuit.value}_operating_status": 0}

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "  SMARTGUARD.LOCAL.  "}
    )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "confirm_heating_circuit"
    assert result["data_schema"] is None
    assert result["description_placeholders"] == {
        "circuit": f"{circuit.value.upper()}: Radiators",
        "unreadable": "—",
        "disabled": ", ".join(c.upper() for c in HeatingCircuit if c != circuit),
    }
    assert not hass.config_entries.async_entries(DOMAIN)
    flow_client.async_read_all.assert_not_awaited()

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == MODEL
    assert result["data"] == {
        CONF_HOST: "smartguard.local",
        CONF_HEATING_CIRCUIT: circuit.value,
    }
    assert result["result"].unique_id == TEST_GLOBAL_DEVICE_ID
    assert flow_client.async_get_identity.await_count == 2
    assert flow_client.async_discover_heating_circuits.await_count == 2
    flow_client.async_read_all.assert_awaited_once_with(
        TEST_IDENTITY.serial_number, circuit
    )
    flow_client.async_set_hk60_selected_mode.assert_not_awaited()


async def test_user_can_retry_without_a_readable_circuit(
    hass: HomeAssistant, flow_client: MagicMock
) -> None:
    """Discovery survives an empty result and repeats when the user retries."""
    flow_client.async_discover_heating_circuits.side_effect = (
        {},
        {HeatingCircuit.HK70: None},
        {HeatingCircuit.HK70: None},
    )
    flow_client.async_read_all.return_value = {"hk70_operating_status": 1}
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_USER},
        data={CONF_HOST: TEST_HOST},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == {"base": "no_heating_circuit"}
    assert not hass.config_entries.async_entries(DOMAIN)

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: TEST_HOST}
    )
    assert result["description_placeholders"] == {
        "circuit": "HK70",
        "unreadable": "—",
        "disabled": "HK50, HK60",
    }

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_HEATING_CIRCUIT] == "hk70"


async def test_user_selects_from_readable_circuits(
    hass: HomeAssistant, flow_client: MagicMock
) -> None:
    """Only discovered options are offered and a new entry has no default."""
    flow_client.async_discover_heating_circuits.return_value = {
        HeatingCircuit.HK50: "Radiators",
        HeatingCircuit.HK70: None,
    }
    flow_client.async_read_all.return_value = {"hk70_operating_status": 2}
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_USER},
        data={CONF_HOST: TEST_HOST},
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "heating_circuit"
    ((marker, selector),) = result["data_schema"].schema.items()
    assert marker.description is None
    assert selector.config["options"] == [
        {"value": "hk50", "label": "HK50: Radiators"},
        {"value": "hk70", "label": "HK70"},
    ]

    with pytest.raises(InvalidData):
        await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_HEATING_CIRCUIT: "hk60"}
        )
    flow_client.async_read_all.assert_not_awaited()

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HEATING_CIRCUIT: "hk70"}
    )

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_HEATING_CIRCUIT] == "hk70"
    flow_client.async_read_all.assert_awaited_once_with(
        TEST_IDENTITY.serial_number, HeatingCircuit.HK70
    )


async def test_confirmation_rejects_a_changed_gateway(
    hass: HomeAssistant, flow_client: MagicMock
) -> None:
    """A different gateway response cannot be accepted from a stale form."""
    flow_client.async_get_identity.side_effect = (
        TEST_IDENTITY,
        SmartGuardIdentity(TEST_GLOBAL_DEVICE_ID, "other-serial", "1001"),
    )
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_USER},
        data={CONF_HOST: TEST_HOST},
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "gateway_changed"
    assert not hass.config_entries.async_entries(DOMAIN)
    flow_client.async_read_all.assert_not_awaited()


async def test_confirmation_rechecks_that_the_discovered_circuit_stays_available(
    hass: HomeAssistant, flow_client: MagicMock
) -> None:
    """A disabled or missing circuit never silently falls back to another one."""
    flow_client.async_discover_heating_circuits.side_effect = (
        {HeatingCircuit.HK50: None},
        {HeatingCircuit.HK60: None},
    )
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_USER},
        data={CONF_HOST: TEST_HOST},
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "confirm_heating_circuit"
    assert result["description_placeholders"] == {
        "circuit": "HK50",
        "unreadable": "—",
        "disabled": "HK60, HK70",
    }
    assert result["errors"] == {"base": "heating_circuit_unavailable"}
    assert not hass.config_entries.async_entries(DOMAIN)
    flow_client.async_read_all.assert_not_awaited()


async def test_confirmation_retries_when_the_selected_snapshot_fails(
    hass: HomeAssistant, flow_client: MagicMock
) -> None:
    """A readable operating status alone cannot save an incomplete snapshot."""
    flow_client.async_read_all.side_effect = (
        SmartGuardInvalidResponseError(),
        {"hk50_operating_status": 0},
    )
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_USER},
        data={CONF_HOST: TEST_HOST},
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "confirm_heating_circuit"
    assert result["errors"] == {"base": "invalid_response"}
    assert not hass.config_entries.async_entries(DOMAIN)

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_HEATING_CIRCUIT] == "hk50"


@pytest.mark.parametrize("status", [None, True, 1.0, 99])
async def test_choice_requires_valid_status_in_selected_snapshot(
    hass: HomeAssistant, flow_client: MagicMock, status: object
) -> None:
    """The selected status must still be valid on the final snapshot."""
    flow_client.async_discover_heating_circuits.return_value = {
        HeatingCircuit.HK50: None,
        HeatingCircuit.HK70: None,
    }
    flow_client.async_read_all.return_value = {"hk70_operating_status": status}
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_USER},
        data={CONF_HOST: TEST_HOST},
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HEATING_CIRCUIT: "hk70"}
    )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "heating_circuit_unavailable"}
    marker = next(iter(result["data_schema"].schema))
    assert marker.description == {"suggested_value": "hk70"}
    assert not hass.config_entries.async_entries(DOMAIN)


@pytest.mark.parametrize("during_confirmation", [False, True])
async def test_connection_errors_during_discovery_or_confirm_are_retryable(
    hass: HomeAssistant, flow_client: MagicMock, during_confirmation: bool
) -> None:
    """Errors from either probe are surfaced in the current form."""
    flow_client.async_discover_heating_circuits.side_effect = (
        [{HeatingCircuit.HK50: None}, SmartGuardConnectionError()]
        if during_confirmation
        else SmartGuardConnectionError()
    )
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_USER},
        data={CONF_HOST: TEST_HOST},
    )
    if during_confirmation:
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}
    flow_client.async_read_all.assert_not_awaited()


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (SmartGuardTimeoutError(), "cannot_connect"),
        (SmartGuardConnectionError(), "cannot_connect"),
        (SmartGuardUnsupportedDeviceError(), "unsupported_device"),
        (SmartGuardInvalidResponseError(), "invalid_response"),
        (RuntimeError(), "unknown"),
    ],
)
async def test_user_flow_maps_validation_errors(
    hass: HomeAssistant, flow_client: MagicMock, error: Exception, expected: str
) -> None:
    """Validation failures are exposed as stable config-flow errors."""
    flow_client.async_get_identity.side_effect = error
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_USER},
        data={CONF_HOST: TEST_HOST},
    )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": expected}


async def test_user_flow_rejects_invalid_host(
    hass: HomeAssistant, flow_client: MagicMock
) -> None:
    """Invalid host syntax is rejected before network access."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_USER},
        data={CONF_HOST: "http://smartguard.local"},
    )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_HOST: "invalid_host"}
    flow_client.async_get_identity.assert_not_awaited()


async def test_user_flow_aborts_duplicate(
    hass: HomeAssistant, flow_client: MagicMock
) -> None:
    """The stable gateway identifier prevents duplicate entries."""
    existing = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_HOST: TEST_HOST},
        unique_id=TEST_GLOBAL_DEVICE_ID,
    )
    existing.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": config_entries.SOURCE_USER},
        data={CONF_HOST: TEST_HOST},
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
    flow_client.async_discover_heating_circuits.assert_not_awaited()


async def test_reconfigure_success(
    hass: HomeAssistant, config_entry: MockConfigEntry, flow_client: MagicMock
) -> None:
    """Reconfigure updates the address and circuit on the same gateway entry."""
    flow_client.async_discover_heating_circuits.return_value = {
        HeatingCircuit.HK60: "Floor heating",
        HeatingCircuit.HK70: "Radiators",
    }
    flow_client.async_read_all.return_value = {"hk70_operating_status": 1}
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": config_entry.entry_id,
        },
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reconfigure"
    host_marker = next(iter(result["data_schema"].schema))
    assert host_marker.description == {"suggested_value": TEST_HOST}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HOST: "smartguard-new.local"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "heating_circuit"
    circuit_marker = next(iter(result["data_schema"].schema))
    assert circuit_marker.description == {"suggested_value": "hk60"}
    assert config_entry.data == {CONF_HOST: TEST_HOST}

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HEATING_CIRCUIT: "hk70"}
    )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "confirm_circuit_change"
    assert result["description_placeholders"]["previous"] == "HK60"
    assert result["description_placeholders"]["circuit"] == "HK70: Radiators"
    assert config_entry.data == {CONF_HOST: TEST_HOST}
    flow_client.async_read_all.assert_not_awaited()
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"confirm": True}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert config_entry.data == {
        CONF_HOST: "smartguard-new.local",
        CONF_HEATING_CIRCUIT: "hk70",
    }
    assert config_entry.unique_id == TEST_GLOBAL_DEVICE_ID
    assert hass.config_entries.async_entries(DOMAIN) == [config_entry]


@pytest.mark.parametrize("stored_circuit", [[], {}])
async def test_reconfigure_replaces_an_invalid_stored_circuit(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    flow_client: MagicMock,
    stored_circuit: object,
) -> None:
    """A malformed saved value does not prevent choosing a readable circuit."""
    hass.config_entries.async_update_entry(
        config_entry,
        data={CONF_HOST: TEST_HOST, CONF_HEATING_CIRCUIT: stored_circuit},
    )
    flow_client.async_discover_heating_circuits.return_value = {
        HeatingCircuit.HK50: "Radiators",
        HeatingCircuit.HK60: "Floor heating",
    }
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": config_entry.entry_id,
        },
        data={CONF_HOST: TEST_HOST},
    )

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "heating_circuit"
    marker = next(iter(result["data_schema"].schema))
    assert marker.description is None

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_HEATING_CIRCUIT: "hk50"}
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert config_entry.data == {CONF_HOST: TEST_HOST, CONF_HEATING_CIRCUIT: "hk50"}


async def test_reconfigure_rejects_wrong_device(
    hass: HomeAssistant, config_entry: MockConfigEntry, flow_client: MagicMock
) -> None:
    """A host belonging to another gateway cannot replace the current entry."""
    flow_client.async_get_identity.return_value = SmartGuardIdentity(
        "other-device", "serial-999", "1001"
    )
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": config_entry.entry_id,
        },
        data={CONF_HOST: "other.local"},
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "wrong_device"
    assert config_entry.data == {CONF_HOST: TEST_HOST}
    flow_client.async_discover_heating_circuits.assert_not_awaited()


@pytest.mark.parametrize(
    ("host", "error", "field", "expected"),
    [
        ("bad/path", None, CONF_HOST, "invalid_host"),
        (TEST_HOST, SmartGuardConnectionError(), "base", "cannot_connect"),
        (TEST_HOST, SmartGuardTimeoutError(), "base", "cannot_connect"),
        (TEST_HOST, SmartGuardUnsupportedDeviceError(), "base", "unsupported_device"),
        (TEST_HOST, SmartGuardInvalidResponseError(), "base", "invalid_response"),
        (TEST_HOST, RuntimeError(), "base", "unknown"),
    ],
)
async def test_reconfigure_maps_errors(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    flow_client: MagicMock,
    host: str,
    error: Exception | None,
    field: str,
    expected: str,
) -> None:
    """Reconfiguration exposes validation failures without changing the entry."""
    flow_client.async_get_identity.side_effect = error
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": config_entry.entry_id,
        },
        data={CONF_HOST: host},
    )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {field: expected}
    assert config_entry.data == {CONF_HOST: TEST_HOST}
    if error is None:
        flow_client.async_get_identity.assert_not_awaited()


@pytest.mark.parametrize("stale", [False, True])
async def test_change_rechecks_the_selected_circuit_and_entry(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    flow_client: MagicMock,
    stale: bool,
) -> None:
    """Never write a different circuit after a stale or unsuccessful probe."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": config_entry.entry_id,
        },
        data={CONF_HOST: TEST_HOST},
    )
    assert result["step_id"] == "confirm_circuit_change"
    assert result["description_placeholders"]["circuit"] == "HK50: Radiators"
    if stale:
        hass.config_entries.async_update_entry(
            config_entry, data={CONF_HOST: TEST_HOST, CONF_HEATING_CIRCUIT: "hk70"}
        )
    else:
        flow_client.async_discover_heating_circuits.return_value = {}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"confirm": True}
    )
    if stale:
        assert result["reason"] == "circuit_changed"
        assert config_entry.data[CONF_HEATING_CIRCUIT] == "hk70"
    else:
        assert result["step_id"] == "confirm_circuit_change"
        assert result["errors"] == {"base": "heating_circuit_unavailable"}
        assert config_entry.data == {CONF_HOST: TEST_HOST}
        hass.config_entries.flow.async_abort(result["flow_id"])
    flow_client.async_set_hk60_selected_mode.assert_not_awaited()
