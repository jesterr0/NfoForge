"""One server per data folder, where it is served, and a port for it.

Two servers on one data folder would write over each other's drafts. The lock
is the operating system's own, on a file in the data folder: released when the
process ends, also when it crashes, so there is never a stale one to clean up.
The address is kept beside it, for a second start to open the first one's page
wherever it ended up.
"""

from __future__ import annotations

import json
from pathlib import Path
import socket
import sys
from typing import IO
import urllib.request

from nfoforge.version import program_name

LOCK_NAME = "web-ui.lock"
ADDRESS_NAME = "web-ui.url"


class Instance:
    """This process's hold on the data folder; kept until `release()` or the
    process ends."""

    def __init__(self, data_dir: Path) -> None:
        self._dir = data_dir
        self._file: IO[bytes] | None = None

    def acquire(self) -> bool:
        """Whether this process may serve the folder. False when another holds
        it; True where nothing can be locked, which is no reason not to start."""
        try:
            self._dir.mkdir(parents=True, exist_ok=True)
            handle = open(self._dir / LOCK_NAME, "ab")
        except OSError:
            return True
        try:
            handle.seek(0)
            if sys.platform == "win32":
                import msvcrt

                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            handle.close()
            return False
        self._file = handle
        return True

    def serve_at(self, url: str) -> None:
        """Say where this one is served."""
        try:
            (self._dir / ADDRESS_NAME).write_text(url, encoding="utf-8")
        except OSError:
            pass  # a second start then says it is running, without opening it

    def running_at(self) -> str | None:
        """Where the one holding the folder answers, or None (yet)."""
        try:
            url = (self._dir / ADDRESS_NAME).read_text(encoding="utf-8").strip()
        except OSError:
            return None
        return url if answers(url) else None

    def release(self) -> None:
        if self._file is not None:
            self._file.close()  # which releases the lock
            self._file = None


def answers(url: str) -> bool:
    """Whether a NfoForge web UI on this machine answers at `url`."""
    if not url.startswith("http://"):
        return False
    try:
        with urllib.request.urlopen(f"{url}/api/health", timeout=1) as reply:  # noqa: S310
            return json.load(reply).get("name") == program_name
    except (OSError, ValueError, AttributeError):
        return False


def find_free_port(host: str, start: int, attempts: int = 10) -> int:
    """The first port from `start` that is free on `host`. `start` itself when
    none is, for the server to report its own error."""
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    for port in range(start, min(start + attempts, 65536)):
        with socket.socket(family, socket.SOCK_STREAM) as probe:
            if sys.platform != "win32":
                # one that was just given up, by a restart, is free
                probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                probe.bind((host, port))
            except OSError:
                continue
            return port
    return start
