"""The drafts the web UI has open, and the thread that works them out.

Every draft is a saved job; one is opened the first time the page asks for it,
and stays open. They share process-wide state with each other and with a run
(`Runs.gate`), so one part of one draft is worked on at a time, and none while
a run is going, which includes one waiting at a question. Any number can wait
for their review.
"""

from __future__ import annotations

import threading
from typing import Any

from nfoforge.config.config import ConfigManager
from nfoforge.core.listings import JobNotFound, find_job, profile_jobs
from nfoforge.core.workflow.draft import ReleaseDraft
from nfoforge.core.workflow.engine import Workflow, WorkflowResult
from nfoforge.core.workflow.events import EventSink, FanOutSink, LoggingSink
from nfoforge.core.workflow.request import ReleaseRequest
from nfoforge.enums.automation import JobState
from nfoforge.logger.nfo_forge_logger import LOG
from nfoforge.server.runs import Ask, Run, Runs


class Drafts:
    def __init__(self, runs: Runs) -> None:
        self._runs = runs
        self._lock = threading.Condition()
        self._open: dict[str, ReleaseDraft] = {}
        self._worker: threading.Thread | None = None
        self._last: ReleaseDraft | None = None
        """The draft whose context, and cached MediaInfo, is loaded."""

    # -- the page's side ---------------------------------------------------
    def create(self, config: ConfigManager, request: ReleaseRequest) -> ReleaseDraft:
        """Start a draft. ValueError when there is nothing at its path."""
        draft = ReleaseDraft.create(Workflow(config), request)
        with self._lock:
            self._open[draft.path.name] = draft
        self.wake()
        return draft

    def get(self, config: ConfigManager, name: str) -> ReleaseDraft:
        """The profile's draft `name`, going on with the profile as it is now.
        JobNotFound when there is none, DraftError when it is not a draft."""
        with self._lock:
            draft = self._open.get(name)
            if draft is not None and draft.profile != config.program.current_config:
                raise JobNotFound(name)
            if draft is None:
                path = find_job(profile_jobs(config), name).path
                draft = self._open.get(path.name)
                if draft is None:
                    draft = ReleaseDraft.open(Workflow(config), path)
                    self._open[path.name] = draft
        if draft.outdated_by(config):
            draft.rebase(Workflow(config))
        self.wake()
        return draft

    def listing(self, config: ConfigManager) -> list[dict[str, Any]]:
        """The profile's drafts, newest first. One not opened since the server
        started has no state yet: nothing is worked out until it is."""
        rows = []
        for job in profile_jobs(config):
            with self._lock:
                draft = self._open.get(job.path.name)
            if draft is None and job.state is not JobState.DRAFT:
                continue
            if draft is not None and draft.closed:
                continue
            rows.append(
                {
                    "id": job.path.name,
                    "name": job.name,
                    "created_at": job.created_at,
                    "summary": job.summary.to_dict(),
                    "media_available": job.media_available,
                    "state": draft.state if draft else None,
                }
            )
        return rows

    def delete(self, draft: ReleaseDraft) -> None:
        draft.delete()
        with self._lock:
            self._open.pop(draft.path.name, None)

    def upload(
        self, config: ConfigManager, draft: ReleaseDraft, trackers: list[str] | None
    ) -> Run:
        """Upload `draft` as a run, which the page follows as any other.

        RunBusy while another run is going, and the draft stays as it was.
        """
        answers, seen = draft.prepare_upload(trackers)

        def job(ask: Ask, sink: EventSink) -> WorkflowResult:
            error: str | None = "The upload stopped unexpectedly"
            try:
                result = Workflow(
                    config, sink=FanOutSink(sink, LoggingSink()), ask=ask
                ).resume(draft.path, answers, seen_dupes=seen)
                error = result.error
                return result
            finally:
                draft.after_upload(error)
                self.wake()

        try:
            run = self._runs.start(draft.profile, draft.name, job)
        except BaseException:
            draft.cancel_upload()
            raise
        draft.uploading_in(run.id)
        return run

    def blocked_by(self) -> str | None:
        """The run that keeps drafts from being worked on, by its title."""
        run = self._runs.current()
        return run.title if run is not None and not run.ended else None

    def wake(self) -> None:
        """Have the worker look for something to do."""
        with self._lock:
            if self._worker is None:
                self._worker = threading.Thread(
                    target=self._work, name="nfoforge-web-drafts", daemon=True
                )
                self._worker.start()
            self._lock.notify_all()

    # -- the worker's side -------------------------------------------------
    def _next(self) -> ReleaseDraft | None:
        """The draft to work on: the last one while it has work, so it is not
        read back from disk for every part. The lock is held."""
        drafts = list(self._open.values())
        if self._last in drafts:
            drafts.insert(0, self._last)  # pyright: ignore[reportArgumentType]
        return next((draft for draft in drafts if draft.has_work), None)

    def _work(self) -> None:
        runs_seen = 0
        while True:
            with self._lock:
                while (draft := self._next()) is None:
                    self._lock.wait()
            with self._runs.gate:
                runs = len(self._runs.all())
                if draft is not self._last or runs != runs_seen:
                    # another release's MediaInfo is in the cache
                    if self._last is not None:
                        self._last.park()
                    draft.park()
                    self._last, runs_seen = draft, runs
                try:
                    draft.work()
                except Exception as error:
                    # `work` reports a part's problem on the part; this is the
                    # draft itself, which must not take the others with it
                    LOG.error(LOG.LOG_SOURCE.BE, f"A draft failed: {error}")
                    with self._lock:
                        self._open.pop(draft.path.name, None)
