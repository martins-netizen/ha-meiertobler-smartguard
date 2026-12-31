"""Run the real SmartGuard discovery client through Home Assistant forms."""

from unittest.mock import patch

import pytest
from homeassistant.config_entries import SOURCE_RECONFIGURE, SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.meiertobler_smartguard.const import CONF_HOST, DOMAIN
from tests.ha_helpers import MockConfigEntry

from .conftest import TEST_HOST, TEST_IDENTITY
from .test_api import FakeResponse, FakeSession


def identity() -> FakeResponse:
    return FakeResponse(
        200,
        {
            "globalDeviceId": TEST_IDENTITY.global_device_id,
            "serialNumber": TEST_IDENTITY.serial_number,
            "deviceType": TEST_IDENTITY.device_type,
        },
    )


@pytest.mark.parametrize(
    ("responses", "error"),
    [
        ([TimeoutError() for _ in range(3)], "circuits_unreadable"),
        ([FakeResponse(200, {"enabled": False})] * 3, "no_heating_circuit"),
        (
            [
                FakeResponse(200, {"enabled": False}),
                FakeResponse(200, {"enabled": True}),
                FakeResponse(200, {"value": 99}),
                FakeResponse(200, {}),
            ],
            "circuits_unreadable",
        ),
    ],
)
async def test_discovery_errors(
    hass: HomeAssistant, responses: list[FakeResponse | Exception], error: str
) -> None:
    """Only explicit disabled flags permit the activation advice."""
    session = FakeSession([identity(), *responses])
    with patch(
        "custom_components.meiertobler_smartguard.config_flow.async_get_clientsession",
        return_value=session,
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}, data={CONF_HOST: TEST_HOST}
        )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": error}
    assert not session.responses
    assert all(method == "GET" for method, *_ in session.calls)
    assert not hass.config_entries.async_entries(DOMAIN)
    hass.config_entries.flow.async_abort(result["flow_id"])


async def test_partial_discovery(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    """An unreadable previous HK60 differs from an explicitly disabled HK50."""
    session = FakeSession(
        [
            identity(),
            FakeResponse(200, {"enabled": False}),
            TimeoutError(),
            FakeResponse(200, {"enabled": True, "label": "Radiators"}),
            FakeResponse(200, {"value": 0}),
        ]
    )
    with patch(
        "custom_components.meiertobler_smartguard.config_flow.async_get_clientsession",
        return_value=session,
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": SOURCE_RECONFIGURE, "entry_id": config_entry.entry_id},
            data={CONF_HOST: TEST_HOST},
        )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "confirm_circuit_change"
    values = result["description_placeholders"]
    assert values["previous"] == "HK60"
    assert values["circuit"] == "HK70: Radiators"
    assert values["unreadable"] == "HK60"
    assert values["disabled"] == "HK50"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"confirm": False}
    )
    assert result["errors"] == {"base": "confirm_change"}
    assert not session.responses
    assert all(method == "GET" for method, *_ in session.calls)
    hass.config_entries.flow.async_abort(result["flow_id"])
    assert config_entry.data == {CONF_HOST: TEST_HOST}
