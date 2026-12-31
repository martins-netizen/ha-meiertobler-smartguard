"""In-memory timing for a single serial poll. Never retain paths or raw data."""

from __future__ import annotations

import time
from collections import deque
from collections.abc import Awaitable, Iterator
from dataclasses import dataclass, field

from .const import MODULE_LABEL_KEYS, OPTIONAL_DATA_POINTS, SmartGuardDataPoint


@dataclass(slots=True)
class RequestGroup:
    """Count started GETs and failures, including interrupted reads."""

    requests: int = 0
    failures: int = 0
    seconds: float = 0.0

    async def measure[T](self, request: Awaitable[T]) -> T:
        """Include transport and validation time, propagating every failure."""
        started = time.monotonic()
        self.requests += 1
        try:
            return await request
        except BaseException:
            self.failures += 1
            raise
        finally:
            self.seconds += time.monotonic() - started


@dataclass(slots=True)
class PollStats:
    """Anonymous snapshot handed to diagnostics after the cycle finishes."""

    core: RequestGroup = field(default_factory=RequestGroup)
    modules: RequestGroup = field(default_factory=RequestGroup)
    optional: RequestGroup = field(default_factory=RequestGroup)
    duration_seconds: float = 0.0
    oldest_core_age_seconds: float | None = None
    budget_exhausted: bool = False
    profile_age_seconds: float | None = None


def _rotate[T](queue: deque[T]) -> Iterator[T]:
    """Visit each item once, resuming after a cut-off item next time."""
    for _ in range(len(queue)):
        item = queue[0]
        queue.rotate(-1)
        yield item


type ModulePath = tuple[int, int] | None


class OptionalOrder:
    """Keep separate cursors for modules and their points, per client."""

    def __init__(self) -> None:
        self._points: dict[ModulePath, deque[SmartGuardDataPoint]] = {}
        for point in OPTIONAL_DATA_POINTS:
            self._points.setdefault(point.subsystem_path, deque()).append(point)
        for path in MODULE_LABEL_KEYS:
            self._points.setdefault(path, deque())
        self._modules = deque(self._points)

    def modules(self) -> Iterator[ModulePath]:
        """Visit each configuration at most once per cycle."""
        return _rotate(self._modules)

    def points(self, path: ModulePath) -> Iterator[SmartGuardDataPoint]:
        """A long list of settings must not starve its last entries."""
        return _rotate(self._points[path])
