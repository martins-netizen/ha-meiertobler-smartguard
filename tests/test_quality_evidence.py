"""Keep each completed self-assessment rule tied to reviewable evidence."""

import asyncio
from pathlib import Path
from unittest.mock import patch

import yaml
from homeassistant.helpers import entity_registry as er

from custom_components.meiertobler_smartguard import binary_sensor, select, sensor
from custom_components.meiertobler_smartguard.const import DOMAIN, HK60_MODE_SELECT_KEY

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components" / DOMAIN


def test_every_done_rule_has_evidence():
    """A reviewer can locate the implementation, test or manual check for each claim."""
    rules = yaml.safe_load((COMPONENT / "quality_scale.yaml").read_text())["rules"]
    done = {
        key
        for key, value in rules.items()
        if (value if isinstance(value, str) else value["status"]) == "done"
    }
    evidence = {}
    for row in (ROOT / "docs/QUALITY_REVIEW.md").read_text().splitlines():
        if not row.startswith("| `"):
            continue
        parts = [cell.strip() for cell in row.strip("|").split("|")]
        if len(parts) != 3 or not parts[1].startswith("`"):
            continue
        key, path = (cell.strip("`") for cell in parts[:2])
        assert key not in evidence
        target = ROOT / path
        assert target.resolve().is_relative_to(ROOT.resolve())
        assert target.is_file() and parts[2]
        evidence[key] = path
    assert set(evidence) == done


def test_explicit_platform_limits():
    assert sensor.PARALLEL_UPDATES == 0
    assert binary_sensor.PARALLEL_UPDATES == 0
    assert select.PARALLEL_UPDATES == 1


async def test_select_serializes_before_client_lock(hass, config_entry, mock_api):
    """Block one command below HA's semaphore with no API lock in the mock."""
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    entity_id = er.async_get(hass).async_get_entity_id(
        "select", DOMAIN, f"{config_entry.unique_id}_{HK60_MODE_SELECT_KEY}"
    )
    assert entity_id
    entered, release, competing = asyncio.Event(), asyncio.Event(), asyncio.Event()
    order = []

    async def write(_identity, value, **kwargs):
        order.append(("start", value))
        if value == 4:
            entered.set()
            await release.wait()
        order.append(("end", value))
        return value

    async def request(option):
        if option == "normal":
            competing.set()
        await hass.services.async_call(
            "select",
            "select_option",
            {"entity_id": entity_id, "option": option},
            blocking=True,
        )

    mock_api["set_mode"].side_effect = write
    try:
        with patch.object(
            config_entry.runtime_data.coordinator, "async_request_refresh"
        ):
            async with asyncio.timeout(5):
                first = hass.async_create_task(request("heating"))
                await entered.wait()
                second = hass.async_create_task(request("normal"))
                await competing.wait()
                await asyncio.sleep(0)
                release.set()
                await asyncio.gather(first, second)
        assert order == [("start", 4), ("end", 4), ("start", 1), ("end", 1)]
    finally:
        release.set()
        assert await hass.config_entries.async_unload(config_entry.entry_id)
