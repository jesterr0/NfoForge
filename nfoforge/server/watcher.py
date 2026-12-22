"""Starts a draft of each release that appears in a profile's folder for new
ones (`general.release_folder`).

What is there when the folder is first looked at is left alone, and so is what
is still being copied: a release has to stay as it is for a while first. A
draft it starts always waits for its review, whatever the profile or its
preset says, so nothing here uploads anything.

What was seen is kept in the working folder, so a restart starts nothing twice
and still finds what was put there while the server was off.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import threading
import time
import tomllib
from typing import Any

from nfoforge.backend.utils.media_files import filter_media_files
from nfoforge.config.config import ConfigManager
from nfoforge.config.paths import default_paths
from nfoforge.config.persistence import atomic_write_text, read_text
from nfoforge.core.disc import is_disc_image
from nfoforge.core.listings import profile_jobs, usual_trackers
from nfoforge.core.workflow.presets import PresetError, build_request, find_preset
from nfoforge.core.workflow.request import ReleaseRequest
from nfoforge.enums.automation import AutomationMode
from nfoforge.logger.nfo_forge_logger import LOG
from nfoforge.server.drafts import Drafts
from nfoforge.server.profiles import ProfileNotFound, Profiles, ProfileUnavailable
from nfoforge.server.runs import Runs

LOOK_SECONDS = 15.0
SETTLED_SECONDS = 60.0
"""How long a release must not have changed before it is taken as all there."""

SEEN_NAME = "release_folder.json"
_UNFINISHED = {".!qb", ".!ut", ".bc!", ".crdownload", ".part", ".partial", ".tmp"}
"""What programs add to a file they are still writing."""

type _Shape = tuple[int, int, int]


@dataclass
class Watched:
    """A profile's folder, as the page is told of it."""

    folder: str
    problem: str = ""
    waiting: list[str] = field(default_factory=list)
    """New, and not known to be all there yet."""


def _shape(path: Path) -> _Shape | None:
    """How much is in `path` and when it last changed; None while there is a
    file in it that something is still writing, or no media."""
    if path.is_file():
        files = [path]
    else:
        files = [
            Path(folder) / name
            for folder, _folders, names in os.walk(path)
            for name in names
        ]
    if any(file.suffix.lower() in _UNFINISHED for file in files):
        return None
    if not is_disc_image(path) and not filter_media_files(files):
        return None
    stats = [file.stat() for file in files]
    return (
        len(files),
        sum(item.st_size for item in stats),
        max(item.st_mtime_ns for item in stats),
    )


class Watcher:
    def __init__(
        self,
        profiles: Profiles,
        drafts: Drafts,
        runs: Runs,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._profiles = profiles
        self._drafts = drafts
        self._runs = runs
        self._clock = clock
        self._shapes: dict[tuple[str, str], tuple[_Shape | None, float]] = {}
        """What each new release looked like, and since when."""
        self._watched: dict[str, Watched] = {}
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(
                target=self._watch, name="nfoforge-web-watcher", daemon=True
            )
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def watched(self, profile: str) -> Watched | None:
        """The profile's folder, once it was looked at."""
        return self._watched.get(profile)

    def _watch(self) -> None:
        while not self._stop.wait(LOOK_SECONDS):
            self.look()

    def look(self) -> None:
        """Look at every profile's folder once."""
        run = self._runs.current()
        if run is not None and not run.ended:
            # it may be renaming what is in there; its job says so only after
            return
        for profile in self._profiles.names():
            try:
                self._look_at(profile)
            except Exception as error:  # the next look may go better
                LOG.error(LOG.LOG_SOURCE.BE, f"Could not watch a folder: {error}")

    def _look_at(self, profile: str) -> None:
        folder = _folder_of(profile)
        if folder is None:
            self._watched.pop(profile, None)
            return
        watched = Watched(str(folder))
        try:
            self._look_in(profile, folder, watched)
        except (OSError, PresetError, ValueError) as error:
            watched.problem = str(error)
        except (ProfileNotFound, ProfileUnavailable):
            watched.problem = "The profile does not load"
        before = self._watched.get(profile)
        if watched.problem and (before is None or before.problem != watched.problem):
            LOG.warning(
                LOG.LOG_SOURCE.BE, f"Folder for new releases: {watched.problem}"
            )
        self._watched[profile] = watched

    def _look_in(self, profile: str, folder: Path, watched: Watched) -> None:
        if not folder.is_dir():
            raise ValueError(f"There is no folder {folder}")
        with os.scandir(folder) as found:
            entries = {
                entry.name: Path(entry.path)
                for entry in found
                if not entry.name.startswith(".")
            }
        config = self._profiles.load(profile)
        store = Path(config.settings.general.working_dir) / SEEN_NAME
        everything = _read_seen(store)
        key = f"{profile}|{folder}"
        if key not in everything:
            _write_seen(store, {**everything, key: sorted(entries)})
            return
        # one that is gone is new again if it comes back
        before = set(everything[key])
        seen = before & set(entries)
        new = [name for name in sorted(entries) if name not in seen]
        mine = (
            {os.path.normcase(job.summary.input_path) for job in profile_jobs(config)}
            if new
            else set()
        )
        now = self._clock()
        for name in new:
            path, mark = entries[name], (key, name)
            if os.path.normcase(path) in mine:
                seen.add(name)  # started by hand, or renamed by its upload
                continue
            try:
                shape = _shape(path)
            except OSError:
                shape = None  # it is being moved, or not ours to read yet
            last, since = self._shapes.get(mark, (None, now))
            if shape is None or shape != last:
                self._shapes[mark] = (shape, now)
                watched.waiting.append(name)
            elif now - since < SETTLED_SECONDS:
                watched.waiting.append(name)
            else:
                # a preset that is gone is said, and the release kept for later
                wanted = _request(config, path)
                # written first: should the start fail, it is not tried forever
                seen.add(name)
                _write_seen(store, {**everything, key: sorted(seen)})
                before = set(seen)
                self._drafts.create(config, wanted)
                LOG.info(LOG.LOG_SOURCE.BE, f"Started a draft of {name}, found new")
        for mark in list(self._shapes):
            if mark[0] == key and mark[1] not in watched.waiting:
                del self._shapes[mark]
        if seen != before:
            _write_seen(store, {**everything, key: sorted(seen)})


def _request(config: ConfigManager, path: Path) -> ReleaseRequest:
    name = config.settings.general.release_folder_preset or None
    preset = find_preset(config.settings, name) if name else None
    given: dict[str, Any] = {
        "path": path,
        "mode": AutomationMode.INTERACTIVE,
        "review": True,
    }
    if preset is None or not preset.trackers:
        given["trackers"] = tuple(usual_trackers(config))
    return build_request(given, preset, preset_name=name)


def _folder_of(profile: str) -> Path | None:
    """The folder the profile watches, read without loading the profile, which
    would load its plugins."""
    path = default_paths().user_configs / f"{profile}.toml"
    try:
        document = tomllib.loads(read_text(path))
    except (OSError, ValueError):
        return None
    general = document.get("general")
    folder = general.get("release_folder") if isinstance(general, dict) else None
    return Path(folder).expanduser() if isinstance(folder, str) and folder else None


def _read_seen(store: Path) -> dict[str, list[str]]:
    try:
        document = json.loads(read_text(store))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as error:
        raise ValueError(f"Could not read {store}: {error}") from error
    if not isinstance(document, dict):
        raise ValueError(f"{store} does not say what was seen")
    return document


def _write_seen(store: Path, seen: Mapping[str, list[str]]) -> None:
    atomic_write_text(store, json.dumps(seen, indent=2))
