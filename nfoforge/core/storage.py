"""What the working folder takes up, and clearing out what is no longer needed.

Two kinds of things. *Generated files* are what a run makes on its way
(screenshots, torrents, NFOs), found by the same rules as the desktop app's
Clean Up. *Finished releases* are the saved jobs of what was uploaded: without
one, its release can no longer be sent to more trackers.

What a release that is not finished still points to is never cleared, whatever
its age, and neither is anything that changed within the days asked for (one at
least), which leaves another NfoForge's run alone.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import shutil
import time
from typing import Any

from nfoforge.backend.jobs import delete_job, load_job
from nfoforge.backend.jobs.store import JOB_DOCUMENT_NAME, JobStoreError
from nfoforge.backend.utils.working_dir import (
    cleanable_items,
    cleanup_items_size,
    jobs_dir,
)
from nfoforge.config.config import ConfigManager
from nfoforge.core.listings import profile_jobs
from nfoforge.enums.automation import JobState
from nfoforge.logger.nfo_forge_logger import LOG

DEFAULT_DAYS = 30
_DAY = 24 * 60 * 60
_LONGEST_PATH = 4096


class StorageError(RuntimeError):
    """Nothing was cleared; the message says why."""


@dataclass(slots=True)
class Pile:
    """Things of one kind, and what they take up."""

    items: list[Path] = field(default_factory=list)
    size: int = 0

    @classmethod
    def of(cls, items: list[Path]) -> Pile:
        return cls(items, cleanup_items_size(items))


@dataclass(slots=True)
class Usage:
    folder: Path
    generated: Pile
    """All generated files."""
    old_generated: Pile
    """Those that can be cleared."""
    in_use: int
    """How many old ones stay, for a release that is not finished."""
    finished: Pile
    """All finished releases."""
    old_finished: Pile


@dataclass(slots=True)
class Cleared:
    items: int = 0
    size: int = 0
    problems: list[str] = field(default_factory=list)


def _strings(value: Any) -> Iterator[str]:
    if isinstance(value, dict):
        for child in value.values():
            yield from _strings(child)
    elif isinstance(value, list):
        for child in value:
            yield from _strings(child)
    elif isinstance(value, str):
        yield value


def _spelled(path: str | Path) -> str:
    return os.path.normcase(os.path.normpath(path))


def _paths_in_use(working_dir: Path) -> set[str]:
    """Every path a release that is not finished names. StorageError when one
    cannot be read: what it needs is then not known."""
    used: set[str] = set()
    for document in jobs_dir(working_dir).glob(f"*/{JOB_DOCUMENT_NAME}"):
        try:
            job = json.loads(document.read_text(encoding="utf-8"))
        except FileNotFoundError:
            continue  # deleted meanwhile
        except (OSError, ValueError) as error:
            raise StorageError(
                f"The saved release {document.parent.name} can't be read, so what it "
                f"still needs is not known: {error}"
            ) from error
        if isinstance(job, dict) and job.get("state") == JobState.COMPLETE:
            continue
        used.update(
            _spelled(text)
            for text in _strings(job)
            if len(text) <= _LONGEST_PATH and "\n" not in text and os.path.isabs(text)
        )
    return used


def _needed(item: Path, used: set[str]) -> bool:
    names = {_spelled(item), _spelled(os.path.realpath(item))}
    return any(
        path == name or path.startswith(name + os.sep)
        for name in names
        for path in used
    )


def _changed(item: Path) -> float:
    """When anything in `item` last changed. Now, when that can't be told."""
    try:
        newest = item.stat(follow_symlinks=False).st_mtime
        if item.is_dir(follow_symlinks=False):
            for root, _folders, files in os.walk(item):
                for path in (root, *(os.path.join(root, name) for name in files)):
                    newest = max(newest, os.stat(path, follow_symlinks=False).st_mtime)
    except OSError:
        return time.time()
    return newest


def _finished(config: ConfigManager) -> list[Path]:
    """The uploaded releases, without those that may or may not have reached a
    tracker: a person still has to settle these."""
    found = []
    for job in profile_jobs(config):
        if job.state is not JobState.COMPLETE:
            continue
        try:
            if not load_job(job.path).uncertain_trackers:
                found.append(job.path)
        except JobStoreError:
            continue
    return found


def usage(config: ConfigManager, days: int = DEFAULT_DAYS) -> Usage:
    """What is there, and what of it is older than `days` and not needed."""
    if days < 1:
        raise ValueError("Give at least 1 day")
    before = time.time() - days * _DAY
    folder = Path(config.settings.general.working_dir)
    generated = cleanable_items(folder, config.paths.state_root)
    old = [item for item in generated if _changed(item) < before]
    used = _paths_in_use(folder) if old else set()
    free = [item for item in old if not _needed(item, used)]
    finished = _finished(config)
    return Usage(
        folder=folder,
        generated=Pile.of(generated),
        old_generated=Pile.of(free),
        in_use=len(old) - len(free),
        finished=Pile.of(finished),
        old_finished=Pile.of([job for job in finished if _changed(job) < before]),
    )


def clear(
    config: ConfigManager,
    days: int = DEFAULT_DAYS,
    *,
    finished: bool = False,
    idle: Callable[[str], bool] = lambda _job: True,
) -> Cleared:
    """Delete the old generated files and, with `finished`, the old finished
    releases. `idle` says of a job, by its folder's name, whether nothing works
    on it. What can't be deleted is said and left."""
    found = usage(config, days)
    cleared = Cleared()
    jobs = [job for job in found.old_finished.items if finished and idle(job.name)]
    for item in (*found.old_generated.items, *jobs):
        size = cleanup_items_size([item])
        try:
            if item in jobs:
                delete_job(item)
            elif item.is_dir(follow_symlinks=False):
                shutil.rmtree(item)
            else:
                item.unlink(missing_ok=True)
        except FileNotFoundError:
            continue
        except (OSError, JobStoreError) as error:
            cleared.problems.append(f"{item.name}: {error}")
            continue
        cleared.items += 1
        cleared.size += size
    LOG.info(
        LOG.LOG_SOURCE.BE,
        f"Cleared {cleared.items} item(s), {cleared.size} bytes, from {found.folder}",
    )
    return cleared
