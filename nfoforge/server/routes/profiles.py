"""What the command line's read-only commands show, as JSON: the data folder
and profiles (`config path`), a profile's check (`config check`), trackers,
presets, saved jobs (`jobs list`, `jobs show`) and a TMDB search (`search`).

Never a credential's value: trackers say only whether theirs are filled in.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from nfoforge.backend.jobs import JobListing, JobStoreError, load_job
from nfoforge.config.config import ConfigManager
from nfoforge.config.paths import data_location_problems, default_paths
from nfoforge.core.config_check import Severity, check_profile, trackers_to_check
from nfoforge.core.listings import (
    JobAmbiguous,
    JobNotFound,
    find_job,
    preset_settings,
    profile_jobs,
    search_release,
    tracker_rows,
)
from nfoforge.core.workflow.answers import label_of
from nfoforge.core.workflow.decisions import Decision
from nfoforge.core.workflow.steps import WorkflowError
from nfoforge.enums.automation import JobState
from nfoforge.exceptions import MediaSearchError, MediaSearchUnavailableError
from nfoforge.server.profiles import ProfileNotFound, Profiles, ProfileUnavailable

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
    return [
        {
            "code": row.code,
            "name": row.name,
            "uploads": row.uploads,
            "credentials": row.credentials,
            "nfo_template": row.nfo_template,
        }
        for row in tracker_rows(_config(request, name))
    ]


@router.get("/profiles/{name}/presets")
def presets(request: Request, name: str) -> list[dict[str, Any]]:
    return [
        {"name": preset, "settings": given}
        for preset, given in preset_settings(_config(request, name)).items()
    ]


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
    }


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
        pending = {
            "id": decision.id,
            "prompt": decision.prompt,
            "shape": str(decision.answer_shape),
            "options": [
                {"value": option, "label": label_of(decision, option)}
                for option in decision.options
            ],
            "hint": decision.hint,
            "waiting": saved.state is JobState.WAITING_FOR_INPUT,
        }
    return {
        **_listing(listing),
        "state": str(saved.state),
        "stage": saved.stage,
        "error": saved.error,
        "uploaded_trackers": list(saved.uploaded_trackers),
        "uncertain_trackers": list(saved.uncertain_trackers),
        "pending": pending,
    }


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
            }
            for key, item in result.results.items()
        ],
    }
