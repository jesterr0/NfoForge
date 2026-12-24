"""Uploading from the web UI: start a run (`nfoforge upload`), resume a saved
job (`jobs answer` / `jobs resume`), follow it, and answer its questions.

A run from the page is always interactive: somebody is watching it, and its
questions are put to them there. Stopping at a question saves the job as the
command line does, so it can be answered later from the Jobs page.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from functools import partial
import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from nfoforge.backend.jobs import JobStoreError, load_job
from nfoforge.config.config import ConfigManager
from nfoforge.core.listings import JobAmbiguous, JobNotFound, find_job, profile_jobs
from nfoforge.core.workflow.answers import AnswerError, check_answer
from nfoforge.core.workflow.decisions import Decision
from nfoforge.core.workflow.engine import Workflow
from nfoforge.core.workflow.events import FanOutSink, LoggingSink
from nfoforge.core.workflow.presets import PresetError, build_request, find_preset
from nfoforge.core.workflow.request import ReleaseRequest
from nfoforge.enums.automation import AutomationMode
from nfoforge.server.questions import file_link, files_of, question_payload
from nfoforge.server.routes.profiles import _config
from nfoforge.server.runs import NoQuestion, Run, RunBusy, RunNotFound, Runs
from nfoforge.server.streams import wait_for_change

router = APIRouter(prefix="/api")


def _runs(request: Request) -> Runs:
    return request.app.state.runs


def _run(request: Request, run_id: str) -> Run:
    try:
        return _runs(request).get(run_id)
    except RunNotFound:
        raise HTTPException(404, "No such run") from None


def _view(runs: Runs, run: Run, after: int = 0) -> dict[str, Any]:
    snapshot = runs.snapshot(run, after)
    decision: Decision | None = snapshot["question"]
    if decision is not None:
        link = file_link(files_of(decision), f"/api/runs/{run.id}/files")
        snapshot["question"] = question_payload(decision, link)
    return snapshot


class UploadBody(BaseModel):
    """`nfoforge upload`'s options; anything left out comes from the preset,
    then the profile."""

    path: str
    preset: str | None = None
    trackers: list[str] | None = None
    tmdb_id: str | None = None
    imdb_id: str | None = None
    tvdb_id: str | None = None
    mal_id: str | None = None
    year: int | None = Field(None, ge=1870, le=2100)
    season: int | None = None
    episode: int | None = None
    playlist: str | None = None
    rename: bool | None = None
    screenshot_count: int | None = None
    no_screenshots: bool | None = None
    image_host: str | None = None
    release_notes: str | None = None
    comparison_source: str | None = None
    comparison_script: str | None = None
    review_screenshots: bool | None = None
    skip_dupe_check: bool | None = None
    review: bool | None = None
    """Unlike the command line, what the profile says unless this or the preset
    says otherwise."""
    no_inject: bool | None = None
    dry_run: bool | None = None
    token_overrides: dict[str, str] | None = None
    prompt_tokens: dict[str, str] | None = None
    plugin_options: dict[str, str] | None = None
    answers: dict[str, Any] | None = None


def _path(text: str | None) -> Path | None:
    text = (text or "").strip().strip("\"'")
    return Path(text).expanduser() if text else None


def _start(
    request: Request, profile: str, title: str, job: Any, saved_job: str = ""
) -> dict[str, Any]:
    runs = _runs(request)
    try:
        run = runs.start(profile, title, job, saved_job)
    except RunBusy as error:
        raise HTTPException(409, str(error)) from None
    return _view(runs, run)


@router.post("/profiles/{name}/upload")
def upload(request: Request, name: str, body: UploadBody) -> dict[str, Any]:
    """Start an upload, as `nfoforge upload PATH` at a terminal does."""
    config = _config(request, name)
    release = release_request(config, body)
    answers = dict(body.answers or {})

    def job(ask: Any, sink: Any) -> Any:
        return Workflow(
            config,
            sink=FanOutSink(sink, LoggingSink()),
            ask=ask,
            stopping=_runs(request).stopping,
        ).start(release, answers)

    return _start(request, name, release.path.name or str(release.path), job)


def release_request(config: ConfigManager, body: UploadBody) -> ReleaseRequest:
    """What the page asked for, filled in from its preset. Refuses (422) a
    preset that is not there or a path that is not given."""
    path = _path(body.path)
    if path is None:
        raise HTTPException(422, "Give the path of the release")
    given: dict[str, Any] = {
        **body.model_dump(exclude={"path", "preset", "answers"}),
        "path": path,
        "trackers": tuple(t.strip() for t in body.trackers if t.strip())
        if body.trackers
        else None,
        "mode": AutomationMode.INTERACTIVE,
        "comparison_source": _path(body.comparison_source),
        "comparison_script": _path(body.comparison_script),
    }
    for key in ("token_overrides", "prompt_tokens", "plugin_options"):
        given[key] = {k: v for k, v in (given[key] or {}).items() if k.strip()} or None
    try:
        preset = find_preset(config.settings, body.preset) if body.preset else None
        if body.review is None and (preset is None or preset.review is None):
            given["review"] = config.settings.general.review_uploads
        return build_request(given, preset, preset_name=body.preset)
    except (PresetError, ValueError) as error:
        raise HTTPException(422, str(error)) from None


class ResumeBody(BaseModel):
    answers: dict[str, Any] | None = None
    """By question id; the one the job stopped at is checked against it."""


@router.post("/profiles/{name}/jobs/{job}/resume")
def resume(request: Request, name: str, job: str, body: ResumeBody) -> dict[str, Any]:
    """Answer the question a saved job stopped at and carry it on, as
    `nfoforge jobs answer` does; with no answers, `jobs resume`."""
    config = _config(request, name)
    try:
        listing = find_job(profile_jobs(config), job)
        saved = load_job(listing.path)
    except JobNotFound:
        raise HTTPException(404, f"No job {job!r} in this profile") from None
    except (JobAmbiguous, JobStoreError) as error:
        raise HTTPException(409, str(error)) from None
    answers = dict(body.answers or {})
    if saved.pending_decision:
        decision = Decision.from_dict(saved.pending_decision)
        if decision.id in answers:
            try:
                answers[decision.id] = check_answer(decision, answers[decision.id])
            except AnswerError as error:
                raise HTTPException(422, f"{error}.") from None
    path = listing.path

    def run_job(ask: Any, sink: Any) -> Any:
        return Workflow(
            config,
            sink=FanOutSink(sink, LoggingSink()),
            ask=ask,
            stopping=_runs(request).stopping,
        ).resume(path, answers)

    return _start(request, name, saved.name, run_job, path.name)


@router.get("/runs")
def runs(request: Request) -> dict[str, Any]:
    """The runs since the server started, newest first, and the one going."""
    every = _runs(request)
    current = every.current()
    return {
        "current": current.id if current and not current.ended else None,
        "runs": [
            {
                key: value
                for key, value in _view(every, run, after=run.seq).items()
                if key not in {"events", "question"}
            }
            for run in every.all()
        ],
    }


@router.get("/runs/{run_id}")
def run(request: Request, run_id: str) -> dict[str, Any]:
    return _view(_runs(request), _run(request, run_id))


@router.get("/runs/{run_id}/stream")
async def stream(request: Request, run_id: str, after: int = 0) -> StreamingResponse:
    """Server-sent events: the run as it stands each time it changes, with the
    events not sent yet. Ends once the run has."""
    runs = _runs(request)
    run = _run(request, run_id)
    stopping = request.app.state.stopping

    async def changes() -> AsyncIterator[str]:
        seq = after
        last: tuple[Any, ...] | None = None
        while True:
            view = _view(runs, run, seq)
            question = view["question"]["id"] if view["question"] else None
            mark = (
                view["seq"],
                view["state"],
                view["cancelled"],
                json.dumps(view["progress"]),
                question,
            )
            if mark != last:
                last = mark
                seq = view["seq"]
                yield f"data: {json.dumps(view)}\n\n"
            else:
                yield ": ping\n\n"
            if view["state"] == "ended" or await request.is_disconnected():
                return
            if stopping.is_set():
                return  # the page opens the stream again once it can
            await wait_for_change(partial(runs.wait, run, seq), stopping)

    return StreamingResponse(
        changes(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


class AnswerBody(BaseModel):
    id: str
    """The question's id, so an answer meant for another question is refused."""
    value: Any = None


@router.post("/runs/{run_id}/answer")
def answer(request: Request, run_id: str, body: AnswerBody) -> dict[str, Any]:
    runs = _runs(request)
    run = _run(request, run_id)
    try:
        runs.answer(run, body.id, body.value)
    except NoQuestion as error:
        raise HTTPException(409, str(error)) from None
    except AnswerError as error:
        raise HTTPException(422, f"{error}.") from None
    return _view(runs, run, after=run.seq)


@router.post("/runs/{run_id}/stop")
def stop(request: Request, run_id: str) -> dict[str, Any]:
    """Stop at the open question, or the next one. The job is saved there."""
    runs = _runs(request)
    run = _run(request, run_id)
    runs.stop(run)
    return _view(runs, run, after=run.seq)


@router.post("/runs/{run_id}/cancel")
def cancel(request: Request, run_id: str) -> dict[str, Any]:
    """Stop at once, whatever the run is doing. What a tracker was sent already
    cannot be taken back."""
    runs = _runs(request)
    run = _run(request, run_id)
    runs.cancel(run)
    return _view(runs, run, after=run.seq)


@router.get("/runs/{run_id}/files/{path:path}", response_model=None)
def files(request: Request, run_id: str, path: str) -> FileResponse:
    """A file of the open question's (a screenshot, its review page), and
    only while it is open."""
    runs = _runs(request)
    root = files_of(runs.snapshot(_run(request, run_id))["question"])
    if root is None:
        raise HTTPException(404)
    file = (root / path).resolve()
    if root not in file.parents or not file.is_file():
        raise HTTPException(404)
    return FileResponse(file, headers={"Cache-Control": "no-store"})
