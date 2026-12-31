"""Serial polling, age at coordinator handoff and failure accounting."""

from __future__ import annotations

import asyncio
from unittest.mock import patch

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from custom_components.meiertobler_smartguard.api import (
    SmartGuardApiClient,
    SmartGuardTimeoutError,
)
from custom_components.meiertobler_smartguard.const import DOMAIN
from custom_components.meiertobler_smartguard.diagnostics import (
    async_get_config_entry_diagnostics,
)
from tests.ha_helpers import MockConfigEntry

from .conftest import TEST_GLOBAL_DEVICE_ID, TEST_HOST, TEST_SNAPSHOT
from .test_api import FakeResponse
from .test_operating_readings import PREFIX, RoutedSession
from .test_optional_measurements import EXTRA_VALUES


@pytest.fixture
async def polling_session(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> RoutedSession:
    """Set up real HA platforms and a full synthetic gateway."""

    session = RoutedSession()
    session.routes["/api/v1/system/device/identity"] = FakeResponse(
        200,
        {
            "deviceType": 1001,
            "globalDeviceId": TEST_GLOBAL_DEVICE_ID,
            "serialNumber": 654321,
        },
    )
    session.routes["/api/v1/system/device/versions"] = FakeResponse(200, {})
    with (
        patch(
            "homeassistant.helpers.aiohttp_client.async_get_clientsession",
            return_value=session,
        ),
        patch("custom_components.meiertobler_smartguard.api.time") as clock,
        patch("custom_components.meiertobler_smartguard.polling.time", clock),
    ):
        clock.monotonic.side_effect = lambda: len(session.calls) / 8
        assert await hass.config_entries.async_setup(config_entry.entry_id)
        await hass.async_block_till_done()
    return session


async def test_response_age_and_serial_counts(
    hass: HomeAssistant, config_entry: MockConfigEntry, polling_session: RoutedSession
) -> None:
    """Record elapsed time and actual requests without exposing raw responses."""
    session = polling_session
    assert config_entry.runtime_data.coordinator.data == {
        **TEST_SNAPSHOT,
        **EXTRA_VALUES,
    }
    assert len(session.calls) == 53  # Setup also fetches identity and versions.
    diagnostics = await async_get_config_entry_diagnostics(hass, config_entry)
    assert len(session.calls) == 53
    assert diagnostics["coordinator"]["last_poll"] == {
        "core": {"requests": 8, "failures": 0, "seconds": 1.0},
        "modules": {"requests": 6, "failures": 0, "seconds": 0.75},
        "optional": {"requests": 37, "failures": 0, "seconds": 4.625},
        "duration_seconds": 6.375,
        "budget_exhausted": False,
        "profile_age_seconds": 0.625,
        "oldest_core_age_seconds": 6.25,
    }


async def test_poll_faults_reset_each_cycle() -> None:
    """Count one failed config, one rejected reading and a later core failure."""
    session = RoutedSession()
    session.routes[f"{PREFIX}/1/1/config"] = TimeoutError()
    session.routes[f"{PREFIX}/datapoints/1004"] = FakeResponse(200, {"value": 42})
    client = SmartGuardApiClient(TEST_HOST, session)
    data = await client.async_read_all("654321")
    assert "controller_generator_fault" not in data
    assert client.last_poll.modules.failures == client.last_poll.optional.failures == 1
    assert client.last_poll.core.failures == 0
    session.routes[f"{PREFIX}/datapoints/101008"] = TimeoutError()
    with pytest.raises(SmartGuardTimeoutError):
        await client.async_read_all("654321")
    assert client.last_poll.core.requests == 2
    assert client.last_poll.core.failures == 1
    assert client.last_poll.oldest_core_age_seconds is None
    assert client.last_poll.modules.requests == client.last_poll.optional.requests == 0


class SlowResponse(FakeResponse):
    """Yield once so a zero-second test budget expires at this specific GET."""

    async def json(self, *, content_type: str | None = None) -> object:
        await asyncio.sleep(0)
        return await super().json(content_type=content_type)


async def test_expiry_before_last_core_read_rejects_whole_update() -> None:
    """A partial core snapshot must never be published."""
    session = RoutedSession()
    client = SmartGuardApiClient(TEST_HOST, session)
    session.routes[f"{PREFIX}/1/2/datapoints/5009"] = SlowResponse(200, {"value": 1})
    with (
        patch("custom_components.meiertobler_smartguard.api.POLL_BUDGET_SECONDS", 0),
        pytest.raises(SmartGuardTimeoutError),
    ):
        await client.async_read_all("654321")
    assert len(session.calls) == 8
    assert client.last_poll.budget_exhausted
    assert client.last_poll.core.failures == 1
    assert client.last_poll.oldest_core_age_seconds is None


async def test_optional_expiry_rotates_modules_and_datapoints() -> None:
    """A stuck optional GET cannot permanently exclude later modules or values."""
    session = RoutedSession()
    client = SmartGuardApiClient(TEST_HOST, session)
    assert "dhw_temperature" in await client.async_read_all("654321")
    slow = f"{PREFIX}/2/1/datapoints/3191"
    session.routes[slow] = SlowResponse(200, {"value": True})
    session.calls.clear()
    with patch("custom_components.meiertobler_smartguard.api.POLL_BUDGET_SECONDS", 0):
        partial = await client.async_read_all("654321")
        assert partial == {
            **TEST_SNAPSHOT,
            "buffer_temperature": EXTRA_VALUES["buffer_temperature"],
        }
        assert len(session.calls) == 11
        assert client.last_poll.budget_exhausted
        assert client.last_poll.optional.requests == 2
        assert client.last_poll.optional.failures == 1
        assert client.last_poll.oldest_core_age_seconds is not None
        session.calls.clear()
        rotated = await client.async_read_all("654321")
        assert rotated == {
            **TEST_SNAPSHOT,
            **{
                key: value
                for key, value in EXTRA_VALUES.items()
                if key != "buffer_heater_status"
            },
        }
        assert len(session.calls) == len({url for _, url, _ in session.calls}) == 51
    session.routes[slow] = FakeResponse(200, {"value": False})
    assert (await client.async_read_all("654321"))["buffer_heater_status"] is False
    assert not client.last_poll.budget_exhausted


async def test_profile_cache_obeys_age_and_module_availability() -> None:
    """Only the static ID can be reused, always subject to the module check."""
    session = RoutedSession()
    client = SmartGuardApiClient(TEST_HOST, session)
    key = "controller_heat_pump_profile"
    path = f"{PREFIX}/datapoints/1101"
    with patch("custom_components.meiertobler_smartguard.api.time") as clock:
        clock.monotonic.return_value = 5.0
        assert (await client.async_read_all("654321"))[key] == EXTRA_VALUES[key]
        session.routes[path] = FakeResponse(200, {"value": 0})
        session.calls.clear()
        clock.monotonic.return_value = 65.0
        assert (await client.async_read_all("654321"))[key] == EXTRA_VALUES[key]
        assert len(session.calls) == 50
        assert client.last_poll.profile_age_seconds == 60.0
        clock.monotonic.return_value = 305.0
        assert (await client.async_read_all("654321"))[key] == 0
        session.routes[f"{PREFIX}/config"] = FakeResponse(200, {"enabled": False})
        assert key not in await client.async_read_all("654321")
        assert client.last_poll.profile_age_seconds is None
        session.routes[f"{PREFIX}/config"] = FakeResponse(200, {"enabled": True})
        session.routes[path] = TimeoutError()
        assert key not in await client.async_read_all("654321")


async def test_skipped_values_expire_in_ha_and_recover(
    hass: HomeAssistant, config_entry: MockConfigEntry, polling_session: RoutedSession
) -> None:
    """Never re-publish an old optional fault as false after a slow read."""
    registry = er.async_get(hass)
    coordinator = config_entry.runtime_data.coordinator
    fault = registry.async_get_entity_id(
        "binary_sensor", DOMAIN, f"{TEST_GLOBAL_DEVICE_ID}_controller_generator_fault"
    )
    flow = registry.async_get_entity_id(
        "sensor", DOMAIN, f"{TEST_GLOBAL_DEVICE_ID}_hk60_flow_temperature"
    )
    assert hass.states.get(fault).state == "off"
    polling_session.routes[f"{PREFIX}/2/1/config"] = SlowResponse(
        200, {"enabled": True}
    )
    polling_session.routes[f"{PREFIX}/1/2/datapoints/1001"] = FakeResponse(
        200, {"value": 32.5}
    )
    with patch("custom_components.meiertobler_smartguard.api.POLL_BUDGET_SECONDS", 0):
        await coordinator.async_refresh()
    assert coordinator.last_update_success
    assert hass.states.get(fault).state == "unavailable"
    assert float(hass.states.get(flow).state) == 32.5
    assert coordinator.client.last_poll.modules.failures == 1
    assert coordinator.client.last_poll.profile_age_seconds is None
    polling_session.routes[f"{PREFIX}/datapoints/1004"] = FakeResponse(
        200, {"value": True}
    )
    await coordinator.async_refresh()
    assert hass.states.get(fault).state == "on"


async def test_profile_cache_cannot_cross_serial_numbers() -> None:
    """A new gateway must supply its own profile even within the cache TTL."""
    session = RoutedSession()
    client = SmartGuardApiClient(TEST_HOST, session)
    await client.async_read_all("654321")
    session.routes = {
        path.replace("654321", "123456"): value
        for path, value in session.routes.items()
    }
    session.routes["/api/v1/1001/123456/datapoints/1101"] = FakeResponse(
        200, {"value": 1099}
    )
    assert (await client.async_read_all("123456"))[
        "controller_heat_pump_profile"
    ] == 1099


async def test_external_cancellation_is_never_partial_success() -> None:
    """A cancelled refresh must propagate cancellation, including during optionals."""
    session = RoutedSession()
    client = SmartGuardApiClient(TEST_HOST, session)
    session.routes[f"{PREFIX}/2/1/config"] = SlowResponse(200, {"enabled": True})
    task = asyncio.create_task(client.async_read_all("654321"))
    await asyncio.sleep(0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert client.last_poll.modules.failures == 1
    assert not client.last_poll.budget_exhausted
