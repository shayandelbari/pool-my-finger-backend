"""A small in-process window for the public username check.

One API process counts its own callers. A later shared store can replace this
without changing the route.
"""

import time
from collections import defaultdict
from collections.abc import Callable


class WindowLimiter:
    def __init__(
        self,
        limit: int,
        window_seconds: int,
        *,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.limit = limit
        self.window_seconds = window_seconds
        self._clock = clock
        self._hits: dict[str, list[float]] = defaultdict(list)

    def retry_after(self, key: str) -> int | None:
        """Seconds the caller should wait, or None when the call is allowed.

        An allowed call is recorded. A refused call is not.
        """
        now = self._clock()
        recent = [hit for hit in self._hits[key] if now - hit < self.window_seconds]
        self._hits[key] = recent
        if len(recent) >= self.limit:
            wait = self.window_seconds - (now - recent[0])
            return max(1, int(wait) + (0 if wait == int(wait) else 1))
        recent.append(now)
        return None
