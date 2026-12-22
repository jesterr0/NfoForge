"""What a profile has, read for showing: its trackers, its presets, its jobs.

The command line prints these and the web UI's server returns them as JSON;
both read them here so the two never disagree.
"""

from __future__ import annotations

from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any, cast

from nfoforge.backend.jobs import JobListing, list_jobs
from nfoforge.backend.media_search import MediaSearchBackEnd
from nfoforge.backend.utils.title_inference import MediaTitleInferer
from nfoforge.config.config import ConfigManager
from nfoforge.config.presets import RunPreset
from nfoforge.core.config_check import OPTIONAL_CREDENTIALS, tracker_credentials
from nfoforge.core.metadata.resolve import MediaSearchJobResult, run_media_search
from nfoforge.core.trackers.validate import resolve_tracker_names
from nfoforge.core.workflow.steps import collect_media_files


@dataclass(frozen=True, slots=True)
class TrackerRow:
    code: str
    name: str
    uploads: bool
    credentials: str
    """"set", "none", or "N of M" required credentials filled in."""
    nfo_template: str


def credentials_state(info: object) -> str:
    """How many of a tracker's required credentials are filled in."""
    values = [
        value
        for name, value in tracker_credentials(info).items()
        if name not in OPTIONAL_CREDENTIALS
    ]
    filled = sum(bool(value) for value in values)
    if not values or filled == len(values):
        return "set"
    return "none" if not filled else f"{filled} of {len(values)}"


def tracker_rows(config: ConfigManager) -> list[TrackerRow]:
    """The profile's trackers, in its order. Never a credential's value."""
    settings = config.settings
    tracker_map = settings.trackers.by_selection()
    trackers, _ = resolve_tracker_names(
        [tracker.name for tracker in tracker_map], tracker_map, settings.trackers.order
    )
    rows = []
    for tracker in trackers:
        info = tracker_map[tracker]
        rows.append(
            TrackerRow(
                code=tracker.short_name,
                name=str(tracker),
                uploads=bool(info.upload_enabled),
                credentials=credentials_state(info),
                nfo_template=info.nfo_template or "",
            )
        )
    return rows


def preset_value(name: str, value: object, settings: Any) -> str:
    """A preset's setting as it reads in the profile."""
    if name == "trackers":
        tracker_map = settings.trackers.by_selection()
        named = cast("tuple[str, ...]", value)
        known, unknown = resolve_tracker_names(named, tracker_map)
        return ", ".join(
            [t.short_name for t in known] + [f"{n} (unknown)" for n in unknown]
        )
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, dict):
        pairs = cast("dict[str, object]", value)
        return ", ".join(f"{key}={item}" for key, item in pairs.items())
    return str(value)


def preset_settings(config: ConfigManager) -> dict[str, dict[str, str]]:
    """Each preset, and only the settings it gives (the rest come from the
    profile), as they read in the profile."""
    settings = config.settings
    presets: dict[str, RunPreset] = settings.presets
    shown: dict[str, dict[str, str]] = {}
    for name, preset in presets.items():
        shown[name] = {
            item.name: preset_value(item.name, getattr(preset, item.name), settings)
            for item in fields(preset)
            if getattr(preset, item.name) not in (None, (), {})
        }
    return shown


def profile_jobs(config: ConfigManager) -> list[JobListing]:
    """The jobs saved in the profile's working folder, newest first."""
    return list_jobs([Path(config.settings.general.working_dir)])


class JobNotFound(LookupError):
    pass


class JobAmbiguous(LookupError):
    def __init__(self, reference: str, count: int) -> None:
        super().__init__(f"{reference!r} matches {count} jobs; give more of the id")


def find_job(listings: list[JobListing], reference: str) -> JobListing:
    """A job by its id, or an unambiguous start of one."""
    exact = [job for job in listings if reference in {job.job_id, job.path.name}]
    matches = exact or [
        job
        for job in listings
        if job.job_id.startswith(reference) or job.path.name.startswith(reference)
    ]
    if len(matches) == 1:
        return matches[0]
    if not matches:
        raise JobNotFound(reference)
    raise JobAmbiguous(reference, len(matches))


def search_release(
    config: ConfigManager, path: Path, query: str | None = None
) -> MediaSearchJobResult:
    """What TMDB matches the release at `path`, searching for `query` or the
    title inferred from it. A path with no media raises `WorkflowError`."""
    files = collect_media_files(path, settle_playlist=False)
    query = query or MediaTitleInferer().infer(path, video_files=tuple(files)).title
    settings = config.settings
    backend = MediaSearchBackEnd(
        language=settings.general.tmdb_language,
        timeout=settings.general.timeout,
        api_key=settings.api_keys.tmdb_api_key,
    )
    return run_media_search(
        backend, query, path, tuple(files), settings.general.media_search_mode
    )
