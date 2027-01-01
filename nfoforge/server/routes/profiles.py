"""What the command line's read-only commands show, as JSON: the data folder
and profiles (`config path`), a profile's check (`config check`), trackers,
presets, plugins, saved jobs (`jobs list`, `jobs show`) and a TMDB search (`search`).

Never a credential's value: trackers say only whether theirs are filled in.
"""

from __future__ import annotations

from dataclasses import asdict
import os
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import Field

from nfoforge.backend.jobs import JobListing, JobStoreError, load_job
from nfoforge.backend.trackers.media_support import FILLS_REQUESTS
from nfoforge.cli.setup import setup_needed
from nfoforge.config.config import ConfigManager
from nfoforge.config.paths import (
    data_location_problems,
    default_paths,
    dev_plugin_dirs,
)
from nfoforge.core.config_check import Severity, check_profile, trackers_to_check
from nfoforge.core.listings import (
    JobAmbiguous,
    JobNotFound,
    find_job,
    movie_runtimes,
    plugin_rows,
    preset_settings,
    preset_values,
    profile_jobs,
    search_release,
    tracker_rows,
    usual_trackers,
)
from nfoforge.core.rename.choices import offered_choices
from nfoforge.core.templates import template_names
from nfoforge.core.trackers.image_hosts import available_image_hosts
from nfoforge.core.workflow.decisions import Decision
from nfoforge.core.workflow.draft import cut_off_trackers
from nfoforge.core.workflow.steps import WorkflowError, about_result, input_plugin
from nfoforge.enums.automation import JobState
from nfoforge.enums.image_host import ImageHost
from nfoforge.enums.series import EpisodeFormat
from nfoforge.enums.tracker_selection import TrackerSelection
from nfoforge.exceptions import (
    MediaSearchError,
    MediaSearchUnavailableError,
    PluginError,
)
from nfoforge.server.profiles import ProfileNotFound, Profiles, ProfileUnavailable
from nfoforge.server.questions import question_payload

router = APIRouter(prefix="/api")


def _profiles(request: Request) -> Profiles:
    return request.app.state.profiles


def _config(request: Request, name: str) -> ConfigManager:
    try:
        return _profiles(request).load(name)
    except ProfileNotFound:
        raise HTTPException(404, f"No profile named {name!r}") from None
    except ProfileUnavailable as error:
        raise HTTPException(409, str(error)) from None


@router.get("/profiles")
def profiles(request: Request) -> dict[str, Any]:
    """The profiles, and where NfoForge keeps its files."""
    paths = default_paths()
    names = _profiles(request).names()
    return {
        "profiles": names,
        "default": names[0] if len(names) == 1 else None,
        "problems": list(data_location_problems()),
        "setup": setup_needed(paths),
        "paths": {
            "data_folder": str(paths.state_root),
            "profiles": str(paths.user_configs),
            "templates": str(paths.templates),
            "plugins": str(paths.plugins),
            "logs": str(paths.logs),
        },
    }


@router.get("/profiles/{name}/check")
def check(request: Request, name: str, trackers: str | None = None) -> dict[str, Any]:
    """Every reason the profile could not upload, at once. `trackers`: codes or
    names, comma-separated; the ones uploads are on for when left out."""
    config = _config(request, name)
    named = [t.strip() for t in trackers.split(",") if t.strip()] if trackers else None
    checked, unknown = trackers_to_check(config.settings, named)
    findings = check_profile(config, named)
    order = {Severity.PROBLEM: 0, Severity.WARNING: 1}
    findings.sort(key=lambda finding: order[finding.severity])
    problems = sum(finding.severity is Severity.PROBLEM for finding in findings)
    return {
        "profile": name,
        "path": str(default_paths().user_configs / f"{name}.toml"),
        "trackers_checked": [t.short_name for t in checked],
        "unknown_trackers": list(unknown),
        "findings": [
            {
                "severity": str(finding.severity),
                "subject": finding.subject,
                "message": finding.message,
            }
            for finding in findings
        ],
        "problems": problems,
        "warnings": len(findings) - problems,
    }


@router.get("/profiles/{name}/trackers")
def trackers(request: Request, name: str) -> list[dict[str, Any]]:
    config = _config(request, name)
    usual = usual_trackers(config)
    return [
        {
            "key": row.key,
            "code": row.code,
            "name": row.name,
            "uploads": row.uploads,
            "credentials": row.credentials,
            "nfo_template": row.nfo_template,
            "fills_requests": TrackerSelection[row.key] in FILLS_REQUESTS,
            "ticked": row.code in usual,
            "options": row.options,
        }
        for row in tracker_rows(config)
    ]


@router.get("/profiles/{name}/release-options")
def release_options(request: Request, name: str) -> dict[str, Any]:
    """What the parts of a release can be set to in this profile."""
    config = _config(request, name)
    settings = config.settings
    editions = config.plugin_manager.custom_edition_info(
        enabled=settings.general.enable_plugins
    )
    hosts = sorted(map(str, available_image_hosts(settings, config.plugin_manager)))
    clients = settings.torrent_clients.by_selection().items()
    return {
        "choices": offered_choices(editions),
        "episode_formats": [
            {"value": item.name, "label": str(item)} for item in EpisodeFormat
        ],
        "image_hosts": [*hosts, str(ImageHost.DISABLED)],
        "templates": template_names(),
        "clients": [str(client) for client, given in clients if given.enabled],
        "notes": dict(settings.release_notes.notes),
    }


@router.get("/profiles/{name}/presets")
def presets(request: Request, name: str) -> list[dict[str, Any]]:
    config = _config(request, name)
    return [
        {"name": preset, "settings": given, "values": preset_values(config, preset)}
        for preset, given in preset_settings(config).items()
    ]


def _plugin_input(config: ConfigManager) -> dict[str, Any] | None:
    """The plugin that reads this profile's input, and the options a run can
    give it; or why it cannot be used here. None for the built-in input."""
    try:
        found = input_plugin(config)
    except WorkflowError as error:
        return {"name": None, "problem": str(error), "options": []}
    if found is None:
        return None
    definition = found[0].definition
    return {
        "name": definition.display_name,
        "problem": None,
        "options": [
            {
                "name": option.name,
                "label": option.label,
                "kind": option.kind.value,
                "help": option.help,
            }
            for option in definition.input_options
        ],
    }


@router.get("/profiles/{name}/plugins")
def plugins(request: Request, name: str) -> dict[str, Any]:
    """The profile's plugins, and the one that reads its input."""
    config = _config(request, name)
    actions = {
        record.plugin_id: [
            {"name": one.name, "label": one.label, "confirm": one.confirm}
            for one in record.definition.actions
        ]
        for record in config.plugin_manager.records
    }
    return {
        "enabled": config.settings.general.enable_plugins,
        "folders": [str(p) for p in dev_plugin_dirs() or (config.paths.plugins,)],
        "plugins": [
            {
                "id": row.plugin_id,
                "name": row.name,
                "version": row.version,
                "description": row.description,
                "source": row.source,
                "status": row.status,
                "provides": list(row.provides),
                "picked_for": list(row.picked_for),
                "problem": row.problem,
                "actions": actions.get(row.plugin_id or "", []),
            }
            for row in plugin_rows(config)
        ],
        "input": _plugin_input(config),
    }


@router.post("/profiles/{name}/plugins/{plugin_id}/actions/{action}")
def plugin_action(
    request: Request, name: str, plugin_id: str, action: str
) -> dict[str, str]:
    """Run one of the plugin's buttons."""
    config = _config(request, name)
    record = config.plugin_manager.get(plugin_id)
    if record is None or action not in {one.name for one in record.definition.actions}:
        raise HTTPException(404, f"No action {action!r} in the plugin {plugin_id!r}")
    try:
        return {"message": config.plugin_manager.run_action(plugin_id, action, config)}
    except PluginError as error:
        raise HTTPException(409, str(error)) from None


def _listing(job: JobListing) -> dict[str, Any]:
    return {
        "id": job.path.name,
        "job_id": job.job_id,
        "name": job.name,
        "state": str(job.state),
        "created_at": job.created_at,
        "profile": job.config_profile,
        "summary": job.summary.to_dict(),
        "prepared": job.prepared,
        "media_available": job.media_available,
        "archived": job.archived,
    }


@router.get("/profiles/{name}/watching")
def watching(request: Request, name: str) -> dict[str, Any] | None:
    """The folder new releases are taken from, and what is not all there yet.
    None when there is none, or it was not looked at yet."""
    watched = request.app.state.watcher.watched(name)
    return asdict(watched) if watched else None


@router.get("/profiles/{name}/known-releases")
def known_releases(request: Request, name: str, path: str) -> dict[str, str]:
    """What is right in the folder `path` and has a saved job, with the state
    of the newest one: the file browser marks it."""
    folder = Path(path)
    found: dict[str, str] = {}
    for job in profile_jobs(_config(request, name)):
        media = job.summary.input_path
        if not media:
            continue
        # as the browser spells it, whichever way the release was given
        entry = folder / Path(media).name
        if str(entry) in found or not job.media_available:
            continue
        if os.path.normcase(media) == os.path.normcase(entry) or _same(media, entry):
            found[str(entry)] = str(job.state)
    return found


def _same(media: str, entry: Path) -> bool:
    try:
        return Path(media).parent.samefile(entry.parent)
    except OSError:
        return False


@router.get("/profiles/{name}/jobs")
def jobs(request: Request, name: str, waiting: bool = False) -> list[dict[str, Any]]:
    """Saved jobs in the profile's working folder, newest first."""
    return [
        _listing(job)
        for job in profile_jobs(_config(request, name))
        if not waiting or job.state is JobState.WAITING_FOR_INPUT
    ]


@router.get("/profiles/{name}/jobs/{job}")
def job(request: Request, name: str, job: str) -> dict[str, Any]:
    """One job, and the question it is waiting on."""
    config = _config(request, name)
    try:
        listing = find_job(profile_jobs(config), job)
        saved = load_job(listing.path)
    except JobNotFound:
        raise HTTPException(404, f"No job {job!r} in this profile") from None
    except JobAmbiguous as error:
        raise HTTPException(409, str(error)) from None
    except JobStoreError as error:
        raise HTTPException(409, str(error)) from None
    pending = None
    if saved.pending_decision:
        decision = Decision.from_dict(saved.pending_decision)
        # no image links: a saved job's screenshots are not served
        pending = {
            **question_payload(decision),
            "waiting": saved.state is JobState.WAITING_FOR_INPUT,
        }
    return {
        **_listing(listing),
        # all from one reading: the job may be saved again in between
        "name": saved.name,
        "summary": saved.summary.to_dict(),
        "archived": saved.archived,
        "state": str(saved.state),
        "stage": saved.stage,
        "error": saved.error,
        "uploaded_trackers": list(saved.uploaded_trackers),
        "uncertain_trackers": list(saved.uncertain_trackers),
        "cut_off_trackers": [
            {"name": name, "label": str(TrackerSelection[name])}
            for name in ([] if saved.archived else cut_off_trackers(saved))
            if name in TrackerSelection.__members__
        ],
        "pending": pending,
    }


@router.get("/profiles/{name}/runtimes")
def runtimes(
    request: Request,
    name: str,
    movie: Annotated[list[Annotated[str, Field(pattern="^[0-9]{1,12}$")]], Query()],
) -> dict[str, int]:
    """How many minutes TMDB says each `movie` runs, by its ID, for the first
    twelve. Apart from the search, which would have to wait for them."""
    return movie_runtimes(_config(request, name), movie[:12])


@router.get("/profiles/{name}/search")
def search(
    request: Request, name: str, path: str, query: str | None = None
) -> dict[str, Any]:
    """What TMDB matches the release at `path` (a path on the server)."""
    config = _config(request, name)
    try:
        result = search_release(config, Path(path).expanduser(), query or None)
    except WorkflowError as error:
        raise HTTPException(422, str(error)) from None
    except MediaSearchUnavailableError as error:
        raise HTTPException(502, f"TMDB could not be reached: {error}") from None
    except MediaSearchError as error:
        raise HTTPException(502, f"TMDB search failed: {error}") from None
    if result.title_error:
        raise HTTPException(422, result.title_error)
    return {
        "query": result.query,
        "results": [
            {
                "key": key,
                "tmdb_id": str(item.get("tmdb_id") or key),
                "title": item.get("title"),
                "year": item.get("year"),
                "media_type": str(item.get("media_type") or ""),
                "preferred": key == result.preferred_result_key,
                "original": about["original"],
                "plot": about["plot"],
                "poster": about["poster"],
            }
            for key, item in result.results.items()
            for about in (about_result(item),)
        ],
    }
