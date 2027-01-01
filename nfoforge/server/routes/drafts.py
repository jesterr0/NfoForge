"""Drafts: a release shown and changed part by part, then uploaded.

`POST /profiles/{p}/drafts` starts one and `/profiles/{p}/drafts/{id}` is all
of it. A change says which parts it made stale in its answer; the stream sends
each part again once it is worked out. Uploading starts a run, followed under
`/runs`.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Generator
from contextlib import contextmanager
from functools import partial
import json
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import (
    APIRouter,
    HTTPException,
    Path as PathParam,
    Query,
    Request,
    Response,
)
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt

from nfoforge.backend.jobs import JobAssetError, JobStoreError
from nfoforge.core.audio_spectrum import AudioSpectrumError
from nfoforge.core.listings import JobAmbiguous, JobNotFound
from nfoforge.core.templates import template_names
from nfoforge.core.video_frame import VideoFrameError
from nfoforge.core.workflow.answers import AnswerError
from nfoforge.core.workflow.decisions import Decision
from nfoforge.core.workflow.draft import DraftError, Part, ReleaseDraft
from nfoforge.core.workflow.pairs import shown_pairs
from nfoforge.server.drafts import Drafts
from nfoforge.server.questions import file_link, files_of, question_payload
from nfoforge.server.routes.profiles import _config
from nfoforge.server.routes.runs import UploadBody, _path, _runs, _view, release_request
from nfoforge.server.runs import RunBusy
from nfoforge.server.streams import wait_for_change

router = APIRouter(prefix="/api/profiles/{name}/drafts")


@contextmanager
def refusals() -> Generator[None]:
    """What a draft refuses, as the page is told it."""
    try:
        yield
    except JobNotFound:
        raise HTTPException(404, "No such draft in this profile") from None
    except AnswerError as error:
        raise HTTPException(422, f"{error}.") from None
    except (
        AudioSpectrumError,
        DraftError,
        JobAmbiguous,
        JobAssetError,
        JobStoreError,
        RunBusy,
        VideoFrameError,
    ) as error:
        raise HTTPException(409, str(error)) from None
    except ValueError as error:
        raise HTTPException(422, str(error)) from None


def drafts_of(request: Request) -> Drafts:
    return request.app.state.drafts


def _draft(request: Request, name: str, draft: str) -> ReleaseDraft:
    with refusals():
        return drafts_of(request).get(_config(request, name), draft)


def _show(request: Request, draft: ReleaseDraft, after: int = 0) -> dict[str, Any]:
    view = draft.view(after)
    base = f"/api/profiles/{draft.profile}/drafts/{view['id']}/files/question"
    for part in view["parts"].values():
        question: Decision | None = part["question"]
        if question is not None:
            part["question"] = question_payload(
                question, file_link(files_of(question), base)
            )
        if pairs := part["details"].get("pairs"):
            # a copy: the details are the draft's own
            part["details"] = {**part["details"], "pairs": shown_pairs(pairs)}
    view["blocked_by"] = (
        drafts_of(request).blocked_by() if view["state"] == "working" else None
    )
    view["queued"] = drafts_of(request).queued(draft)
    return view


@router.get("")
def listing(request: Request, name: str) -> list[dict[str, Any]]:
    return drafts_of(request).listing(_config(request, name))


@router.post("")
def create(request: Request, name: str, body: UploadBody) -> dict[str, Any]:
    """Start a draft from a path, a preset and any of an upload's options."""
    config = _config(request, name)
    if getattr(request.state, "api_key", False):
        # a script puts a release there; sending it is for a person
        body = body.model_copy(update={"review": True})
    release = release_request(config, body)
    with refusals():
        draft = drafts_of(request).create(config, release)
    preset = config.settings.presets.get(body.preset) if body.preset else None
    # a preset's trackers, or a script's, are not what a person usually ticks
    if (
        body.trackers
        and not (preset and preset.trackers)
        and not getattr(request.state, "api_key", False)
    ):
        drafts_of(request).remember_trackers(config, body.trackers)
    return _show(request, draft)


@router.post("/approved/upload")
def upload_approved(request: Request, name: str) -> dict[str, int]:
    """Upload every approved draft, one after the other."""
    return {"added": drafts_of(request).upload_approved(_config(request, name))}


@router.post("/approved/stop")
def stop_approved(request: Request, name: str) -> dict[str, bool]:
    """Leave the approved drafts that have not started uploading."""
    drafts_of(request).stop_queue(_config(request, name))
    return {"stopped": True}


@router.get("/{draft}")
def show(request: Request, name: str, draft: str) -> dict[str, Any]:
    return _show(request, _draft(request, name, draft))


class EpisodeEdit(BaseModel):
    """What one file is: a season with its episodes, a title, or both."""

    model_config = ConfigDict(extra="forbid")

    season: int | None = None
    episodes: str | list[int] | None = None
    """Numbers, or text as it is typed: "1-2,5"."""
    title: str | None = None


class DraftChanges(BaseModel):
    """What to change. A field left out stays; null puts it back to what the
    profile, or the files, say."""

    model_config = ConfigDict(extra="forbid")

    playlist: str | None = None
    comparison_source: str | None = None
    comparison_script: str | None = None
    plugin_options: dict[str, str] | None = None
    tmdb_id: str | None = None
    imdb_id: str | None = None
    tvdb_id: str | None = None
    mal_id: str | None = None
    alt_title: str | None = None
    """One of the match's `alt_titles`, or any other title to use."""
    year: int | None = Field(None, ge=1870, le=2100)
    """The year to use instead of TMDB's."""
    season: int | None = None
    episode: int | None = None
    episode_order: str | None = None
    episode_format: str | None = None
    title_match: int | None = None
    """In percent; 0 for not at all."""
    episode_map: dict[str, EpisodeEdit] | None = None
    """By the file's label, as the episodes part lists it."""
    episode_claims: dict[str, dict[str, str]] | None = None
    rename: bool | None = None
    filename_token: str | None = None
    token_overrides: dict[str, str] | None = None
    rename_choices: dict[str, str | bool] | None = None
    trackers: list[str] | None = None
    skip_dupe_check: bool | None = None
    release_notes: str | None = None
    encode_logs: str | None = None
    """"" for none, over what an input plugin gave."""
    prompt_tokens: dict[str, str] | None = None
    tracker_templates: dict[str, str] | None = None
    screenshot_count: int | None = None
    screenshot_dir: str | None = None
    screenshot_urls: str | None = None
    own_comparison: bool | None = None
    crop: list[int] | None = None
    """Top, bottom, left, right."""
    re_sync: int | None = None
    no_screenshots: bool | None = None
    picks: list[int] | None = None
    image_host: str | None = None
    tracker_hosts: dict[str, str] | None = None
    tracker_requests: dict[str, str] | None = None
    """A request each upload fills: its number, or its page's address."""
    tracker_uploads: dict[str, bool] | None = None
    """Whether it is uploaded to a tracker, by name, or only its files are made."""
    tracker_options: dict[str, dict[str, StrictBool | StrictInt | str]] | None = None
    """What an upload says of itself, by tracker and setting, such as
    `{"BEYOND_HD": {"promo": "PROMO_50"}}`, over the profile's."""
    no_inject: bool | None = None
    save_path: str | None = None
    """As qBittorrent sees it, so not a path on this server."""
    answers: dict[str, Any] | None = None
    """By question id: a part's open question, or one it asked before."""


_PATHS = ("comparison_source", "comparison_script", "screenshot_dir")


@router.patch("/{draft}")
def change(
    request: Request, name: str, draft: str, body: DraftChanges
) -> dict[str, Any]:
    found = _draft(request, name, draft)
    changes = body.model_dump(exclude_unset=True, exclude={"answers"})
    for key in _PATHS:
        if key in changes:
            path = _path(changes[key])
            changes[key] = str(path) if path else None
    missing = set((body.tracker_templates or {}).values()) - set(template_names())
    if missing:
        raise HTTPException(422, f"No template named {min(missing)!r}")
    with refusals():
        found.change(changes, body.answers)
    drafts_of(request).wake()
    return _show(request, found)


@router.delete("/{draft}")
def delete(request: Request, name: str, draft: str) -> dict[str, Any]:
    """Delete the draft, and what was made for it. Not the release's files."""
    found = _draft(request, name, draft)
    with refusals():
        drafts_of(request).delete(found)
    return {"deleted": found.path.name}


@router.post("/{draft}/parts/{part}/redo")
def redo(request: Request, name: str, draft: str, part: Part) -> dict[str, Any]:
    """Work a part out again; for screenshots, make new ones."""
    found = _draft(request, name, draft)
    with refusals():
        found.redo(part)
    drafts_of(request).wake()
    return _show(request, found)


@router.post("/{draft}/undo-rename")
def undo_rename(request: Request, name: str, draft: str) -> dict[str, Any]:
    """Give the files back the names a failed upload changed."""
    found = _draft(request, name, draft)
    with refusals():
        found.undo_rename()
    drafts_of(request).wake()
    return _show(request, found)


@router.get("/{draft}/episodes")
def episodes(request: Request, name: str, draft: str) -> list[dict[str, Any]]:
    """Every episode TVDB lists in the ordering the files are matched to."""
    return _draft(request, name, draft).tvdb_episodes()


@router.get("/{draft}/audio")
def audio(request: Request, name: str, draft: str) -> dict[str, Any]:
    """The audio tracks that can be looked into."""
    with refusals():
        return _draft(request, name, draft).audio()


@router.get("/{draft}/audio/{track}")
def spectrum(
    request: Request, name: str, draft: str, track: Annotated[int, PathParam(ge=0)]
) -> Response:
    """A picture of the frequencies in one of them, counted from 0."""
    with refusals():
        picture = _draft(request, name, draft).spectrum(track)
    return Response(picture, media_type="image/png")


@router.get("/{draft}/pairs/{number}/{side}")
def pair_frame(
    request: Request,
    name: str,
    draft: str,
    number: Annotated[int, PathParam(ge=0)],
    side: Literal["source", "encode"],
    at: Annotated[float, Query(ge=0, le=1)] = 0.5,
) -> Response:
    """A frame of an encode or its source, the same moment in both."""
    with refusals():
        try:
            picture = _draft(request, name, draft).pair_frame(number, side, at)
        except IndexError:
            raise HTTPException(404) from None
    return Response(picture, media_type="image/jpeg")


@router.get("/{draft}/nfo/{tracker}")
def nfo(request: Request, name: str, draft: str, tracker: str) -> dict[str, Any]:
    try:
        return _draft(request, name, draft).nfo(tracker)
    except KeyError:
        raise HTTPException(404, f"{tracker} has no NFO to review") from None


class NfoBody(BaseModel):
    nfo: str | None = None
    """The changed text, or null for the one made from the template."""


@router.put("/{draft}/nfo/{tracker}")
def edit_nfo(
    request: Request, name: str, draft: str, tracker: str, body: NfoBody
) -> dict[str, Any]:
    found = _draft(request, name, draft)
    with refusals():
        found.edit_nfo(tracker, body.nfo)
    return found.nfo(tracker)


@router.get("/{draft}/files/{kind}/{path:path}", response_model=None)
def files(
    request: Request, name: str, draft: str, kind: str, path: str
) -> FileResponse:
    """A picture: `candidates` or `picked` screenshots, `graphs`, or those of the
    open `question`."""
    file: Path | None = _draft(request, name, draft).file(kind, path)
    if file is None:
        raise HTTPException(404)
    return FileResponse(file, headers={"Cache-Control": "no-store"})


class DraftUpload(BaseModel):
    trackers: list[str] | None = None
    """Left out, every tracker with no possible duplicate."""


@router.post("/{draft}/approve")
def approve(
    request: Request, name: str, draft: str, body: DraftUpload
) -> dict[str, Any]:
    """Say it may go out as it is, with the other approved ones."""
    found = _draft(request, name, draft)
    with refusals():
        # it may still be there from before it was changed or taken back
        drafts_of(request).dequeue(found)
        found.approve(body.trackers)
    return _show(request, found)


@router.delete("/{draft}/approve")
def take_back(request: Request, name: str, draft: str) -> dict[str, Any]:
    found = _draft(request, name, draft)
    with refusals():
        drafts_of(request).dequeue(found)
        found.take_back()
    return _show(request, found)


@router.post("/{draft}/upload")
def upload(
    request: Request, name: str, draft: str, body: DraftUpload
) -> dict[str, Any]:
    """Rename the files and send the release. Returns the run to follow, or
    that it is `queued`: while another one goes on it is approved, and goes out
    after that as the approved ones do."""
    found, drafts = _draft(request, name, draft), drafts_of(request)
    config = _config(request, name)
    with refusals():
        try:
            run = drafts.upload(config, found, body.trackers)
        except RunBusy:
            found.approve(body.trackers)
            drafts.enqueue(config, found)
            return {"queued": True}
    return _view(_runs(request), run)


@router.get("/{draft}/stream")
async def stream(
    request: Request, name: str, draft: str, after: int = 0
) -> StreamingResponse:
    """Server-sent events: the draft each time it changes, with only the parts
    and log lines that are new. Ends once it is uploaded or deleted."""
    found = await asyncio.to_thread(_draft, request, name, draft)
    stopping = request.app.state.stopping

    async def changes() -> AsyncIterator[str]:
        seq = after
        last: tuple[Any, ...] | None = None
        progress = ""
        while True:
            view = _show(request, found, seq)
            mark = (
                view["seq"],
                view["state"],
                progress := json.dumps(view["progress"]),
                view["blocked_by"],
                view["queued"],
            )
            if mark != last:
                last = mark
                seq = view["seq"]
                yield f"data: {json.dumps(view)}\n\n"
            else:
                yield ": ping\n\n"
            if view["state"] == "closed" or await request.is_disconnected():
                return
            if stopping.is_set():
                return  # the page opens the stream again once it can
            await wait_for_change(partial(found.wait, seq, progress), stopping)

    return StreamingResponse(
        changes(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
