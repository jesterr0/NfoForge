"""What can be done with a saved job that is not a draft: sending an uploaded
release to more trackers, settling an upload nobody could confirm, and giving
the job another name or deleting it."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from nfoforge.backend.jobs import (
    delete_job,
    load_job,
    settle_uncertain,
    write_job_document,
)
from nfoforge.server.routes.drafts import _show, drafts_of, refusals
from nfoforge.server.routes.profiles import _config

router = APIRouter(prefix="/api/profiles/{name}/jobs")


@router.post("/{job}/extend")
def extend(request: Request, name: str, job: str) -> dict[str, Any]:
    """Open an uploaded release as a draft, to send it to more trackers."""
    with refusals():
        return _show(request, drafts_of(request).extend(_config(request, name), job))


class Reopened(BaseModel):
    there: list[str]
    """The trackers that have it already, by name."""


@router.post("/{job}/reopen")
def reopen(request: Request, name: str, job: str, body: Reopened) -> dict[str, Any]:
    """Make a draft again of one whose upload was cut off."""
    with refusals():
        found = drafts_of(request).reopen(_config(request, name), job, body.there)
        return _show(request, found)


class JobName(BaseModel):
    name: str


@router.put("/{job}/name")
def rename(request: Request, name: str, job: str, body: JobName) -> dict[str, Any]:
    """Call a saved job, which is not being worked on, something else."""
    text = " ".join(body.name.split())
    if not text:
        raise HTTPException(422, "Give it a name")
    with refusals():
        path = drafts_of(request).idle_job(_config(request, name), job)
        saved = load_job(path)
        saved.name = text
        write_job_document(saved, path)
    return {"name": text}


class Settled(BaseModel):
    trackers: dict[str, bool]
    """By name: whether the release turned out to be there."""


@router.post("/{job}/settle")
def settle(request: Request, name: str, job: str, body: Settled) -> dict[str, Any]:
    """Say of uploads that could not be confirmed whether they are there."""
    with refusals():
        path = drafts_of(request).idle_job(_config(request, name), job)
        saved = load_job(path)
        settle_uncertain(saved, body.trackers)
        write_job_document(saved, path)
    return {"uncertain_trackers": saved.uncertain_trackers}


@router.delete("/{job}")
def delete(request: Request, name: str, job: str) -> dict[str, Any]:
    """Delete a saved job that is not a draft. Not the release's files."""
    with refusals():
        path = drafts_of(request).idle_job(_config(request, name), job)
        delete_job(path)
    return {"deleted": path.name}
