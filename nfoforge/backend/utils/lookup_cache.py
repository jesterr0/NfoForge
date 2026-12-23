"""What TMDB, TVDB and AniList answered lately, so nobody asks them twice.

A draft matches its release again when its input or title changes, and several
releases of one show need the same records. This is shared by all of them, in
memory only: new episodes and corrected IDs have to show up, so nothing is kept
for long or across a restart.
"""

from collections import OrderedDict
from collections.abc import Callable, Hashable
import json
from threading import Lock
import time
from typing import Any
import zlib


class LookupCache:
    """The latest JSON answers, each for a limited time.

    They are kept as compressed text, so every reader gets a copy of its own
    (the TVDB lookup renames episodes in place) and a long show's episodes
    take little room.
    """

    def __init__(self, max_entries: int, lifetime: float) -> None:
        self._max_entries = max_entries
        self._lifetime = lifetime
        self._entries: OrderedDict[Hashable, tuple[float, bytes]] = OrderedDict()
        self._clears = 0
        self._lock = Lock()

    def fetch(
        self,
        key: Hashable,
        request: Callable[[], Any],
        worth_keeping: Callable[[Any], bool] = bool,
    ) -> Any:
        """The answer kept for `key`, or that of `request`.

        An error `request` raises is passed on and not kept, nor is an answer
        that is not `worth_keeping`: a title that was not found may be added
        any minute.
        """
        with self._lock:
            kept = self._entries.get(key)
            if kept is not None and time.monotonic() - kept[0] < self._lifetime:
                self._entries.move_to_end(key)
                return json.loads(zlib.decompress(kept[1]))
            clears = self._clears

        answer = request()
        if worth_keeping(answer):
            packed = zlib.compress(json.dumps(answer).encode(), 1)
            with self._lock:
                # one asked for before a refresh may be what was refreshed
                if clears == self._clears:
                    self._entries[key] = (time.monotonic(), packed)
                    self._entries.move_to_end(key)
                    while len(self._entries) > self._max_entries:
                        self._entries.popitem(last=False)
        return answer

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()
            self._clears += 1


# Entries are single requests: a movie takes about two, a series ten or more,
# so this is roughly the last 50 titles.
LOOKUPS = LookupCache(max_entries=250, lifetime=60 * 60)
