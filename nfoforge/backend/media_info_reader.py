"""What MediaInfo says about a file, read once and remembered.

MediaInfo opens a file anew for every form it is asked for, and one on a network
share takes seconds. A release needs several forms of each file, and needs them
again when a question is answered or the files have been moved. So all of them are
read together and kept, in memory and on disk (`MediaInfoCache`), for as long as the
file has the same size and modification time.

A share that drops out for a moment is given time to come back: see `_RETRY_AFTER`.

Files are read one after the other: see `parse_media_info`.
"""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from functools import lru_cache
from html import escape
import os
from pathlib import Path
import re
from threading import Lock
import time
import zlib

from pymediainfo import MediaInfo

from nfoforge.backend.media_info_cache import MediaInfoCache
from nfoforge.config.paths import default_paths
from nfoforge.logger.nfo_forge_logger import LOG
from nfotokens.utils.media_info_utils import parse_media_info

_OPTIONS = ("OLDXML", "XML")
"""The layout `MediaInfo(xml)` reads, which libmediainfo renamed in 17.10. A
newer library's "XML" reads back as no tracks at all instead of failing."""

_RETRY_AFTER = (1.0, 4.0)
"""Seconds to wait before each new try of a file that could not be read."""


class MediaInfoError(Exception):
    """A file's MediaInfo cannot be read, or not read back."""


@dataclass(frozen=True, slots=True)
class MediaInfoDump:
    """One file's MediaInfo in every form a release needs."""

    xml: str
    """What `MediaInfo(xml)` rebuilds the object from."""
    text: str
    """What a tracker is sent, from MediaInfo's own formatter."""

    def parsed(self) -> MediaInfo:
        """A `MediaInfo` of its own for every caller."""
        return MediaInfo(self.xml)


_Key = tuple[Path, int, int]


class MediaInfoReader:
    def __init__(
        self, max_entries: int = 256, cache: MediaInfoCache | None = None
    ) -> None:
        self._max_entries = max_entries
        self._cache = cache
        self._entries: OrderedDict[_Key, tuple[bytes, ...]] = OrderedDict()
        self._lock = Lock()

    def read(self, path: Path) -> MediaInfoDump:
        """Raises what opening the file raises, or `MediaInfoError`."""
        return self._read(Path(path), _RETRY_AFTER)

    def _read(self, path: Path, retry_after: Iterable[float]) -> MediaInfoDump:
        for wait in retry_after:
            try:
                return self._read_once(path)
            except (OSError, RuntimeError, MediaInfoError) as error:
                if not _may_pass(path):
                    raise
                LOG.warning(
                    LOG.LOG_SOURCE.BE,
                    f"Could not read {path}, trying again in {wait:g} s: "
                    f"{type(error).__name__}: {error}",
                )
            time.sleep(wait)
        return self._read_once(path)

    def _read_once(self, path: Path) -> MediaInfoDump:
        key = _key(path)
        dump = self._kept(key) or self._moved(key)
        if dump is None:
            dump = self._on_disk(key)
            if dump is None:
                started = time.monotonic()
                dump = _read_file(path)
                LOG.debug(
                    LOG.LOG_SOURCE.BE,
                    f"Read the MediaInfo of {path} in "
                    f"{time.monotonic() - started:.1f} s",
                )
                # still being written while it was read: right for now, not to keep
                if _key(path) != key:
                    return dump
                if self._cache is not None:
                    self._cache.save(*key, dump.xml, dump.text)
        self._keep(key, dump)
        return dump

    def _on_disk(self, key: _Key) -> MediaInfoDump | None:
        found = self._cache.load(*key) if self._cache is not None else None
        if found is None:
            return None
        was, xml, text = found
        dump = MediaInfoDump(xml, text)
        try:
            if str(was) != str(key[0]):
                return _renamed(dump, was, key[0])
            return dump if dump.parsed().general_tracks else None
        except Exception:
            return None  # damaged, so it is read again

    def read_all(
        self,
        paths: Iterable[Path],
        on_read: Callable[[int, int], None] | None = None,
    ) -> dict[Path, MediaInfoDump | Exception]:
        """Several files, in the order given; one that cannot be read has its
        error. `on_read` is told how many are done, and of how many.

        Once one stays unreadable the others get a single try each, so a share
        that is gone does not hold it up for each of them."""
        wanted = list(dict.fromkeys(paths))
        done: dict[Path, MediaInfoDump | Exception] = {}
        retry_after = _RETRY_AFTER
        for number, path in enumerate(wanted, 1):
            try:
                done[path] = self._read(Path(path), retry_after)
            except Exception as error:
                done[path] = error
                if _may_pass(Path(path)):
                    retry_after = ()
            if on_read is not None:
                on_read(number, len(wanted))
        return done

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()

    def _kept(self, key: _Key) -> MediaInfoDump | None:
        with self._lock:
            packed = self._entries.get(key)
            if packed is None:
                return None
            self._entries.move_to_end(key)
        return _unpack(packed)

    def _moved(self, key: _Key) -> MediaInfoDump | None:
        """The dump of the same file from where it was before it was moved or
        copied, with the new place in it."""
        path, size, modified = key
        with self._lock:
            found = next(
                (
                    (old, packed)
                    for (old, *was), packed in reversed(self._entries.items())
                    if old.name == path.name and was == [size, modified]
                ),
                None,
            )
        if found is None:
            return None
        return _renamed(_unpack(found[1]), found[0], path)

    def _keep(self, key: _Key, dump: MediaInfoDump) -> None:
        packed = tuple(
            zlib.compress(form.encode("utf-8", "surrogatepass"), 1)
            for form in (dump.xml, dump.text)
        )
        with self._lock:
            self._entries[key] = packed
            self._entries.move_to_end(key)
            while len(self._entries) > self._max_entries:
                self._entries.popitem(last=False)


def _unpack(packed: tuple[bytes, ...]) -> MediaInfoDump:
    return MediaInfoDump(
        *(zlib.decompress(form).decode("utf-8", "surrogatepass") for form in packed)
    )


def _key(path: Path) -> _Key:
    stat = path.stat()
    return path, stat.st_size, stat.st_mtime_ns


def _may_pass(path: Path) -> bool:
    """Whether a file that could not be read may be readable in a moment: not
    when it is not there, or when there is no MediaInfo to read it with."""
    if _library() is None:
        return False
    try:
        path.stat()
    except FileNotFoundError:
        # with its share gone too, nothing says the file is
        return not os.path.exists(path.anchor or ".")
    except OSError:
        pass
    return True


@lru_cache(maxsize=1)
def _library() -> str | None:
    """The version of MediaInfo that reads the files."""
    try:
        return str(MediaInfo.get_library_version())
    except Exception:
        return None


def _read_file(path: Path) -> MediaInfoDump:
    text = parse_media_info(path, full=False, output="", legacy_stream_display=True)
    return MediaInfoDump(_xml(path), str(text))


def _xml(path: Path) -> str:
    """The file's MediaInfo as XML, taken only once it reads back."""
    errors: list[str] = []
    for option in _OPTIONS:
        try:
            xml = parse_media_info(path, output=option, legacy_stream_display=True)
            # every valid dump has a General track
            if isinstance(xml, str) and MediaInfo(xml).general_tracks:
                return xml
            errors.append(f"{option}: no tracks when read back")
        except Exception as error:
            errors.append(f"{option}: {error}")
    raise MediaInfoError(f"No readable MediaInfo for '{path}' ({'; '.join(errors)})")


def _renamed(dump: MediaInfoDump, old: Path, new: Path) -> MediaInfoDump | None:
    """`dump` for the same file at `new`; None when that cannot be said for sure."""
    if str(old) not in dump.text:
        return None
    xml = dump.xml
    for tag, value in (("Complete_name", new), ("Folder_name", new.parent)):
        said = escape(str(value), quote=False)
        xml = re.sub(
            rf"(?<=<{tag}>)[^<]*", lambda _match, said=said: said, xml, count=1
        )
    moved = MediaInfoDump(xml, dump.text.replace(str(old), str(new), 1))
    general = moved.parsed().general_tracks
    return moved if general and general[0].complete_name == str(new) else None


MEDIA_INFO = MediaInfoReader(
    cache=MediaInfoCache(lambda: default_paths().cache / "mediainfo", _library)
)
"""Shared by every release and by the plugins."""
