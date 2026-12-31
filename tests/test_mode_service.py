"""Exercise the registered select service with a stateful synthetic gateway."""

from __future__ import annotations

import asyncio
import json
from unittest.mock import patch

import aiohttp
import pytest
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

from custom_components.meiertobler_smartguard.api import (
    SmartGuardApiClient,
    SmartGuardVersions,
)
from custom_components.meiertobler_smartguard.const import HK60_MODE_SELECT_KEY
from tests.ha_helpers import MockConfigEntry

from .conftest import TEST_IDENTITY, TEST_SNAPSHOT
from .test_api import FakeResponse


class Gateway:
    """Keep the device state, replies and request order independent."""

    def __init__(self) -> None:
        self.mode = 0
        self.device_id = TEST_IDENTITY.global_device_id
        self.enabled = True
        self.events: list[str] = []
        self.post_status = 204
        self.apply = True
        self.read_timeouts = 0
        self.identity_timeout = False

    def get(self, url, **kwargs):
        assert not kwargs["allow_redirects"]
        self.events.append(url.name)
        if url.name == "identity":
            if self.identity_timeout:
                raise TimeoutError
            return FakeResponse(
                200,
                {
                    "globalDeviceId": self.device_id,
                    "serialNumber": TEST_IDENTITY.serial_number,
                    "deviceType": TEST_IDENTITY.device_type,
                },
            )
        if url.name == "config":
            assert url.path.endswith("/1/2/config")
            return FakeResponse(200, {"enabled": self.enabled})
        assert url.path.endswith("/1/2/datapoints/5004")
        if "POST" in self.events and self.read_timeouts:
            self.read_timeouts -= 1
            raise TimeoutError
        return FakeResponse(200, {"value": self.mode})

    def post(self, url, **kwargs):
        assert not kwargs["allow_redirects"]
        assert url.path.endswith("/1/2/datapoints/5004")
        self.events.append("POST")
        if self.apply:
            self.mode = json.loads(kwargs["data"])["value"]
        if not self.post_status:
            raise TimeoutError
        return FakeResponse(self.post_status, None)

    async def snapshot(self, *args, **kwargs):
        return {**TEST_SNAPSHOT, "hk60_selected_mode": self.mode}


@pytest.fixture
async def mode_gateway(hass: HomeAssistant, config_entry: MockConfigEntry):
    """Load real HA platforms. Only substitute network and ancillary readings."""
    gateway = Gateway()
    with (
        patch.object(
            SmartGuardApiClient, "async_get_identity", return_value=TEST_IDENTITY
        ),
        patch.object(
            SmartGuardApiClient, "async_get_versions", return_value=SmartGuardVersions()
        ),
        patch.object(SmartGuardApiClient, "async_read_all", gateway.snapshot),
    ):
        assert await hass.config_entries.async_setup(config_entry.entry_id)
        await hass.async_block_till_done()
    entity_id = er.async_get(hass).async_get_entity_id(
        "select",
        config_entry.domain,
        f"{config_entry.unique_id}_{HK60_MODE_SELECT_KEY}",
    )
    assert entity_id and hass.states.is_state(entity_id, "auto")
    client = config_entry.runtime_data.client
    with (
        patch.object(client, "_session", gateway),
        patch.object(client, "async_read_all", gateway.snapshot),
    ):
        yield gateway, entity_id
        assert await hass.config_entries.async_unload(config_entry.entry_id)


async def select(hass, entity_id, mode):
    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": entity_id, "option": mode},
        blocking=True,
    )


async def test_stale_auto_is_a_conflict(hass, mode_gateway):
    gateway, entity_id = mode_gateway
    gateway.mode = 1
    with pytest.raises(HomeAssistantError) as error:
        await select(hass, entity_id, "auto")
    assert error.value.translation_key == "mode_conflict"
    assert gateway.events == ["identity", "config", "5004"]
    assert hass.states.is_state(entity_id, "normal")


async def test_read_timeout_after_applied_post(hass, mode_gateway):
    gateway, entity_id = mode_gateway
    gateway.read_timeouts = 1
    await select(hass, entity_id, "heating")
    assert gateway.mode == 4
    assert gateway.events == [
        "identity",
        "config",
        "5004",
        "POST",
        "5004",
        "identity",
        "config",
        "5004",
    ]
    assert hass.states.is_state(entity_id, "heating")


async def test_fresh_noop_does_not_write(hass, mode_gateway):
    gateway, entity_id = mode_gateway
    await select(hass, entity_id, "auto")
    assert gateway.events == ["identity", "config", "5004"]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("identity_timeout", True),
        ("device_id", "replacement"),
        ("enabled", False),
        ("mode", 6),
    ],
)
async def test_preflight_stops_before_post(hass, mode_gateway, field, value):
    gateway, entity_id = mode_gateway
    setattr(gateway, field, value)
    with pytest.raises(HomeAssistantError) as error:
        await select(hass, entity_id, "heating")
    assert error.value.translation_key == "write_failed"
    assert "POST" not in gateway.events


@pytest.mark.parametrize("reason", ["timeout", "refusal"])
async def test_mode_connection_fails_before_send(hass, mode_gateway, reason):
    """Exercise aiohttp's POST path up to the connector, without opening a socket."""
    gateway, entity_id = mode_gateway

    async def fail_connect(request, **kwargs):
        assert request.method == "POST"
        if reason == "timeout":
            raise TimeoutError
        raise aiohttp.ClientConnectorError(
            request.connection_key, ConnectionRefusedError()
        )

    async with aiohttp.ClientSession(trust_env=False) as session:
        with (
            patch.object(gateway, "post", session.post),
            patch.object(
                session.connector, "connect", side_effect=fail_connect
            ) as connect,
            patch.object(aiohttp.ClientRequest, "send") as send,
            pytest.raises(HomeAssistantError) as error,
        ):
            await select(hass, entity_id, "heating")

    connect.assert_awaited_once()
    send.assert_not_called()
    assert error.value.translation_key == "mode_not_sent"
    assert gateway.events == ["identity", "config", "5004"]
    assert hass.states.is_state(entity_id, "auto")


@pytest.mark.parametrize(
    "failure", [TimeoutError, aiohttp.SocketTimeoutError, aiohttp.ClientConnectionError]
)
async def test_lost_post_response_still_requires_readback(hass, mode_gateway, failure):
    """An attempted command without a confirmed response remains uncertain."""
    gateway, entity_id = mode_gateway

    def lose_response(url, **kwargs):
        gateway.events.append("POST")
        raise failure

    with (
        patch.object(gateway, "post", lose_response),
        pytest.raises(HomeAssistantError) as error,
    ):
        await select(hass, entity_id, "heating")

    assert error.value.translation_key == "mode_unknown"
    checks = ["identity", "config", "5004"]
    assert gateway.events == [*checks, "POST", *checks]


async def test_readback_connect_timeout_does_not_undo_a_sent_post(hass, mode_gateway):
    gateway, entity_id = mode_gateway
    original_get = gateway.get

    def readback_unreachable(url, **kwargs):
        if "POST" in gateway.events and url.name == "5004":
            gateway.events.append(url.name)
            raise aiohttp.ConnectionTimeoutError
        return original_get(url, **kwargs)

    with (
        patch.object(gateway, "get", readback_unreachable),
        pytest.raises(HomeAssistantError) as error,
    ):
        await select(hass, entity_id, "heating")

    assert error.value.translation_key == "mode_unknown"
    assert gateway.mode == 4
    checks = ["identity", "config", "5004"]
    assert gateway.events == [*checks, "POST", "5004", *checks]
    assert hass.states.is_state(entity_id, "unavailable")


@pytest.mark.parametrize(
    ("status", "apply", "timeouts", "reason", "state"),
    [
        (403, False, 0, "mode_rejected", "auto"),
        (204, False, 0, "write_not_confirmed", "auto"),
        (204, True, 2, "mode_unknown", "unavailable"),
        (0, True, 0, "mode_unattributed", "heating"),
        (503, False, 0, "mode_unknown", "auto"),
        (307, False, 0, "mode_unknown", "auto"),
    ],
)
async def test_write_outcomes(
    hass, mode_gateway, status, apply, timeouts, reason, state
):
    gateway, entity_id = mode_gateway
    gateway.post_status = status
    gateway.apply = apply
    gateway.read_timeouts = timeouts
    with pytest.raises(HomeAssistantError) as error:
        await select(hass, entity_id, "heating")
    assert error.value.translation_key == reason
    assert gateway.events.count("POST") == 1
    assert gateway.mode == (4 if apply else 0)
    assert hass.states.is_state(entity_id, state)


@pytest.mark.parametrize("timeouts", [0, 2])
async def test_inflight_poll_cannot_undo_readback(
    hass, config_entry, mode_gateway, timeouts
):
    gateway, entity_id = mode_gateway
    gateway.read_timeouts = timeouts
    coordinator = config_entry.runtime_data.coordinator
    started = asyncio.Event()
    finish = asyncio.Event()

    async def slow_poll(*args, **kwargs):
        data = await gateway.snapshot()
        started.set()
        await finish.wait()
        return data

    with (
        patch.object(coordinator.client, "async_read_all", slow_poll),
        patch.object(coordinator, "async_request_refresh"),
    ):
        task = hass.async_create_task(coordinator.async_refresh())
        await started.wait()
        try:
            if timeouts:
                with pytest.raises(HomeAssistantError):
                    await select(hass, entity_id, "heating")
            else:
                await select(hass, entity_id, "heating")
        finally:
            finish.set()
            await task
    assert hass.states.is_state(entity_id, "unavailable" if timeouts else "heating")


async def test_competing_requests_serialize_and_recheck(
    hass, config_entry, mode_gateway
):
    gateway, entity_id = mode_gateway
    client = config_entry.runtime_data.client
    async with client._write_lock:
        first = hass.async_create_task(select(hass, entity_id, "heating"))
        second = hass.async_create_task(select(hass, entity_id, "normal"))
        await asyncio.sleep(0)
        assert not gateway.events
    results = await asyncio.gather(first, second, return_exceptions=True)
    assert results[0] is None
    assert results[1] is None or results[1].translation_key == "mode_conflict"
    assert gateway.events[:5] == ["identity", "config", "5004", "POST", "5004"]
    assert gateway.events[5:8] == ["identity", "config", "5004"]
    assert gateway.mode == (1 if results[1] is None else 4)
