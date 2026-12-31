"""Getting a finished release to the folder its torrent client seeds it from.

The folder can be on another machine: a share, or a remote that rclone knows
(`seedbox:movies`). What is there already is
not sent again: a file with the final name is used as it is, and one that was
sent before the release was renamed gets its new name there. Nothing there is
ever written over or deleted.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import re
import shutil

from nfoforge.backend.torrent_clients.qbittorrent.save_path import (
    render_folder_template,
)
from nfoforge.backend.utils import cancellation
from nfoforge.backend.utils.rclone import Rclone, RcloneError, join, remote_name
from nfoforge.config.models import AppConfig
from nfoforge.context.processing_context import ProcessingContext
from nfoforge.exceptions import ProcessCancelled

_CHUNK = 8 * 1024 * 1024
_LAST_SEPARATOR = re.compile(r"[\\/][^\\/]*$")

_TAKEN = "Another file has this name already, or it was not sent whole: {}"

type Progress = Callable[[str, float], None]


class SendError(Exception):
    """The release could not be sent, and why."""


@dataclass(frozen=True, slots=True)
class Destination:
    folder: Path
    root: Path
    """The part of the setting before its first token, which has to be there."""


@dataclass(frozen=True, slots=True)
class RemoteDestination:
    """The same, for a remote of rclone's."""

    folder: str
    root: str
    rclone: Rclone | None
    """None when there is no rclone."""


@dataclass(frozen=True, slots=True)
class Sent:
    folder: Path | str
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


def destination(
    config: AppConfig, context: ProcessingContext
) -> Destination | RemoteDestination | None:
    """Where the profile sends this release; None when it sends none.

    Raises TrackerClientError for a template that cannot be filled in.
    """
    template = config.general.send_folder.strip()
    if not template:
        return None
    return _destination(
        template,
        render_folder_template(config, context, template),
        config.dependencies.rclone,
    )


def _destination(
    template: str, folder: str, program: Path | None
) -> Destination | RemoteDestination:
    root, token, _rest = template.partition("{")
    if remote_name(template):
        return RemoteDestination(
            folder,
            re.sub(r"[^:/]*$", "", root) if token else folder,
            Rclone(program) if program and program.is_file() else None,
        )
    if token:
        root = _LAST_SEPARATOR.sub(lambda _match: os.sep, root)
    if not Path(root).is_absolute():
        raise SendError(
            f"The folder to send releases to is not a full path: {folder or template}"
        )
    return Destination(Path(folder), Path(root))


def fixed_folder(
    template: str, program: Path | None
) -> Destination | RemoteDestination | None:
    """The part of the setting that is the same for every release; None when it
    is empty."""
    if not (template := template.strip()):
        return None
    place = _destination(template, template, program)
    if isinstance(place, RemoteDestination):
        return RemoteDestination(place.root, place.root, place.rclone)
    return Destination(place.root, place.root)


def try_folder(template: str, program: Path | None) -> str:
    """Look for the setting's folder without changing anything there, and say
    what was found. Raises SendError when nothing could be sent."""
    place = fixed_folder(template, program)
    if place is None:
        raise SendError("Enter a folder first")
    if why := problem(place):
        raise SendError(why)
    try:
        if isinstance(place, Destination):
            free: int | None = shutil.disk_usage(place.root).free
        else:
            free = _reach(place).free_space(place.root)
    except (RcloneError, OSError) as error:
        raise SendError(f"The folder cannot be reached: {error}") from error
    room = "" if free is None else f", with {free / 1024**3:,.0f} GiB free"
    return f"{place.root} is there{room}"


def _reach(place: RemoteDestination) -> Rclone:
    """Connect to the remote, and see that its folder is there."""
    if place.rclone is None:
        raise SendError(problem(place))
    if not place.rclone.has_folder(place.root):
        raise SendError(f"The folder to send releases to does not exist: {place.root}")
    return place.rclone


def problem(place: Destination | RemoteDestination) -> str:
    """Why nothing could be sent there right now; empty when it can. A remote
    is not connected to for it.

    The root is never created: a share that is not connected would otherwise
    be filled in as a folder on this machine.
    """
    if isinstance(place, RemoteDestination):
        name = remote_name(place.root)
        if place.rclone is None:
            return (
                f"Releases are sent to {name} with rclone, which was not found. Install "
                "it, or give its path in Settings under Tools."
            )
        try:
            if version := place.rclone.too_old():
                return (
                    f"rclone {version} is too old to send releases with. Install 1.65 "
                    "or newer from rclone.org: a system's own package is often older."
                )
            if name not in place.rclone.remotes():
                return (
                    f"rclone has no remote with the name {name}. Add it with "
                    "`rclone config`, as the user that NfoForge runs as."
                )
        except RcloneError as error:
            return str(error)
        return ""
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


def _passing(target: Path) -> Path:
    """The name `target` has until it is whole: the same one at every try."""
    digest = hashlib.sha256(target.name.encode("utf-8", "surrogatepass")).hexdigest()
    return target.with_name(f".nfoforge-{digest[:12]}.part")


def _copy(source: Path, target: Path, report: Callable[[int], None]) -> None:
    """Copy under a passing name, so that a file with the final one is whole."""
    passing = _passing(target)
    # one that ended with NfoForge itself, or with the connection, is still there
    passing.unlink(missing_ok=True)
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


def _check_room(folder: Path | str, size: int, free: int | None) -> None:
    if free is not None and size > free:
        raise SendError(
            f"There is not enough room in {folder}: the release needs "
            f"{size / 1024**3:.1f} GiB and {free / 1024**3:.1f} GiB is free"
        )


def _time_left(seconds: float | None) -> str:
    if not seconds or seconds < 60:
        return ""
    hours, minutes = divmod(round(seconds / 60), 60)
    return f", about {f'{hours} h ' if hours else ''}{minutes} min left"


def _send_to_remote(
    release: Path,
    place: RemoteDestination,
    earlier_names: Mapping[str, Iterable[str]],
    progress: Progress,
    stopping: Callable[[], bool],
) -> Sent:
    """`send_release` with rclone."""
    rclone = _reach(place)

    files = {name.as_posix(): path for path, name in release_files(release).items()}
    sizes = {name: path.stat().st_size for name, path in files.items()}
    there = rclone.sizes(place.folder, files)
    missing = [name for name in files if name not in there]
    for name, size in there.items():
        if size != sizes[name]:
            raise SendError(_TAKEN.format(join(place.folder, name)))

    before = {
        name: [Path(old).as_posix() for old in earlier_names.get(str(files[name]), ())]
        for name in missing
    }
    renames: dict[str, tuple[str, str]] = {}
    for base in dict.fromkeys((place.folder, place.root)):
        found = rclone.sizes(
            base, dict.fromkeys(old for olds in before.values() for old in olds)
        )
        for name, olds in before.items():
            for old in olds:
                if name not in renames and found.get(old) == sizes[name]:
                    renames[name] = (base, old)
    copies = [name for name in missing if name not in renames]
    total = sum(sizes[name] for name in copies)
    if copies:
        _check_room(place.folder, total, rclone.free_space(place.root))

    for name, (base, old) in renames.items():
        rclone.rename(join(base, old), join(place.folder, name))
    for base, folder in dict.fromkeys(
        (base, old.partition("/")[0]) for base, old in renames.values() if "/" in old
    ):
        rclone.drop_empty(join(base, folder))

    if copies:
        # one that ended with NfoForge itself had no chance to
        rclone.drop_partial(place.folder, copies)
        try:
            rclone.copy(
                release.parent,
                place.folder,
                copies,
                lambda sent, left: progress(
                    f"Sending the release to {place.folder}{_time_left(left)}",
                    min(sent * 100 / total, 100.0) if total else 100.0,
                ),
                stopping,
            )
        except (RcloneError, ProcessCancelled):
            rclone.drop_partial(place.folder, copies)
            if release.is_dir():
                rclone.drop_empty(join(place.folder, release.name))
            raise
    return Sent(place.folder, len(copies), len(renames), len(there))


def send_release(
    release: Path,
    place: Destination | RemoteDestination,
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
    if isinstance(place, RemoteDestination):
        try:
            return _send_to_remote(release, place, earlier_names, progress, stopping)
        except (RcloneError, OSError) as error:
            raise SendError(f"The release could not be sent: {error}") from error
    try:
        files = release_files(release)
        present, renames, copies = 0, [], []
        for source, name in files.items():
            target = place.folder / name
            if _same_size(source, target):
                present += 1
            elif target.exists():
                raise SendError(_TAKEN.format(target))
            elif before := _sent_before(
                source, earlier_names.get(str(source), ()), place
            ):
                renames.append((before, target))
            else:
                copies.append((source, target))

        size = sum(source.stat().st_size for source, _target in copies)
        place.folder.mkdir(parents=True, exist_ok=True)
        _check_room(place.folder, size, shutil.disk_usage(place.folder).free)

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
