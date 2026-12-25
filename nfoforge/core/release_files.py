"""What a finished release made, for whoever uploads it by hand: each tracker's
torrent, NFO and title, and the MediaInfo.

The torrents and NFOs are where the run wrote them, under the working folder,
which cleaning up empties. The job keeps the rest, and the NFOs of the trackers
it was not uploaded to.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
import io
from pathlib import Path
from typing import Any
import zipfile

from nfoforge.backend.jobs import SavedJob, said_uploaded
from nfoforge.backend.jobs.assets import read_job_asset
from nfoforge.backend.tracker_run_data import tracker_output_dir
from nfoforge.backend.utils.file_utilities import release_stem
from nfoforge.enums.tracker_selection import TrackerSelection


@dataclass(frozen=True, slots=True)
class TrackerFiles:
    tracker: TrackerSelection
    title: str
    torrent: Path | None
    """None once it was cleaned up."""
    nfo: str
    uploaded: bool
    by_hand: bool
    """Somebody said that it was uploaded, which can be taken back."""


@dataclass(frozen=True, slots=True)
class ReleaseFiles:
    stem: str
    """What the files are called, without an extension."""
    trackers: Sequence[TrackerFiles]
    mediainfo: str
    """Of its first file."""

    def of(self, name: str) -> TrackerFiles | None:
        return next((one for one in self.trackers if one.tracker.name == name), None)


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _nfo(made: Path, release: Mapping[str, Any], directory: Path) -> str:
    try:
        return made.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        kept = read_job_asset(directory, str(release.get("nfo_asset") or ""))
        return (kept or str(release.get("nfo") or "")).replace("\r\n", "\n")


def _mediainfo(media: Mapping[str, Any], directory: Path) -> str:
    assets = _mapping(media.get("mediainfo_assets"))
    first = next(iter(media.get("file_list") or ()), None)
    names = _mapping(assets.get(str(first)))
    text = read_job_asset(directory, str(names.get("text") or "")) or ""
    return text.replace("\r\n", "\n")


def release_files(job: SavedJob, directory: Path) -> ReleaseFiles | None:
    """What the finished `job`, saved in `directory`, made. None for a job that
    never got that far."""
    media = _mapping(job.context.get("media_input"))
    if not job.archived or not media.get("input_path") or not media.get("working_dir"):
        return None
    stem = release_stem(
        Path(media["input_path"]), media.get("input_kind") == "directory"
    )
    shared = _mapping(job.context.get("shared_data"))
    releases = _mapping(shared.get("tracker_release_data"))
    names = dict.fromkeys(
        [*(shared.get("selected_trackers") or ()), *job.uploaded_trackers]
    )
    by_hand = said_uploaded(job)
    found = []
    for name in names:
        if name not in TrackerSelection.__members__:
            continue
        tracker = TrackerSelection[name]
        folder = tracker_output_dir(Path(media["working_dir"]), tracker)
        torrent = folder / f"{stem}.torrent"
        release = _mapping(releases.get(name))
        nfo = _nfo(folder / f"{stem}.nfo", release, directory)
        if not torrent.is_file() and not nfo and not release.get("title"):
            continue
        found.append(
            TrackerFiles(
                tracker,
                str(release.get("title") or ""),
                torrent if torrent.is_file() else None,
                nfo,
                name in job.uploaded_trackers,
                name in by_hand,
            )
        )
    # by name, so none moves when it is said to be uploaded
    found.sort(key=lambda one: str(one.tracker).casefold())
    return ReleaseFiles(stem, found, _mediainfo(media, directory))


def pack_files(files: ReleaseFiles) -> bytes:
    """All of it as a ZIP: a folder for each tracker, and the MediaInfo."""
    packed = io.BytesIO()
    with zipfile.ZipFile(packed, "w", zipfile.ZIP_DEFLATED) as archive:
        for one in files.trackers:
            if one.torrent is not None:
                archive.write(one.torrent, f"{one.tracker}/{files.stem}.torrent")
            if one.nfo:
                archive.writestr(f"{one.tracker}/{files.stem}.nfo", one.nfo)
            if one.title:
                archive.writestr(f"{one.tracker}/title.txt", one.title)
        if files.mediainfo:
            archive.writestr("mediainfo.txt", files.mediainfo)
    return packed.getvalue()
