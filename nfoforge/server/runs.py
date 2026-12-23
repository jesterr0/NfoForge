"""Runs started from the web UI, and the questions they ask there.

A run is ordinary blocking code (`Workflow.start` / `resume`), so it goes on a
thread of its own, the way the full-screen terminal interface runs it. It
reaches the page two ways:

- its events are kept, numbered, and streamed to the page (`events_after`),
  so a page opened mid-run, or reloaded, sees the whole run so far;
- `ask` puts the question up and blocks the run's thread until the page
  answers it (`answer`), or the run is stopped there (`stop`).

`cancel` ends a run at once instead (see `cancellation`).

One run at a time: a run reads and writes process-wide state (MediaInfo's cache,
the profile's working folder). The
run lives in the server, not the page, so closing the tab leaves it waiting at
its question until somebody opens the page again.
"""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import Future
from dataclasses import dataclass, field
from datetime import UTC, datetime
import threading
import traceback
from typing import Any
import uuid

from nfoforge.backend.utils import cancellation
from nfoforge.backend.utils.cancellation import Cancellation
from nfoforge.core.workflow.answers import check_answer
from nfoforge.core.workflow.decisions import DECLINED, Decision
from nfoforge.core.workflow.engine import WorkflowResult
from nfoforge.core.workflow.events import (
    Event,
    EventSink,
    LogLevel,
    LogLine,
    ProgressEvent,
)
from nfoforge.enums.automation import JobState
from nfoforge.exceptions import plain_error
from nfoforge.logger.nfo_forge_logger import LOG

type Ask = Callable[[Decision], Any]
type Job = Callable[[Ask, EventSink], WorkflowResult]

_KEPT_EVENTS = 5000
"""Events kept per run. Progress is not kept (only the latest is), so this is
log lines and stages; a run that logs more keeps its newest."""


class RunBusy(RuntimeError):
    """Another run is still going."""


class RunNotFound(LookupError):
    pass


class NoQuestion(RuntimeError):
    """The run is not waiting on the question that was answered."""


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


@dataclass
class Run:
    id: str
    profile: str
    title: str
    saved_job: str = ""
    """The saved job it carries on or uploads, by its folder's name."""
    draft: str = ""
    """The draft it uploads, by the same name. Its own page shows the run."""
    started_at: str = field(default_factory=_now)
    ended_at: str | None = None
    state: str = "running"
    """running, waiting (at a question), stopping, or ended."""
    events: list[dict[str, Any]] = field(default_factory=list)
    """Every event but progress, numbered by `seq`, with when it was (`at`)."""
    progress: dict[str, Any] | None = None
    """The latest progress, cleared when a stage starts or ends."""
    question: Decision | None = None
    result: WorkflowResult | None = None
    error: str | None = None
    """What the run raised, when it did not return."""
    seq: int = 0
    stopping: bool = False
    cancellation: Cancellation = field(default_factory=Cancellation)
    _answer: Future[Any] | None = None

    @property
    def ended(self) -> bool:
        return self.state == "ended"


class Runs:
    """The web UI's runs: the current one, and those that ended since start."""

    def __init__(self) -> None:
        self._lock = threading.Condition()
        self._runs: dict[str, Run] = {}
        self._current: Run | None = None
        self.gate = threading.Lock()
        """Held by whoever is using the process-wide state: a run, or a draft
        being worked on (`drafts.Drafts`), which a run waits for."""

    # -- the page's side ---------------------------------------------------
    def start(
        self,
        profile: str,
        title: str,
        job: Job,
        saved_job: str = "",
        *,
        draft: str = "",
    ) -> Run:
        """Start `job` on its own thread; RunBusy while another is going."""
        with self._lock:
            if self._current is not None and not self._current.ended:
                raise RunBusy(
                    f"{self._current.title} is still running; finish or stop it first"
                )
            run = Run(
                id=uuid.uuid4().hex[:12],
                profile=profile,
                title=title,
                saved_job=saved_job,
                draft=draft,
            )
            self._runs[run.id] = run
            self._current = run
        threading.Thread(
            target=self._run, args=(run, job), name="nfoforge-web-run", daemon=True
        ).start()
        return run

    def current(self) -> Run | None:
        return self._current

    def busy(self) -> bool:
        """Whether a run is going on."""
        run = self._current
        return run is not None and not run.ended

    def stopping(self) -> bool:
        """Whether the run going on was asked to stop."""
        run = self._current
        return run is not None and run.stopping and not run.ended

    def all(self) -> list[Run]:
        """Newest first."""
        return sorted(self._runs.values(), key=lambda run: run.started_at, reverse=True)

    def get(self, run_id: str) -> Run:
        run = self._runs.get(run_id)
        if run is None:
            raise RunNotFound(run_id)
        return run

    def snapshot(self, run: Run, after: int = 0) -> dict[str, Any]:
        """The run as it stands, with its events numbered above `after`."""
        with self._lock:
            return {
                "id": run.id,
                "profile": run.profile,
                "title": run.title,
                "draft": run.draft or None,
                "started_at": run.started_at,
                "ended_at": run.ended_at,
                "state": run.state,
                "cancelled": run.cancellation.cancelled,
                "seq": run.seq,
                "events": [event for event in run.events if event["seq"] > after],
                "progress": run.progress,
                "question": run.question,
                "outcome": outcome_of(run),
            }

    def wait(self, run: Run, seq: int, timeout: float) -> bool:
        """Wait up to `timeout` for anything to change in `run` (an event, its
        progress, its state), unless it has events above `seq` already.
        Returns whether something did."""
        with self._lock:
            return run.seq > seq or run.ended or self._lock.wait(timeout)

    def answer(self, run: Run, decision_id: str, value: Any) -> Any:
        """Give the run's open question its answer, held to its shape.

        Raises NoQuestion when the run is not waiting on `decision_id`, and
        AnswerError when the value does not fit it.
        """
        with self._lock:
            question, waiting = run.question, run._answer
            if question is None or waiting is None or question.id != decision_id:
                raise NoQuestion(f"The run is not waiting on {decision_id}")
            checked = check_answer(question, value)
            self._settle(run, checked)
            return checked

    def stop(self, run: Run) -> None:
        """Stop at the open question, or at the next one the run asks. An
        upload also stops before the next tracker."""
        with self._lock:
            if run.ended:
                return
            run.stopping = True
            if run._answer is not None:
                self._settle(run, DECLINED)
            else:
                run.state = "stopping"
                self._lock.notify_all()

    def cancel(self, run: Run) -> None:
        """Stop at once: kill the programs it runs, and send nothing more."""
        with self._lock:
            if run.ended:
                return
        run.cancellation.cancel()
        self.stop(run)

    # -- the run's side ----------------------------------------------------
    def _run(self, run: Run, job: Job) -> None:
        try:
            with self.gate, cancellation.use(run.cancellation):
                result = job(
                    lambda decision: self._ask(run, decision), _Sink(self, run)
                )
        except BaseException as error:
            result = None
            LOG.error(LOG.LOG_SOURCE.BE, f"A run broke: {traceback.format_exc()}")
            error_text = plain_error(error)
        else:
            error_text = None
        with self._lock:
            run.result = result
            run.error = error_text
            run.question = None
            run.progress = None
            run.state = "ended"
            run.ended_at = _now()
            self._lock.notify_all()

    def _ask(self, run: Run, decision: Decision) -> Any:
        with self._lock:
            if run.stopping:
                return DECLINED
            answer: Future[Any] = Future()
            run.question = decision
            run._answer = answer
            run.state = "waiting"
            run.progress = None  # the work it reported is done; the run waits
            self._record(run, {"kind": "question", "decision": decision.id})
        return answer.result()

    def _settle(self, run: Run, value: Any) -> None:
        """Hand `value` to the waiting run. The lock is held."""
        answer = run._answer
        question = run.question
        run._answer = None
        run.question = None
        run.state = "stopping" if run.stopping else "running"
        if question is not None:
            given = "stopped here" if value is DECLINED else "answered"
            self._record(
                run, {"kind": "answered", "decision": question.id, "given": given}
            )
        if answer is not None:
            answer.set_result(value)

    def _emit(self, run: Run, event: Event) -> None:
        with self._lock:
            if isinstance(event, ProgressEvent):
                run.progress = event.to_dict()
                self._lock.notify_all()
                return
            if isinstance(event, LogLine) and event.level is LogLevel.DEBUG:
                return
            if event.kind in {"stage_started", "stage_finished"}:
                run.progress = None
            self._record(run, event.to_dict())

    def _record(self, run: Run, event: dict[str, Any]) -> None:
        """Number and keep `event`. The lock is held."""
        run.seq += 1
        run.events.append({"seq": run.seq, "at": _now(), **event})
        if len(run.events) > _KEPT_EVENTS:
            del run.events[: len(run.events) - _KEPT_EVENTS]
        self._lock.notify_all()


class _Sink:
    def __init__(self, runs: Runs, run: Run) -> None:
        self._runs = runs
        self._run = run

    def emit(self, event: Event, /) -> None:
        self._runs._emit(self._run, event)


def outcome_of(run: Run) -> dict[str, Any] | None:
    """How an ended run ended, the way `nfoforge upload` reports it."""
    if not run.ended:
        return None
    result = run.result
    if result is None:
        return {"state": str(JobState.FAILED), "error": run.error, "trackers": {}}
    return {
        "state": str(result.state),
        "stage": str(result.stage),
        "job": result.job_path.name if result.job_path else None,
        "error": result.error,
        "decision": result.decision.id if result.decision else None,
        "trackers": {
            str(tracker.value): outcome.name.lower().replace("_", " ")
            for tracker, outcome in result.outcomes.items()
        },
    }
