"""MediaInfo kept on disk, so a file on a slow share is read once and not again
after a restart.

One file for each media file, with MediaInfo's OLDXML and its text. A media file is
known by its name, size and modification time, so it is found again after a move.
All of it can be deleted at any time: what is missing is read again.
"""

from __future__ import annotations

from collections.abc import Callable
import gzip
import hashlib
import json
import os
from pathlib import Path
from threading import Lock
from typing import Any
import zlib

import shortuuid

from nfoforge.logger.nfo_forge_logger import LOG

_FORMAT = 1
_SUFFIX = ".json.gz"
_PRUNE_EVERY = 200


class MediaInfoCache:
    """Nothing here raises: without a cache a file is only read again."""

    def __init__(
        self,
        folder: Callable[[], Path],
        library: Callable[[], str | None],
        max_entries: int = 5000,
    ) -> None:
        """`folder` is asked each time, as the data folder is not known when this
        is imported. `library` is the version of MediaInfo, None when it cannot
        be told: another version can say something else about the same file."""
        self._folder = folder
        self._library = library
        self._max_entries = max_entries
        self._written = 0
        self._told = False
        self._lock = Lock()

    def load(
        self, path: Path, size: int, modified: int
    ) -> tuple[Path, str, str] | None:
        """Where the file was when it was read, its XML and its text."""
        library = self._library()
        if library is None:
            return None
        entry = self._entry(path, size, modified)
        try:
            saved: Any = json.loads(gzip.decompress(entry.read_bytes()))
            found = (Path(saved["path"]), saved["xml"], saved["text"])
            known = [saved[key] for key in ("format", "library", "size", "modified")]
        except FileNotFoundError:
            return None
        except (
            OSError,
            EOFError,
            ValueError,
            KeyError,
            TypeError,
            zlib.error,
        ) as error:
            LOG.debug(LOG.LOG_SOURCE.BE, f"{entry} is not used: {error}")
            return None
        if known != [_FORMAT, library, size, modified] or found[0].name != path.name:
            return None
        if not all(isinstance(form, str) and form for form in found[1:]):
            return None
        try:
            os.utime(entry)  # what is not used for longest goes first
        except OSError:
            pass
        return found

    def save(self, path: Path, size: int, modified: int, xml: str, text: str) -> None:
        library = self._library()
        if library is None:
            return
        entry = self._entry(path, size, modified)
        # under a name of its own first, so nobody reads half of it
        draft = entry.with_name(f"{entry.name}.{shortuuid.uuid()}.tmp")
        try:
            content = json.dumps(
                {
                    "format": _FORMAT,
                    "library": library,
                    "path": str(path),
                    "size": size,
                    "modified": modified,
                    "xml": xml,
                    "text": text,
                }
            ).encode("ascii")
            entry.parent.mkdir(parents=True, exist_ok=True)
            try:
                draft.write_bytes(gzip.compress(content, 5))
                draft.replace(entry)
            except OSError:
                draft.unlink(missing_ok=True)
                raise
        except OSError as error:
            if not self._told:
                self._told = True
                LOG.warning(
                    LOG.LOG_SOURCE.BE,
                    f"What MediaInfo says could not be kept in {entry.parent}, so "
                    f"files are read again after a restart: {error}",
                )
            return
        with self._lock:
            self._written += 1
            due = self._written % _PRUNE_EVERY == 1
        if due:
            self._prune(entry.parent)

    def _entry(self, path: Path, size: int, modified: int) -> Path:
        known_by = json.dumps([path.name, size, modified])
        digest = hashlib.sha256(known_by.encode("ascii")).hexdigest()
        return self._folder() / f"{digest[:40]}{_SUFFIX}"

    def _prune(self, folder: Path) -> None:
        """Delete the entries not used for longest, when there are too many."""
        try:
            with os.scandir(folder) as found:
                entries = [
                    (item.stat().st_mtime, item.path)
                    for item in found
                    if item.name.endswith(_SUFFIX)
                ]
            entries.sort(reverse=True)
            for _used, entry in entries[self._max_entries :]:
                Path(entry).unlink(missing_ok=True)
        except OSError as error:
            LOG.debug(LOG.LOG_SOURCE.BE, f"{folder} was not tidied up: {error}")
