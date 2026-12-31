"""Getting a finished release to the folder its torrent client seeds it from.

The folder can be on another machine, such as a share. What is there already is
not sent again: a file with the final name is used as it is, and one that was
sent before the release was renamed gets its new name there. Nothing there is
ever written over or deleted.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
import os
from pathlib import Path
import re
import shutil
import uuid

from nfoforge.backend.torrent_clients.qbittorrent.save_path import (
    render_folder_template,
)
from nfoforge.backend.utils import cancellation
from nfoforge.config.models import AppConfig
from nfoforge.context.processing_context import ProcessingContext
from nfoforge.exceptions import ProcessCancelled

_CHUNK = 8 * 1024 * 1024
_LAST_SEPARATOR = re.compile(r"[\\/][^\\/]*$")

type Progress = Callable[[str, float], None]


class SendError(Exception):
    """The release could not be sent, and why."""


@dataclass(frozen=True, slots=True)
class Destination:
    folder: Path
    root: Path
    """The part of the setting before its first token, which has to be there."""


@dataclass(frozen=True, slots=True)
class Sent:
    folder: Path
    copied: int = 0
    renamed: int = 0
    present: int = 0

    def __str__(self) -> str:
        parts = [
            f"{count} {what}"
            for count, what in (
                (self.copied, "copied"),
                (self.renamed, "there already and renamed"),
                (self.present, "there already"),
            )
            if count
        ]
        return f"The release is in {self.folder} (files: {', '.join(parts)})"


def destination(config: AppConfig, context: ProcessingContext) -> Destination | None:
    """Where the profile sends this release; None when it sends none.

    Raises TrackerClientError for a template that cannot be filled in.
    """
    template = config.general.send_folder.strip()
    if not template:
        return None
    folder = Path(render_folder_template(config, context, template))
    literal, token, _rest = template.partition("{")
    root = (
        Path(_LAST_SEPARATOR.sub(lambda _match: os.sep, literal)) if token else folder
    )
    if not folder.is_absolute():
        raise SendError(f"The folder to send releases to is not a full path: {folder}")
    return Destination(folder, root)


def problem(place: Destination) -> str:
    """Why nothing could be sent there right now; empty when it can.

    The root is never created: a share that is not connected would otherwise
    be filled in as a folder on this machine.
    """
    if not place.root.is_dir():
        return f"The folder to send releases to cannot be reached: {place.root}"
    return ""


def release_files(release: Path) -> dict[Path, Path]:
    """Each file of the release, and its path from the folder the release is in."""
    files = (
        sorted(path for path in release.rglob("*") if path.is_file())
        if release.is_dir()
        else [release]
    )
    return {path: path.relative_to(release.parent) for path in files}


def _same_size(source: Path, other: Path) -> bool:
    return other.is_file() and other.stat().st_size == source.stat().st_size


def _sent_before(
    source: Path, names: Iterable[str], place: Destination
) -> tuple[Path, Path] | None:
    """The file as it was sent under an earlier name, and the folder it was
    looked for in."""
    for base in dict.fromkeys((place.folder, place.root)):
        for name in names:
            if _same_size(source, found := base / name):
                return found, base
    return None


def _drop_empty(folder: Path, base: Path) -> None:
    """Remove the folders a renamed file left empty, up to `base`."""
    while base in folder.parents and not any(folder.iterdir()):
        folder.rmdir()
        folder = folder.parent


def _copy(source: Path, target: Path, report: Callable[[int], None]) -> None:
    """Copy under a passing name, so that a file with the final one is whole."""
    passing = target.with_name(f".nfoforge-{uuid.uuid4().hex[:12]}.part")
    try:
        with source.open("rb") as reader, passing.open("xb") as writer:
            while chunk := reader.read(_CHUNK):
                cancellation.raise_if_cancelled()
                writer.write(chunk)
                report(len(chunk))
            writer.flush()
            os.fsync(writer.fileno())
        if not _same_size(source, passing):
            raise SendError(f"The copy of {source.name} is not the size of the file")
        try:
            # rTorrent's fast resume goes by it
            stat = source.stat()
            os.utime(passing, ns=(stat.st_atime_ns, stat.st_mtime_ns))
        except OSError:
            pass  # not every share takes it
        if target.exists():
            raise SendError(f"Another file has this name already: {target}")
        passing.rename(target)
    finally:
        try:
            passing.unlink(missing_ok=True)
        except OSError:
            pass  # the connection may be what failed


def send_release(
    release: Path,
    place: Destination,
    earlier_names: Mapping[str, Iterable[str]],
    progress: Progress,
    stopping: Callable[[], bool] = lambda: False,
) -> Sent:
    """Have every file of `release` in `place` under its final name.

    `earlier_names` are those a file had before it was renamed, by its path
    now. Files that arrived stay when a later one fails, for the next try.
    """
    if why := problem(place):
        raise SendError(why)
    try:
        files = release_files(release)
        present, renames, copies = 0, [], []
        for source, name in files.items():
            target = place.folder / name
            if _same_size(source, target):
                present += 1
            elif target.exists():
                raise SendError(
                    f"Another file has this name already, or it was not sent whole: "
                    f"{target}"
                )
            elif before := _sent_before(
                source, earlier_names.get(str(source), ()), place
            ):
                renames.append((before, target))
            else:
                copies.append((source, target))

        size = sum(source.stat().st_size for source, _target in copies)
        place.folder.mkdir(parents=True, exist_ok=True)
        if size > (free := shutil.disk_usage(place.folder).free):
            raise SendError(
                f"There is not enough room in {place.folder}: the release needs "
                f"{size / 1024**3:.1f} GiB and {free / 1024**3:.1f} GiB is free"
            )

        for (found, base), target in renames:
            target.parent.mkdir(parents=True, exist_ok=True)
            found.rename(target)
            _drop_empty(found.parent, base)

        done, shown = 0, -1

        def report(count: int) -> None:
            nonlocal done, shown
            if stopping():
                raise ProcessCancelled("The upload was stopped when asked")
            done += count
            if (percent := int(done * 100 / size)) != shown:
                shown = percent
                progress(f"Sending the release to {place.folder}", float(percent))

        for source, target in copies:
            target.parent.mkdir(parents=True, exist_ok=True)
            _copy(source, target, report)
    except OSError as error:
        raise SendError(f"The release could not be sent: {error}") from error
    return Sent(place.folder, len(copies), len(renames), present)
