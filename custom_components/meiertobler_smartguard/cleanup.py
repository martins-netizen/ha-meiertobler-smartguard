"""Track individual marker cleanup warnings independently of mode requests."""

import asyncio

from homeassistant.components import persistent_notification as pn
from homeassistant.core import HomeAssistant, callback
from homeassistant.util.hass_dict import HassKey

from .binding import entity_key

type _Pair = tuple[tuple[str, ...], tuple[str, ...]]
_OPEN: HassKey[dict[_Pair, str | None]] = HassKey(
    "meiertobler_smartguard_cleanup_notices"
)


def prepare_warning(
    hass: HomeAssistant, mode: str, marker: str, context_id: str
) -> bool:
    """Allow one warning per unresolved incident, even across automation reloads."""
    key = entity_key(hass, mode), entity_key(hass, marker)
    notices = hass.data.setdefault(_OPEN, {})
    if key in notices:
        return False
    # Reserve the pair until the service has actually created a notice.
    notices[key] = None
    notice_id = f"smartguard_{context_id}_cleanup"
    observed = False

    @callback
    def changed(update: pn.UpdateType, items: dict[str, pn.Notification]) -> None:
        """A replacement or removal immediately ends ownership of this ID."""
        nonlocal observed
        if notice_id not in items:
            return
        observed = True
        if update is pn.UpdateType.ADDED:
            notices[key] = notice_id
            # The marker can recover while the notification service is waiting.
            if hass.states.is_state(marker, "off") and key == (
                entity_key(hass, mode),
                entity_key(hass, marker),
            ):
                pn.async_dismiss(hass, notice_id)
        else:
            notices.pop(key, None)
            unsubscribe()

    def finished(_: asyncio.Task[object]) -> None:
        """Do not keep a listener if creation failed or the run was cancelled."""
        if not observed:
            notices.pop(key, None)
            unsubscribe()

    task = asyncio.current_task()
    assert task is not None
    unsubscribe = pn.async_register_callback(hass, changed)
    task.add_done_callback(finished)
    return True


def resolve_warning(hass: HomeAssistant, mode: str, marker: str) -> None:
    """Dismiss only our unchanged cleanup warning on a confirmed marker off."""
    key = entity_key(hass, mode), entity_key(hass, marker)
    if notice_id := hass.data.get(_OPEN, {}).get(key):
        pn.async_dismiss(hass, notice_id)
