"""Entry-scoped write protection, including requests already queued."""

from unittest.mock import AsyncMock, patch

import pytest
from homeassistant import config_entries
from homeassistant.const import ATTR_CONFIG_ENTRY_ID
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er

from custom_components.meiertobler_smartguard.api import (
    SmartGuardApiClient,
    SmartGuardHolidayWriteError,
    SmartGuardInvalidResponseError,
)
from custom_components.meiertobler_smartguard.const import (
    CONF_HOST,
    DOMAIN,
    HK60_MODE_SELECT_KEY,
    HK60_SELECTED_MODE_DATA_POINT,
    HeatingCircuit,
)
from custom_components.meiertobler_smartguard.holiday import HolidayPeriod

from .conftest import TEST_GLOBAL_DEVICE_ID, TEST_HOST, TEST_IDENTITY
from .test_api import FakeResponse, FakeSession
from .test_holiday import INPUT, NEW, OLD, SOURCE, posts, responses, save


@pytest.mark.parametrize("flag", [True, "false", None])
async def test_protected_entry_only_reports_readings(
    hass, config_entry, mock_api, flag
):
    """Only a valid stored False or an absent flag allows writes."""
    hass.config_entries.async_update_entry(
        config_entry, data={CONF_HOST: TEST_HOST, "read_only": flag}
    )
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    assert (
        registry.async_get_entity_id(
            "select", DOMAIN, f"{TEST_GLOBAL_DEVICE_ID}_{HK60_MODE_SELECT_KEY}"
        )
        is None
    )
    mode = registry.async_get_entity_id(
        "sensor", DOMAIN, f"{TEST_GLOBAL_DEVICE_ID}_hk60_selected_mode"
    )
    assert hass.states.get(mode).state == "auto"
    assert await hass.services.async_call(
        DOMAIN,
        "get_write_capabilities",
        {ATTR_CONFIG_ENTRY_ID: config_entry.entry_id},
        blocking=True,
        return_response=True,
    ) == {"parameters": {}}
    result = await hass.config_entries.options.async_init(config_entry.entry_id)
    assert result["reason"] == "read_only"
    mock_api["set_mode"].assert_not_awaited()

    client = config_entry.runtime_data.client
    with (
        patch.object(client._session, "post") as post,
        pytest.raises(SmartGuardInvalidResponseError, match="read-only"),
    ):
        await client._async_post_value(
            HK60_SELECTED_MODE_DATA_POINT.path(TEST_IDENTITY.serial_number), 1
        )
    post.assert_not_called()


async def test_staged_holiday_cannot_override_read_only(hass, config_entry, mock_api):
    """A pending confirmation loses permission on the stored entry immediately."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    client = config_entry.runtime_data.client
    with (
        patch.object(client, "async_read_hk60_holiday_state", return_value=SOURCE),
        patch.object(client, "async_set_hk60_holiday_period") as write,
    ):
        options = hass.config_entries.options
        result = await options.async_init(config_entry.entry_id)
        result = await options.async_configure(result["flow_id"], INPUT)
        assert result["step_id"] == "confirm"
        hass.config_entries.async_update_entry(
            config_entry, data={CONF_HOST: TEST_HOST, "read_only": True}
        )
        result = await options.async_configure(result["flow_id"], {"confirm": True})
        assert result["reason"] == "source_changed"
        write.assert_not_awaited()


async def test_write_guard_is_checked_again_for_the_second_holiday_date():
    """Revoked permission preserves the verified intermediate state."""
    intermediate = HolidayPeriod(OLD.start, NEW.end)
    replies = [
        *responses(),
        FakeResponse(200, {}),
        *responses(intermediate),
        *responses(intermediate),
    ]
    session = FakeSession(replies)
    client = SmartGuardApiClient(
        TEST_HOST, session, write_allowed=lambda: not posts(session)
    )
    with pytest.raises(SmartGuardHolidayWriteError) as error:
        await save(client)
    assert error.value.actual.period == intermediate
    assert len(posts(session)) == 1
    assert not session.responses


async def test_setup_and_explicit_reactivation(hass, mock_api):
    """Retry, save, reconfigure without the field, then deliberately enable controls."""
    with patch.object(
        SmartGuardApiClient,
        "async_discover_heating_circuits",
        new=AsyncMock(return_value={HeatingCircuit.HK60: None}),
    ):
        flow = hass.config_entries.flow
        result = await flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await flow.async_configure(
            result["flow_id"], {CONF_HOST: "bad/path", "read_only": True}
        )
        assert result["errors"] == {CONF_HOST: "invalid_host"}
        assert result["data_schema"]({CONF_HOST: TEST_HOST})["read_only"] is True
        result = await flow.async_configure(
            result["flow_id"], {CONF_HOST: TEST_HOST, "read_only": True}
        )
        result = await flow.async_configure(result["flow_id"], {})
        assert result["type"] is FlowResultType.CREATE_ENTRY
        entry = result["result"]
        await hass.async_block_till_done()
        assert entry.data["read_only"] is True
        context = {
            "source": config_entries.SOURCE_RECONFIGURE,
            "entry_id": entry.entry_id,
        }
        for settings in ({}, {"read_only": False}):
            result = await flow.async_init(DOMAIN, context=context.copy())
            assert result["data_schema"]({CONF_HOST: TEST_HOST})["read_only"] is True
            result = await flow.async_configure(
                result["flow_id"], {CONF_HOST: TEST_HOST, **settings}
            )
            assert entry.data["read_only"] is True
            result = await flow.async_configure(result["flow_id"], {})
            assert result["type"] is FlowResultType.ABORT
            await hass.async_block_till_done()
            assert entry.data["read_only"] is settings.get("read_only", True)
        assert er.async_get(hass).async_get_entity_id(
            "select", DOMAIN, f"{TEST_GLOBAL_DEVICE_ID}_{HK60_MODE_SELECT_KEY}"
        )
        mock_api["set_mode"].assert_not_awaited()


async def test_existing_control_survives_opt_in_and_opt_out(
    hass, config_entry, mock_api
):
    """Save through the real flow, keep the registered name and suppress stale targets."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    unique = f"{TEST_GLOBAL_DEVICE_ID}_{HK60_MODE_SELECT_KEY}"
    original = registry.async_get_entity_id("select", DOMAIN, unique)
    registry.async_update_entity(original, name="Protected circuit")
    await hass.async_block_till_done()
    old_client = config_entry.runtime_data.client
    with patch.object(
        SmartGuardApiClient,
        "async_discover_heating_circuits",
        return_value={HeatingCircuit.HK60: None},
    ):
        for flag in [True, False]:
            flow = hass.config_entries.flow
            result = await flow.async_init(
                DOMAIN,
                context={
                    "source": config_entries.SOURCE_RECONFIGURE,
                    "entry_id": config_entry.entry_id,
                },
            )
            result = await flow.async_configure(
                result["flow_id"], {CONF_HOST: TEST_HOST, "read_only": flag}
            )
            result = await flow.async_configure(result["flow_id"], {})
            assert result["reason"] == "reconfigure_successful"
            await hass.async_block_till_done()
            assert config_entry.data["read_only"] is flag
            catalogue = await hass.services.async_call(
                DOMAIN,
                "get_write_capabilities",
                {ATTR_CONFIG_ENTRY_ID: config_entry.entry_id},
                blocking=True,
                return_response=True,
            )
            if flag:
                assert catalogue == {"parameters": {}}
                with (
                    patch.object(old_client._session, "post") as post,
                    pytest.raises(SmartGuardInvalidResponseError, match="read-only"),
                ):
                    await old_client._async_post_value(
                        HK60_SELECTED_MODE_DATA_POINT.path(TEST_IDENTITY.serial_number),
                        1,
                    )
                post.assert_not_called()
            else:
                assert catalogue["parameters"]["hk60.operating_mode"]["available"]
    assert registry.async_get_entity_id("select", DOMAIN, unique) == original
    assert registry.async_get(original).name == "Protected circuit"
    mock_api["set_mode"].assert_not_awaited()


async def test_stale_reconfigure_cannot_clear_new_protection(
    hass, config_entry, mock_api
):
    """A later decision to block writes survives confirmation of an older form."""
    flow = hass.config_entries.flow
    with patch.object(
        SmartGuardApiClient,
        "async_discover_heating_circuits",
        return_value={HeatingCircuit.HK60: None},
    ):
        result = await flow.async_init(
            DOMAIN,
            context={
                "source": config_entries.SOURCE_RECONFIGURE,
                "entry_id": config_entry.entry_id,
            },
            data={CONF_HOST: TEST_HOST},
        )
        assert result["step_id"] == "confirm_heating_circuit"
        hass.config_entries.async_update_entry(
            config_entry, data={CONF_HOST: TEST_HOST, "read_only": True}
        )
        result = await flow.async_configure(result["flow_id"], {})
        assert result["reason"] == "access_changed"
        assert config_entry.data["read_only"] is True
