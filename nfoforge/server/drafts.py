"""The drafts the web UI has open, and the thread that works them out.

A draft can be approved instead of uploaded there and then. The approved ones
are uploaded when asked for, one after the other in the order they were
approved, with nobody to answer a question: one that would ask (a possible
duplicate found since) is left as a draft that says so, and the next one goes.
With the review turned off, a draft is approved and queued once it is ready.

Every draft is a saved job; one is opened the first time the page asks for it,
and stays open. They share process-wide state with each other and with a run
(`Runs.gate`), so one part of one draft is worked on at a time, and none while
a run is going, which includes one waiting at a question. Any number can wait
for their review.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping
from pathlib import Path
import threading
from typing import Any

from nfoforge.backend.jobs import JobStoreError, load_job
from nfoforge.backend.upload_retry import TrackerRunOutcome
from nfoforge.config.config import ConfigManager
from nfoforge.config.paths import default_paths
from nfoforge.core.listings import JobNotFound, find_job, profile_jobs
from nfoforge.core.profile_settings import (
    SettingsError,
    remember_image_hosts,
    remember_trackers,
)
from nfoforge.core.templates import Preview
from nfoforge.core.trackers.validate import resolve_tracker_names
from nfoforge.core.workflow.decisions import Decision, DecisionKind
from nfoforge.core.workflow.draft import DraftError, ReleaseDraft
from nfoforge.core.workflow.engine import Workflow, WorkflowResult
from nfoforge.core.workflow.events import EventSink, FanOutSink, LoggingSink
from nfoforge.core.workflow.request import ReleaseRequest
from nfoforge.enums.automation import JobState
from nfoforge.logger.nfo_forge_logger import LOG
from nfoforge.server.notify import NoticeKind, Notifier
from nfoforge.server.runs import Ask, Run, RunBusy, Runs

_LOOK_AGAIN_SECONDS = 0.5
"""How often a waiting upload looks whether the run before it is over."""
_PREVIEW_WAIT_SECONDS = 5.0


class Drafts:
    def __init__(self, runs: Runs, notifier: Notifier | None = None) -> None:
        self._runs = runs
        self._notifier = notifier or Notifier()
        self._untold: dict[str, str] = {}
        """The drafts started since the server was, until they are first ready
        for review: what was last said of each. After that somebody has them."""
        self._lock = threading.Condition()
        self._open: dict[str, ReleaseDraft] = {}
        self._worker: threading.Thread | None = None
        self._last: ReleaseDraft | None = None
        """The draft whose context, and cached MediaInfo, is loaded."""
        self._runs_seen = 0
        """How many runs there were then; each clears what is cached."""
        self._queue: list[tuple[ConfigManager, ReleaseDraft]] = []
        """The approved drafts on their way out, in order."""
        self._approved: dict[str, str | None] = {}
        """When each draft not open here was approved, as it was saved."""

    # -- the page's side ---------------------------------------------------
    def create(self, config: ConfigManager, request: ReleaseRequest) -> ReleaseDraft:
        """Start a draft. ValueError when there is nothing at its path."""
        draft = ReleaseDraft.create(Workflow(config), request)
        with self._lock:
            self._open[draft.path.name] = draft
            self._untold[draft.path.name] = ""
        self.wake()
        return draft

    def remember_trackers(self, config: ConfigManager, names: Collection[str]) -> None:
        """Tick the trackers `names` for the profile's next new release."""
        picked, _unknown = resolve_tracker_names(
            names, config.settings.trackers.by_selection()
        )
        if not picked:
            return
        profile = config.program.current_config
        try:
            remember_trackers(default_paths().user_configs / f"{profile}.toml", picked)
        except (OSError, SettingsError) as error:
            LOG.warning(LOG.LOG_SOURCE.BE, f"The trackers were not remembered: {error}")

    def extend(self, config: ConfigManager, name: str) -> ReleaseDraft:
        """Open an uploaded release to send it to more trackers. JobNotFound
        when there is none, DraftError when it cannot be."""
        path = find_job(profile_jobs(config), name).path
        with self._lock:
            draft = self._open.get(path.name)
            if draft is None or draft.closed:
                draft = ReleaseDraft.extend(Workflow(config), path)
                self._open[path.name] = draft
        self.wake()
        return draft

    def reopen(
        self, config: ConfigManager, name: str, there: Collection[str]
    ) -> ReleaseDraft:
        """Make a draft again of one whose upload was cut off, without the
        trackers that turned out to have it (`there`)."""
        path = self.idle_job(config, name)
        with self._lock:
            draft = ReleaseDraft.reopen(Workflow(config), path, there)
            self._open[path.name] = draft
        self.wake()
        return draft

    def idle_job(self, config: ConfigManager, name: str) -> Path:
        """Where the saved job `name` is, for changing it there. DraftError
        while it is open as a draft, which would write over the change."""
        path = find_job(profile_jobs(config), name).path
        with self._lock:
            draft = self._open.get(path.name)
            if draft is not None and not draft.closed:
                raise DraftError("This release is being worked on")
        if load_job(path).state is JobState.DRAFT:
            raise DraftError("This release is being worked on")
        run = self._runs.current()
        if run is not None and not run.ended and run.saved_job == path.name:
            raise DraftError("This release is being uploaded")
        return path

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
            approved = draft.approved_at if draft else self._approved_at(job.path)
            rows.append(
                {
                    "id": job.path.name,
                    "name": job.name,
                    "created_at": job.created_at,
                    "summary": job.summary.to_dict(),
                    "media_available": job.media_available,
                    "state": draft.state if draft else None,
                    "approved_at": approved,
                    "queued": draft is not None and self.queued(draft),
                    "error": draft.problem if draft else None,
                }
            )
        return rows

    def _approved_at(self, path: Path) -> str | None:
        """When the draft saved at `path` was approved. Read once: only an
        open draft changes."""
        if path.name not in self._approved:
            try:
                saved = load_job(path).draft or {}
            except JobStoreError:
                return None
            self._approved[path.name] = (saved.get("approval") or {}).get("at")
        return self._approved[path.name]

    def preview_nfo(
        self, draft: ReleaseDraft, text: str, template: str, prompts: Mapping[str, str]
    ) -> tuple[str, Preview]:
        """`ReleaseDraft.preview_nfo`, between what else is being worked on.
        DraftError when that takes too long to wait for."""
        if not self._runs.gate.acquire(timeout=_PREVIEW_WAIT_SECONDS):
            raise DraftError("Another release is being worked on. Try again shortly")
        try:
            self._load(draft)
            return draft.preview_nfo(text, template, prompts)
        finally:
            self._runs.gate.release()

    def rename_template(self, config: ConfigManager, name: str, new: str) -> None:
        """Have the profile's drafts that picked the template `name` for a
        tracker use it by its `new` name."""
        for job in profile_jobs(config):
            with self._lock:
                draft = self._open.get(job.path.name)
            if draft is not None:
                picked = {} if draft.closed else draft.request.tracker_templates
            elif job.state is JobState.DRAFT:
                try:
                    saved = load_job(job.path).request or {}
                except JobStoreError:
                    continue
                picked = saved.get("tracker_templates") or {}
            else:
                continue
            if name not in picked.values():
                continue
            renamed = {
                tracker: new if template == name else template
                for tracker, template in picked.items()
            }
            try:
                self.get(config, job.path.name).change({"tracker_templates": renamed})
            except (DraftError, JobStoreError, JobNotFound, ValueError) as error:
                # it says itself that its template is gone
                LOG.warning(LOG.LOG_SOURCE.BE, f"{job.name} keeps {name}: {error}")
        self.wake()

    # -- the approved ones -------------------------------------------------
    def upload_approved(self, config: ConfigManager) -> int:
        """Upload the profile's approved drafts, one after the other. Returns
        how many were added to those already on their way."""
        rows = [row for row in self.listing(config) if row["approved_at"]]
        added = 0
        for row in sorted(rows, key=lambda row: row["approved_at"]):
            try:
                draft = self.get(config, row["id"])
            except (JobNotFound, DraftError, JobStoreError) as error:
                LOG.warning(LOG.LOG_SOURCE.BE, f"Could not open a draft: {error}")
                continue
            added += self.enqueue(config, draft)
        return added

    def enqueue(self, config: ConfigManager, draft: ReleaseDraft) -> bool:
        with self._lock:
            if draft.uploading or any(item is draft for _, item in self._queue):
                return False
            self._queue.append((config, draft))
        self.wake()
        return True

    def dequeue(self, draft: ReleaseDraft) -> None:
        """Keep `draft` from going out by itself: approved again later, it
        waits for the other approved ones."""
        with self._lock:
            self._queue = [item for item in self._queue if item[1] is not draft]

    def queued(self, draft: ReleaseDraft) -> bool:
        with self._lock:
            waits = any(item is draft for _, item in self._queue)
        # taken back or changed since, it is left out when its turn comes
        return waits and draft.approved is not None

    def stop_queue(self, config: ConfigManager) -> None:
        """Leave the profile's approved drafts that have not started. They
        stay approved."""
        profile = config.program.current_config
        with self._lock:
            self._queue = [item for item in self._queue if item[1].profile != profile]

    def _next_upload(self) -> tuple[ConfigManager, ReleaseDraft] | None:
        """The approved draft to upload now, taken off the queue. The lock is
        held."""
        if self.blocked_by() is not None:
            return None
        while self._queue:
            config, draft = self._queue[0]
            if draft.approved is not None and draft.state == "working":
                return None  # checked again first; the order stands
            self._queue.pop(0)
            if draft.approved is not None and draft.ready:
                return config, draft
        return None

    def _upload_next(self, config: ConfigManager, draft: ReleaseDraft) -> None:
        try:
            self.upload(config, draft, draft.approved, attended=False)
        except RunBusy:  # one was started by hand just now
            with self._lock:
                self._queue.insert(0, (config, draft))
        except Exception as error:
            LOG.error(LOG.LOG_SOURCE.BE, f"An approved draft did not start: {error}")

    def leave(self, profile: str) -> None:
        """Let go of a profile that is about to be deleted. Its drafts stay in
        the working folder. DraftError while something of it goes on."""
        run = self._runs.current()
        if run is not None and not run.ended and run.profile == profile:
            raise DraftError(f"{run.title} is running with this profile")
        with self._lock:
            own = [d for d in self._open.values() if d.profile == profile]
            waiting = [draft for _, draft in self._queue if draft.profile == profile]
            busy = next((d for d in own if d.state in ("working", "uploading")), None)
            if busy or waiting:
                raise DraftError(
                    f"{(busy or waiting[0]).name} is being worked on with this profile"
                )
            for draft in own:
                self._open.pop(draft.path.name, None)
                self._untold.pop(draft.path.name, None)

    def delete(self, draft: ReleaseDraft) -> None:
        draft.delete()
        with self._lock:
            self._open.pop(draft.path.name, None)
            self._untold.pop(draft.path.name, None)

    def upload(
        self,
        config: ConfigManager,
        draft: ReleaseDraft,
        trackers: list[str] | None,
        *,
        attended: bool = True,
    ) -> Run:
        """Upload `draft` as a run, which the page follows as any other.

        RunBusy while another run is going, and the draft stays as it was.
        """
        answers, seen = draft.prepare_upload(trackers, attended=attended)
        hosts = draft.picked_hosts(answers[str(DecisionKind.OVERVIEW)]["trackers"])

        def job(ask: Ask, sink: EventSink) -> WorkflowResult:
            error: str | None = "The upload stopped unexpectedly"
            result: WorkflowResult | None = None

            def ask_and_tell(decision: Decision) -> Any:
                self._notifier.tell(
                    config, NoticeKind.QUESTION, draft.name, decision.prompt
                )
                return ask(decision)

            try:
                result = Workflow(
                    config,
                    sink=FanOutSink(sink, LoggingSink()),
                    ask=ask_and_tell,
                    stopping=self._runs.stopping,
                ).resume(draft.path, answers, seen_dupes=seen)
                error = result.error
                return result
            finally:
                draft.after_upload(error)
                self._tell_outcome(config, draft, result, error)
                self.wake()

        try:
            saved = draft.path.name
            run = self._runs.start(draft.profile, draft.name, job, saved, draft=saved)
        except BaseException:
            draft.cancel_upload()
            raise
        draft.uploading_in(run.id)
        if hosts:
            try:
                path = default_paths().user_configs / f"{draft.profile}.toml"
                remember_image_hosts(path, hosts)
            except SettingsError as error:
                LOG.warning(
                    LOG.LOG_SOURCE.BE, f"The image hosts were not remembered: {error}"
                )
        return run

    def _tell_outcome(
        self,
        config: ConfigManager,
        draft: ReleaseDraft,
        result: WorkflowResult | None,
        error: str | None,
    ) -> None:
        """Say how an upload ended: one message, whatever each tracker did."""
        by_outcome: dict[TrackerRunOutcome, list[str]] = {}
        for tracker, outcome in (result.outcomes if result else {}).items():
            by_outcome.setdefault(outcome, []).append(str(tracker.value))
        lines = [
            f"{outcome.name.capitalize().replace('_', ' ')}: {', '.join(trackers)}"
            for outcome, trackers in by_outcome.items()
        ]
        if error:
            lines.append(error)
        if TrackerRunOutcome.UPLOADED in by_outcome:
            kind = NoticeKind.UPLOADED
        elif not error and set(by_outcome) == {TrackerRunOutcome.UPLOAD_DISABLED}:
            kind = NoticeKind.MADE
        else:
            kind = NoticeKind.FAILED
        self._notifier.tell(config, kind, draft.name, "\n".join(lines))

    def _tell_progress(self, draft: ReleaseDraft) -> None:
        """Say that a new draft waits for somebody, once for each thing it
        waits for."""
        said = self._untold.get(draft.path.name)
        state = draft.state
        if said is None or state in ("working", "uploading"):
            return
        if state in ("needs_input", "error"):
            text = draft.waits_for()
            if text != said:
                self._untold[draft.path.name] = text
                self._notifier.tell(draft.config, NoticeKind.QUESTION, draft.name, text)
            return
        del self._untold[draft.path.name]
        # one that goes out by itself is said to have been uploaded
        if state == "ready" and not draft.goes_by_itself:
            self._notifier.tell(draft.config, NoticeKind.REVIEW, draft.name)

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

    def _load(self, draft: ReleaseDraft) -> None:
        """Make `draft` the one whose context is loaded. The gate is held."""
        runs = len(self._runs.all())
        if draft is not self._last or runs != self._runs_seen:
            # another release's MediaInfo is in the cache
            if self._last is not None:
                self._last.park()
            draft.park()
            self._last, self._runs_seen = draft, runs

    def _work(self) -> None:
        while True:
            with self._lock:
                while True:
                    self._queue += [
                        (draft.config, draft)
                        for draft in self._open.values()
                        if draft.approve_itself()
                    ]
                    upload, draft = self._next_upload(), None
                    if upload is not None or (draft := self._next()) is not None:
                        break
                    self._lock.wait(_LOOK_AGAIN_SECONDS if self._queue else None)
            if upload is not None:
                self._upload_next(*upload)
            if draft is None:
                continue
            with self._runs.gate:
                self._load(draft)
                try:
                    draft.work()
                    self._tell_progress(draft)
                except Exception as error:
                    # `work` reports a part's problem on the part; this is the
                    # draft itself, which must not take the others with it
                    LOG.error(LOG.LOG_SOURCE.BE, f"A draft failed: {error}")
                    with self._lock:
                        self._open.pop(draft.path.name, None)
