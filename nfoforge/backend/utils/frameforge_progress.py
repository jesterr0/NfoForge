"""Reading FrameForge's progress output.

FrameForge takes `--progress json` and prints one JSON object per line:
    {"event": "step", "step": "index_source", "message": "...", "progress": 15}
    {"event": "log", "level": "info" | "warning", "message": "..."}
    {"event": "sync", "message": "...", ...}
    {"event": "image", "kind": "comparison", "path": "...", "frame": 123, "progress": 52}
    {"event": "done", "output": "...", "progress": 100}
    {"event": "error", "message": "..."}

A line that is not a JSON object (FFmpeg or FrameForge writing plain text) is shown as it is.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import json
from pathlib import Path, PurePath
import re
import subprocess

from nfoforge.backend.utils.subprocess_flags import get_subprocess_creation_flags

_VERSION_RE = re.compile(r"\bv?(\d+)\.(\d+)(?:\.(\d+))?")


@dataclass(slots=True)
class FrameForgeProgress:
    """Turns FrameForge output lines into (message, percent) updates."""

    progress: float = 0
    completed: bool = False
    output: str | None = None
    error: str | None = None

    def feed(self, line: str) -> str | None:
        """Read one output line. Returns the message to show, or None to show nothing."""
        line = line.rstrip("\r\n")
        event = _parse_event(line)
        if event is None:
            return line
        return self._feed_event(event)

    def _feed_event(self, event: dict) -> str | None:
        kind = event.get("event")
        self._advance(event.get("progress"))
        if kind == "done":
            self.completed = True
            self.progress = 100
            self.output = str(event.get("output", ""))
            return f"Output: {self.output}"
        if kind == "error":
            self.error = str(event.get("message", "FrameForge failed"))
            return self.error
        if kind == "image":
            name = PurePath(str(event.get("path", ""))).name
            return f"Writing file: {name}, frame: {event.get('frame')}"
        if kind == "log" and event.get("level") == "warning":
            return f"WARNING: {event.get('message', '')}"
        message = str(event.get("message", "")).strip()
        return message or None

    def _advance(self, value: object) -> None:
        if isinstance(value, (int, float)) and not isinstance(value, bool):
            self.progress = max(self.progress, min(float(value), 100))


def _parse_event(line: str) -> dict | None:
    stripped = line.strip()
    if not stripped.startswith("{"):
        return None
    try:
        data = json.loads(stripped)
    except ValueError:
        return None
    if isinstance(data, dict) and isinstance(data.get("event"), str):
        return data
    return None


def parse_version(text: str) -> tuple[int, int, int] | None:
    """The version in `FrameForge v3.0.0`-style output."""
    match = _VERSION_RE.search(text)
    if not match:
        return None
    major, minor, patch = match.groups()
    return int(major), int(minor), int(patch or 0)


def frameforge_version(frame_forge_path: Path) -> tuple[int, int, int] | None:
    """The configured FrameForge's version, or None when it can't be run."""
    try:
        stat = frame_forge_path.stat()
    except OSError:
        return None
    return _probe_version(str(frame_forge_path), stat.st_size, stat.st_mtime_ns)


@lru_cache(maxsize=8)
def _probe_version(
    path: str, _size: int, _mtime_ns: int
) -> tuple[int, int, int] | None:
    # size and mtime are part of the cache key so an updated binary is probed again
    try:
        result = subprocess.run(  # noqa: S603 - list argv, no shell; the configured FrameForge binary
            [path, "--version"],
            capture_output=True,
            text=True,
            timeout=60,
            creationflags=get_subprocess_creation_flags(),
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return parse_version(f"{result.stdout}\n{result.stderr}")
