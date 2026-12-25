"""An uploaded release's job: sending it to more trackers, and settling the
uploads nobody could confirm.

Its base torrent stands for the release, whose files may be gone by now, and
the trackers that have it, or may, are never sent it again.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import Path
import shutil
from typing import Any

from nfoforge.backend.jobs.assets import archived_base_is_valid, base_torrent_path
from nfoforge.backend.jobs.codec import reselect_trackers
from nfoforge.backend.jobs.models import SavedJob
from nfoforge.backend.jobs.store import (
    JOB_DOCUMENT_NAME,
    load_job,
    prune_unreferenced_nfos,
)
from nfoforge.context.processing_context import ProcessingContext
from nfoforge.enums.tracker_selection import TrackerSelection

_KEPT_DOCUMENT_NAME = "archive.json"
"""The archive as it was before it was opened for more trackers."""


def tracker_members(names: Iterable[str]) -> set[TrackerSelection]:
    """The trackers saved as `names`, without any NfoForge no longer has."""
    return {
        TrackerSelection[name] for name in names if name in TrackerSelection.__members__
    }


def attach_archived_base(
    job: SavedJob, directory: Path, context: ProcessingContext
) -> bool:
    """Have `context` upload from the archive's own torrent. False, changing
    nothing, when it is missing or is not the one that was saved."""
    stored = base_torrent_path(directory)
    details = job.context.get("base_torrent")
    snapshot: Any = details.get("snapshot") if isinstance(details, dict) else None
    if stored is None or not archived_base_is_valid(stored, snapshot):
        return False
    media_input = context.media_input
    content_size = snapshot.get("content_size")
    if isinstance(content_size, int):
        media_input.content_size = content_size
    mode = snapshot.get("mode")
    if mode in {"singlefile", "multifile"}:
        media_input.input_kind = "directory" if mode == "multifile" else "file"
    context.shared_data.base_torrent = stored
    return True


def load_archived(job: SavedJob, directory: Path, context: ProcessingContext) -> bool:
    """`attach_archived_base`, and say in `context` which archive this is and
    which trackers must not be sent to."""
    if not attach_archived_base(job, directory, context):
        return False
    context.loaded_job_path = directory
    context.loaded_job_archived = True
    context.loaded_uploaded_trackers = tracker_members(job.uploaded_trackers)
    context.loaded_uncertain_trackers = tracker_members(job.uncertain_trackers)
    return True


def _summarize(job: SavedJob) -> None:
    """Bring the summary's settled trackers in line with the job's."""
    job.summary.uploaded_trackers = sorted(
        map(str, tracker_members(job.uploaded_trackers))
    )
    job.summary.uncertain_trackers = sorted(
        map(str, tracker_members(job.uncertain_trackers))
    )


def settle_uncertain(job: SavedJob, landed: Mapping[str, bool]) -> None:
    """Say of uploads nobody could confirm, by the tracker's name, whether they
    are there. The caller writes the job.

    One that never landed can run again. Its title, NFO and image host were
    kept in the context for this (see `codec.filter_context_document`).
    """
    unknown = sorted(set(landed) - set(job.uncertain_trackers))
    if unknown:
        raise ValueError(f"There is nothing to settle for {', '.join(unknown)}")
    job.uncertain_trackers = [
        name for name in job.uncertain_trackers if name not in landed
    ]
    job.uploaded_trackers = sorted(
        {*job.uploaded_trackers, *(name for name, there in landed.items() if there)}
    )
    runnable = tracker_members(name for name, there in landed.items() if not there)
    if runnable:
        job.context = reselect_trackers(job.context, sorted(runnable, key=str))
        # Only what was taken: a tracker whose title and NFO are gone is not,
        # and the summary must not claim the job covers it.
        shared = job.context.get("shared_data")
        selected = shared.get("selected_trackers") if isinstance(shared, dict) else None
        accepted = {
            str(tracker) for tracker in runnable if tracker.name in (selected or ())
        }
        # display values here, member names in the context
        job.summary.trackers = sorted({*job.summary.trackers, *accepted})
    _summarize(job)


def said_uploaded(job: SavedJob) -> set[str]:
    """The trackers, by name, that somebody said have the release. Their titles
    and NFOs are kept, unlike those of the ones NfoForge uploaded to."""
    shared = job.context.get("shared_data")
    kept = shared.get("tracker_release_data") if isinstance(shared, dict) else None
    return set(job.uploaded_trackers) & set(kept or ())


def mark_uploaded(job: SavedJob, name: str, there: bool) -> None:
    """Say that a release was uploaded to the tracker `name` by hand, so it is
    not sent there again, or with `there` False take that back. The caller
    writes the job."""
    shared = job.context.get("shared_data")
    selected = shared.get("selected_trackers") if isinstance(shared, dict) else None
    if not job.archived or not isinstance(shared, dict):
        raise ValueError("This release is not finished")
    if there:
        if name not in (selected or ()):
            raise ValueError(f"{name} is not one it was still to be uploaded to")
        label = str(TrackerSelection[name])
        left = [one for one in selected or () if one != name]
        job.context = {
            **job.context,
            "shared_data": {**shared, "selected_trackers": left},
        }
        job.uploaded_trackers = sorted({*job.uploaded_trackers, name})
        job.summary.trackers = [one for one in job.summary.trackers if one != label]
    else:
        if name not in said_uploaded(job):
            raise ValueError(f"Nobody said it was uploaded to {name} by hand")
        tracker = TrackerSelection[name]
        job.context = reselect_trackers(job.context, [tracker])
        job.uploaded_trackers = [one for one in job.uploaded_trackers if one != name]
        job.summary.trackers = sorted({*job.summary.trackers, str(tracker)})
    _summarize(job)


def hold_uncertain(job: SavedJob, names: Iterable[str]) -> None:
    """Take uploads that were cut off as ones nobody can confirm."""
    cut_off = set(names) - set(job.uploaded_trackers)
    job.uncertain_trackers = sorted({*job.uncertain_trackers, *cut_off})
    held = set(map(str, tracker_members(cut_off)))
    job.summary.trackers = [name for name in job.summary.trackers if name not in held]
    _summarize(job)


# -- working on one, with the way back kept ---------------------------------
def keep_archive(directory: Path) -> None:
    """Keep the archive as it is, for `restore_archive`."""
    shutil.copy2(directory / JOB_DOCUMENT_NAME, directory / _KEPT_DOCUMENT_NAME)


def restore_archive(directory: Path) -> None:
    """Put the archive back as `keep_archive` found it."""
    kept = directory / _KEPT_DOCUMENT_NAME
    if not kept.is_file():
        return
    kept.replace(directory / JOB_DOCUMENT_NAME)
    prune_unreferenced_nfos(directory, load_job(directory).context)


def forget_kept_archive(directory: Path) -> None:
    (directory / _KEPT_DOCUMENT_NAME).unlink(missing_ok=True)
