"""Waiting for the next change to send, in the streams a page keeps open."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
import threading
import time

PING_SECONDS = 10.0
"""How long a stream is quiet before it sends a ping."""
_LOOK_SECONDS = 0.5
"""How often a waiting stream looks whether the server is stopping."""


async def wait_for_change(
    wait: Callable[[float], bool], stopping: threading.Event
) -> None:
    """Return once `wait`, given how many seconds it may take, says something
    changed, or when it is time for a ping, or the server is stopping."""

    def look() -> None:
        end = time.monotonic() + PING_SECONDS
        while not stopping.is_set() and (left := end - time.monotonic()) > 0:
            if wait(min(left, _LOOK_SECONDS)):
                return

    await asyncio.to_thread(look)
