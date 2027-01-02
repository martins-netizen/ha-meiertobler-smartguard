"""Verify the SmartGuard trigger as exposed to the HA automation editor."""

import pytest
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import trigger
from homeassistant.helpers.translation import async_get_translations

from custom_components.meiertobler_smartguard.const import DOMAIN

from .test_blueprint import _substitute_blueprint


@pytest.mark.parametrize("language", ["en", "de"])
async def test_marker_trigger_description(hass, language):
    """Check actual trigger registration, field selectors and both labels."""
    await trigger.async_validate_trigger_config(
        hass, cv.TRIGGER_SCHEMA(_substitute_blueprint()["triggers"])
    )
    details = (await trigger.async_get_all_descriptions(hass))[DOMAIN]
    assert details is not None
    fields = details["fields"]
    assert set(fields) == {"mode_select", "override_helper"}
    texts = await async_get_translations(hass, language, "triggers", {DOMAIN})
    prefix = f"component.{DOMAIN}.triggers._"
    assert texts[f"{prefix}.name"] == (
        "Nachtmerker nicht mehr gültig"
        if language == "de"
        else "Night marker no longer valid"
    )
    assert texts[f"{prefix}.description"]
    for key, domain in (
        ("mode_select", "select"),
        ("override_helper", "input_boolean"),
    ):
        assert fields[key]["required"] is True
        assert fields[key]["selector"]["entity"]["filter"][0]["domain"] == [domain]
        assert texts[f"{prefix}.fields.{key}.name"]
        assert texts[f"{prefix}.fields.{key}.description"]
