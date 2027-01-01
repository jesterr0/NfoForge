"""What a profile has, read for showing: its trackers, presets, plugins and jobs.

The command line prints these and the web UI's server returns them as JSON;
both read them here so the two never disagree.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any, cast

from nfoforge.backend.jobs import JobListing, list_jobs
from nfoforge.backend.media_search import MediaSearchBackEnd
from nfoforge.backend.utils.enc0re_client import Enc0re, Enc0reError, sites_of
from nfoforge.backend.utils.title_inference import MediaTitleInferer
from nfoforge.config.config import ConfigManager
from nfoforge.config.presets import RunPreset
from nfoforge.core.config_check import required_credentials
from nfoforge.core.metadata.resolve import (
    MediaSearchJobResult,
    run_id_search,
    run_media_search,
)
from nfoforge.core.trackers.options import upload_options
from nfoforge.core.trackers.validate import resolve_tracker_names
from nfoforge.core.workflow.steps import collect_media_files
from nfoforge.enums.tracker_selection import TrackerSelection
from nfoforge.exceptions import MediaSearchError, MediaSearchUnavailableError
from nfoforge.plugins.api import PluginDefinition


@dataclass(frozen=True, slots=True)
class TrackerRow:
    key: str
    """Its name in a saved job."""
    code: str
    name: str
    uploads: bool
    credentials: str
    """"set", "none", or "N of M" required credentials filled in."""
    nfo_template: str
    ticked: bool = False
    """Picked for a new upload until somebody says otherwise."""
    options: list[dict[str, Any]] = field(default_factory=list)
    """What an upload says of itself, as the profile has it (`upload_options`)."""


def usual_trackers(config: ConfigManager) -> list[str]:
    """The trackers a new release goes to when nobody says, by their code: the
    ones ticked for it, or with none ticked all that can be uploaded to. One
    with uploads off needs no credentials: only its files are made."""
    rows = tracker_rows(config)
    ticked = [
        row.code
        for row in rows
        if row.ticked and (row.credentials == "set" or not row.uploads)
    ]
    return ticked or [
        row.code for row in rows if row.uploads and row.credentials == "set"
    ]


def credentials_state(tracker: TrackerSelection, info: object) -> str:
    """How many of a tracker's required credentials are filled in."""
    values = list(required_credentials(tracker, info).values())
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
                key=tracker.name,
                code=tracker.short_name,
                name=str(tracker),
                uploads=bool(info.upload_enabled),
                credentials=credentials_state(tracker, info),
                nfo_template=info.nfo_template or "",
                ticked=bool(info.enabled),
                options=upload_options(tracker, info),
            )
        )
    return rows


PLUGIN_SLOTS: Mapping[str, str] = {
    "wizard_page": "Input",
    "token_replacer": "Token replacer",
    "pre_upload": "Pre-upload",
    "post_upload": "Post-upload",
    "metadata_transformer": "Metadata transformer",
    "image_host_uploader": "Image host uploader",
    "duplicate_checker": "Duplicate checker",
}
"""What a profile picks one plugin for, by its setting under `[plugins]`."""

_PLUGIN_EXTRAS: Mapping[str, str] = {
    "release_name_check": "Release name check",
    "jinja2_filters": "Jinja filters",
    "jinja2_functions": "Jinja functions",
    "flat_filters": "Flat filters",
    "custom_editions": "Custom editions",
}
"""What every loaded plugin adds, with nothing to pick."""


@dataclass(frozen=True, slots=True)
class PluginRow:
    name: str
    status: str
    """"loaded", "failed", or "missing": picked in the profile, not loaded."""
    plugin_id: str | None = None
    version: str = ""
    description: str = ""
    source: str = ""
    provides: tuple[str, ...] = ()
    picked_for: tuple[str, ...] = ()
    problem: str | None = None


def _fills_slot(definition: PluginDefinition, slot: str) -> bool:
    if slot == "wizard_page":
        return definition.input_preparer is not None
    return getattr(definition, slot) is not None


def plugin_rows(config: ConfigManager) -> list[PluginRow]:
    """The plugins the profile loaded, those that failed, and those it picks
    that are not there. Empty while plugins are off: none were looked for."""
    if not config.settings.general.enable_plugins:
        return []
    picked: dict[str, list[str]] = {}
    for slot, title in PLUGIN_SLOTS.items():
        if plugin_id := getattr(config.settings.plugins, slot):
            picked.setdefault(plugin_id, []).append(title)
    manager = config.plugin_manager
    rows = [
        PluginRow(
            name=record.definition.display_name,
            status="loaded",
            plugin_id=record.plugin_id,
            version=record.definition.version,
            description=record.definition.description,
            source=record.source,
            provides=(
                *(
                    t
                    for s, t in PLUGIN_SLOTS.items()
                    if _fills_slot(record.definition, s)
                ),
                *(
                    t
                    for n, t in _PLUGIN_EXTRAS.items()
                    if getattr(record.definition, n)
                ),
            ),
            picked_for=tuple(picked.get(record.plugin_id, ())),
        )
        for record in manager.records
    ]
    rows.extend(
        PluginRow(name=issue.source, status="failed", problem=issue.reason)
        for issue in manager.load_issues
    )
    rows.extend(
        PluginRow(
            name=plugin_id,
            status="missing",
            plugin_id=plugin_id,
            picked_for=tuple(slots),
            problem="Picked in this profile, but not loaded",
        )
        for plugin_id, slots in picked.items()
        if plugin_id not in manager.plugin_ids
    )
    return rows


def plugin_choices(config: ConfigManager) -> dict[str, list[tuple[str, str]]] | None:
    """For each slot, the loaded plugins that can fill it, as (id, label).
    None while plugins are off, when nothing is known about any of them."""
    if not config.settings.general.enable_plugins:
        return None
    choices: dict[str, list[tuple[str, str]]] = {}
    for slot in PLUGIN_SLOTS:
        choices[slot] = []
        for record in config.plugin_manager.records:
            definition = record.definition
            if not _fills_slot(definition, slot):
                continue
            title = f"{definition.display_name} ({definition.version})"
            choices[slot].append((record.plugin_id, title))
    return choices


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


def preset_values(config: ConfigManager, name: str) -> dict[str, Any]:
    """What a preset gives, as JSON, with the trackers it names by their code."""
    preset = config.settings.presets[name]
    given = {
        item.name: getattr(preset, item.name)
        for item in fields(preset)
        if getattr(preset, item.name) not in (None, (), {})
    }
    if "mode" in given:
        given["mode"] = str(given["mode"])
    if "trackers" in given:
        known, unknown = resolve_tracker_names(
            given["trackers"], config.settings.trackers.by_selection()
        )
        given["trackers"] = [*(tracker.short_name for tracker in known), *unknown]
    return given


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
    title inferred from it. `query` can be a TMDB or IMDb ID or page. A path with no media raises `WorkflowError`."""
    files = collect_media_files(path, settle_playlist=False)
    query = query or MediaTitleInferer().infer(path, video_files=tuple(files)).title
    settings = config.settings
    backend = MediaSearchBackEnd(
        language=settings.general.tmdb_language,
        timeout=settings.general.timeout,
        api_key=settings.api_keys.tmdb_api_key,
    )
    mode = settings.general.media_search_mode
    return run_id_search(backend, query, mode) or run_media_search(
        backend, query, path, tuple(files), mode
    )


def movie_runtimes(config: ConfigManager, tmdb_ids: Sequence[str]) -> dict[str, int]:
    """How many minutes TMDB says each movie runs. One it does not say, or
    that could not be asked, is left out: it is only there to compare with."""
    if not tmdb_ids:
        return {}
    settings = config.settings
    backend = MediaSearchBackEnd(
        language=settings.general.tmdb_language,
        timeout=settings.general.timeout,
        api_key=settings.api_keys.tmdb_api_key,
    )

    def ask(tmdb_id: str) -> int | None:
        try:
            return backend.movie_runtime(tmdb_id)
        except (MediaSearchError, MediaSearchUnavailableError):
            return None

    with ThreadPoolExecutor(max_workers=min(4, len(tmdb_ids))) as pool:
        found = zip(tmdb_ids, pool.map(ask, tmdb_ids), strict=True)
        return {tmdb_id: minutes for tmdb_id, minutes in found if minutes}


def group_work(config: ConfigManager) -> list[dict[str, Any]]:
    """What there is to do on each Enc0re site: the member's active claims and
    the open requests nobody has claimed. One that does not answer has its
    `error` instead."""
    timeout = config.settings.general.timeout

    def ask(site: Enc0re) -> dict[str, Any]:
        row: dict[str, Any] = {
            "site": site.site_id,
            "name": site.name,
            "url": site.address,
            "claims": [],
            "requests": [],
            "error": "",
        }
        try:
            return row | {
                "claims": site.claims(timeout),
                "requests": site.requests(timeout),
            }
        except Enc0reError as error:
            return row | {"error": str(error)}

    sites = sites_of(config.settings)
    if not sites:
        return []
    with ThreadPoolExecutor(max_workers=min(8, len(sites))) as pool:
        return list(pool.map(ask, sites))
