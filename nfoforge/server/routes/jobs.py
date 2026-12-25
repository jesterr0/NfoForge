"""What can be done with a saved job that is not a draft: sending an uploaded
release to more trackers, settling an upload nobody could confirm, taking along
the files it made, and giving the job another name or deleting it."""

from __future__ import annotations

from typing import Any, Literal
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel

from nfoforge.backend.jobs import (
    delete_job,
    load_job,
    mark_uploaded,
    settle_uncertain,
    write_job_document,
)
from nfoforge.core.listings import find_job, profile_jobs
from nfoforge.core.release_files import ReleaseFiles, pack_files, release_files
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


def _files(request: Request, name: str, job: str) -> ReleaseFiles:
    with refusals():
        path = find_job(profile_jobs(_config(request, name)), job).path
        found = release_files(load_job(path), path)
    if found is None:
        raise HTTPException(404, "This release has made no files yet")
    return found


def _download(content: bytes, name: str, kind: str) -> Response:
    # a torrent has the user's passkey in it, so no copy is kept on the way
    headers = {
        "Cache-Control": "no-store",
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(name, safe='')}",
    }
    return Response(content, media_type=kind, headers=headers)


@router.get("/{job}/files")
def files(request: Request, name: str, job: str, response: Response) -> dict[str, Any]:
    """What a finished release made for each tracker, to upload it by hand."""
    response.headers["Cache-Control"] = "no-store"
    return _shown(_files(request, name, job))


def _shown(found: ReleaseFiles) -> dict[str, Any]:
    return {
        "mediainfo": found.mediainfo,
        "trackers": [
            {
                "name": one.tracker.name,
                "label": str(one.tracker),
                "title": one.title,
                "torrent": one.torrent is not None,
                "nfo": one.nfo,
                "uploaded": one.uploaded,
                "by_hand": one.by_hand,
            }
            for one in found.trackers
        ],
    }


class ByHand(BaseModel):
    uploaded: bool
    """False takes it back."""


@router.put("/{job}/uploaded/{tracker}")
def by_hand(
    request: Request, name: str, job: str, tracker: str, body: ByHand
) -> dict[str, Any]:
    """Say that somebody uploaded it to `tracker`, by its name, themselves.
    Returns its files as they are now listed."""
    with refusals():
        path = drafts_of(request).idle_job(_config(request, name), job)
        saved = load_job(path)
        mark_uploaded(saved, tracker, body.uploaded)
        write_job_document(saved, path)
    return _shown(_files(request, name, job))


@router.get("/{job}/files/all.zip")
def all_files(request: Request, name: str, job: str) -> Response:
    """All of them in one, a folder for each tracker."""
    found = _files(request, name, job)
    return _download(pack_files(found), f"{found.stem}.zip", "application/zip")


@router.get("/{job}/files/{tracker}/{kind}")
def one_file(
    request: Request,
    name: str,
    job: str,
    tracker: str,
    kind: Literal["torrent", "nfo"],
) -> Response:
    """The torrent or the NFO made for one tracker, by its name."""
    found = _files(request, name, job)
    one = found.of(tracker)
    if one is not None and kind == "nfo" and one.nfo:
        return _download(one.nfo.encode(), f"{found.stem}.nfo", "text/plain")
    if one is not None and kind == "torrent" and one.torrent is not None:
        content = one.torrent.read_bytes()
        return _download(content, f"{found.stem}.torrent", "application/x-bittorrent")
    raise HTTPException(404, "That file is not there any more")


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
