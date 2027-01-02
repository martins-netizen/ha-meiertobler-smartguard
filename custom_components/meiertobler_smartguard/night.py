"""Local authority for one queued night action, scoped to its HA context."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass

from homeassistant.core import Context, HomeAssistant, State
from homeassistant.util.hass_dict import HassKey

from .binding import NightBinding


@dataclass(slots=True)
class NightWatch:
    """Track revocation independently of the persistent marker's acknowledgement."""

    binding: NightBinding
    pending: bool = False
    # Once off, only a new, confirmed switch can establish ownership.
    needs_claim: bool = False
    changes: int = 0
    claiming: tuple[int, str] | None = None
    attachments: int = 0


@dataclass(slots=True)
class NightRequest:
    """Keep the actual source states from the instant the conditions passed."""

    hass: HomeAssistant
    key: tuple[str, str]
    watch: NightWatch
    changes: int
    expected: str
    target: str
    sources: dict[str, State | None]
    owner: asyncio.Task[object]

    def is_live(self) -> bool:
        """Check the original task and its unique, uninterrupted attachment."""
        return (
            not self.owner.done()
            and not self.owner.cancelling()
            and self.watch.attachments == 1
            and self.watch.binding.current(self.hass)
            and self.hass.data[WATCHES].get(self.key) is self.watch
        )

    def may_send(self) -> bool:
        """Even a switch away and back replaces the original HA state object."""
        return (
            self.is_live()
            and not self.watch.pending
            and all(self.hass.states.get(k) is v for k, v in self.sources.items())
        )


WATCHES: HassKey[dict[tuple[str, str], NightWatch]] = HassKey(
    "meiertobler_smartguard_night_watches"
)
REQUESTS: HassKey[dict[str, NightRequest]] = HassKey(
    "meiertobler_smartguard_night_requests"
)


def start_request(
    hass: HomeAssistant,
    context: Context,
    key: tuple[str, str],
    watch: NightWatch,
    night_inputs: tuple[str, ...],
) -> bool:
    """Bind the source before the first await, until the enclosing script ends."""
    task = asyncio.current_task()
    assert task is not None
    requests = hass.data.setdefault(REQUESTS, {})
    if (
        watch.pending
        or (not night_inputs and watch.needs_claim)
        or context.id in requests
    ):
        return False
    expected, target = ("auto", "heating") if night_inputs else ("heating", "auto")
    request = NightRequest(
        hass,
        key,
        watch,
        watch.changes,
        expected,
        target,
        {entity: hass.states.get(entity) for entity in (*key, *night_inputs)},
        task,
    )
    requests[context.id] = request

    def finished(_: asyncio.Task[object]) -> None:
        requests.pop(context.id)

    task.add_done_callback(finished)
    return True
