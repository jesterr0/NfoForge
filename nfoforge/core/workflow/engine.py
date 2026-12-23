"""Running a release from a path to its trackers, without any interface.

`Workflow.start` takes a `ReleaseRequest` and walks the stages `plan_stages`
lays out, calling `steps.STEPS` for each. It reports only through an
`EventSink` and asks only through a `DecisionPolicy`, so the same run can be
driven from a terminal, a server or a test.

A run that stops at a question it cannot answer (safe mode) is saved as a job
waiting for input, with everything done so far. `Workflow.resume` restores it
and carries on from the stage it stopped at, with the answer. A run that fails
is saved too, as failed, once there is anything to save; a refused one keeps
the question, so it can be answered and resumed. A run that uploads is archived,
so trackers can be added to it later -- including one
that failed after a tracker had the release, which is never resumed from here.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
import traceback
from typing import TYPE_CHECKING, Any

from nfoforge.backend.images import ImagesBackEnd
from nfoforge.backend.jobs import (
    JobAssetError,
    JobCodecError,
    JobStoreError,
    archive_completed_run,
    build_job_document,
    context_from_dict,
    default_job_name,
    load_archived,
    load_job,
    read_job_asset,
    rebuild_job_document,
    save_new_job,
    write_job_document,
)
from nfoforge.backend.media_search import MediaSearchBackEnd
from nfoforge.backend.process import ProcessBackEnd
from nfoforge.backend.upload_retry import TrackerRunOutcome
from nfoforge.backend.utils import cancellation
from nfoforge.context.factory import create_processing_context
from nfoforge.core.workflow.answers import secret_fields
from nfoforge.core.workflow.decisions import (
    LIVE_KINDS,
    Answered,
    Decision,
    DecisionKind,
    DecisionPolicy,
    DecisionStop,
    Pending,
    Resolution,
    policy_for,
)
from nfoforge.core.workflow.events import (
    DecisionNeeded,
    EventSink,
    JobStateChanged,
    LoggingSink,
    LogLevel,
    LogLine,
    StageFinished,
    StageStarted,
)
from nfoforge.core.workflow.preflight import preflight_problems
from nfoforge.core.workflow.request import ReleaseRequest
from nfoforge.core.workflow.stages import RoutingOptions, Stage, next_stage
from nfoforge.core.workflow.steps import STEPS, Run, WorkflowError
from nfoforge.enums.automation import AutomationMode, JobState
from nfoforge.enums.tracker_selection import TrackerSelection
from nfoforge.exceptions import plain_error
from nfoforge.utils.secret_redaction import scrub_secrets
from nfotokens.utils.media_info_utils import clear_restored_mediainfo

if TYPE_CHECKING:
    from nfoforge.config.config import ConfigManager

_SAVE_ERRORS = (JobAssetError, JobCodecError, JobStoreError, OSError, RuntimeError)


@dataclass(slots=True)
class WorkflowResult:
    """How a run ended."""

    state: JobState
    stage: Stage
    """The stage it finished at, or stopped or failed in."""
    job_path: Path | None = None
    """The saved job, when one was written: waiting, failed, or the archive."""
    error: str | None = None
    decision: Decision | None = None
    """The question a waiting or refused run stopped at."""
    outcomes: dict[TrackerSelection, TrackerRunOutcome] = field(default_factory=dict)


NO_BASE_TORRENT = (
    "The torrent saved with this release is missing or damaged, so it cannot be "
    "sent to more trackers."
)


class _RecordingPolicy:
    """Keeps every answer given, so a saved job can reuse it on resume."""

    def __init__(self, inner: DecisionPolicy, answers: dict[str, Any]) -> None:
        self._inner = inner
        self._answers = answers

    def resolve(self, decision: Decision, /) -> Resolution:
        resolution = self._inner.resolve(decision)
        if decision.kind in LIVE_KINDS or secret_fields(decision):
            # never written into the job, even when given in advance; a
            # resumed run asks again
            self._answers.pop(decision.id, None)
        elif isinstance(resolution, Answered):
            self._answers[decision.id] = resolution.value
        return resolution

    def given(self, decision: Decision, /) -> Answered | None:
        return self._inner.given(decision)


def routing_for(request: ReleaseRequest, settings: Any) -> RoutingOptions:
    """The optional stages this run goes through, with the request's say."""
    profile = RoutingOptions.from_settings(settings)
    rename = request.rename
    if request.no_screenshots:
        screenshots = False
    elif request.screenshot_dir is not None or request.screenshot_urls:
        screenshots = True
    else:
        screenshots = profile.screenshots
    return RoutingOptions(
        rename_movies=profile.rename_movies if rename is None else rename,
        rename_series=profile.rename_series if rename is None else rename,
        screenshots=screenshots,
    )


class Workflow:
    def __init__(
        self,
        config: ConfigManager,
        *,
        sink: EventSink | None = None,
        ask: Callable[[Decision], Any] | None = None,
        process_backend: ProcessBackEnd | None = None,
        search_backend: MediaSearchBackEnd | None = None,
        images_backend: ImagesBackEnd | None = None,
        stopping: Callable[[], bool] | None = None,
    ) -> None:
        """`ask` puts a question to a person; interactive runs need it.
        `stopping` says whether the run was asked to stop: an upload then
        leaves the trackers it has not started on."""
        settings = config.settings
        self.config = config
        self.sink = sink or LoggingSink()
        self.ask = ask
        self.stopping = stopping or (lambda: False)
        self.process_backend = process_backend or ProcessBackEnd(config)
        self.search_backend = search_backend or MediaSearchBackEnd(
            language=settings.general.tmdb_language,
            timeout=settings.general.timeout,
            api_key=settings.api_keys.tmdb_api_key,
        )
        self.images_backend = images_backend or ImagesBackEnd()

    # -- entry points ----------------------------------------------------
    def start(
        self, request: ReleaseRequest, answers: Mapping[str, Any] | None = None
    ) -> WorkflowResult:
        """Run `request` from the beginning.

        `answers` are given in advance, keyed by `Decision.id`. A request that
        cannot succeed for reasons knowable up front is refused before any
        work is done.
        """
        refused = self._preflight(request, Stage.INPUT, answers or {})
        if refused:
            return refused

        context = create_processing_context(
            self.config.settings, self.config.plugin_manager
        )
        return self._run(request, context, Stage.INPUT, dict(answers or {}), None)

    def resume(
        self,
        job_path: Path,
        answers: Mapping[str, Any] | None = None,
        *,
        seen_dupes: frozenset[str] | None = None,
    ) -> WorkflowResult:
        """Carry on a saved headless job from the stage it stopped at.

        `answers` settle the question it was waiting on (and any others),
        keyed by `Decision.id`; they are added to the answers already given.
        The profile is checked again for what is still ahead, since it may
        have changed since the save; a refusal leaves the job as it was, so it
        can be resumed once the profile is fixed.

        `seen_dupes` is for a draft being uploaded: the trackers shown with a
        possible duplicate when it was approved.
        """
        try:
            job = load_job(job_path)
        except _SAVE_ERRORS as error:
            return WorkflowResult(JobState.FAILED, Stage.INPUT, job_path, str(error))
        extending = (
            job.archived and job.draft is not None and job.state is JobState.RUNNING
        )
        if job.archived and not extending:
            # an archive's trackers are settled per tracker, which the web
            # UI does; carrying on from its stage here would send the release again
            return WorkflowResult(
                JobState.FAILED,
                Stage.INPUT,
                job_path,
                "This job already uploaded to a tracker, so it is kept as an "
                "archive. Add trackers to it in NfoForge or the web UI instead.",
            )
        if job.state is JobState.DRAFT:
            return WorkflowResult(
                JobState.FAILED,
                Stage.INPUT,
                job_path,
                "This is a draft, which is worked on and uploaded from the web UI.",
            )
        if not job.request:
            return WorkflowResult(
                JobState.FAILED,
                Stage.INPUT,
                job_path,
                "This job was not started by a headless run, so it has no "
                "request to resume. Open it in NfoForge instead.",
            )
        request = ReleaseRequest.from_dict(job.request)
        stage = Stage(job.stage) if job.stage else Stage.INPUT
        given = dict(answers or {})
        answers = dict(job.decision_answers) | given
        earlier_nfos: Mapping[str, str] = {}
        overview = str(DecisionKind.OVERVIEW)
        if request.mode is AutomationMode.INTERACTIVE and overview not in given:
            # it was reviewed, then stopped or failed: show it again, with the
            # changes made to it, rather than upload on an old yes
            earlier = answers.pop(overview, None)
            if isinstance(earlier, dict):
                earlier_nfos = dict(earlier.get("nfos") or {})
        dupes = str(DecisionKind.DUPES_FOUND)
        if answers.get(dupes) is False and dupes not in given:
            # "no" stopped the run there, and would again: resuming is a new say
            del answers[dupes]
        refused = self._preflight(request, stage, answers, resuming=True)
        if refused:
            return refused

        # never inherit MediaInfo cached for whichever job ran before this one
        clear_restored_mediainfo()
        context = create_processing_context(
            self.config.settings, self.config.plugin_manager
        )
        try:
            context_from_dict(
                job.context, context, lambda name: read_job_asset(job_path, name)
            )
        except JobCodecError as error:
            return WorkflowResult(JobState.FAILED, stage, job_path, str(error))
        context.loaded_job_path = job_path
        if extending and not load_archived(job, job_path, context):
            return WorkflowResult(JobState.FAILED, stage, job_path, NO_BASE_TORRENT)

        return self._run(
            request,
            context,
            stage,
            answers,
            job_path,
            earlier_nfos=earlier_nfos,
            seen_dupes=seen_dupes,
        )

    def _preflight(
        self,
        request: ReleaseRequest,
        stage: Stage,
        answers: Mapping[str, Any],
        *,
        resuming: bool = False,
    ) -> WorkflowResult | None:
        """The refusal for a run that cannot succeed from `stage`, if it cannot."""
        self.process_backend.nfo_templates = request.templates()
        problems = preflight_problems(
            request,
            self.config,
            screenshots=routing_for(request, self.config.settings).screenshots,
            answers=answers,
            unresolved_prompt_tokens=self.process_backend.unresolved_prompt_tokens,
            from_stage=stage,
        )
        if not problems:
            return None
        if resuming:
            problems.append(
                "The saved job was left as it was; resume it again once this is fixed."
            )
        error = scrub_secrets("\n".join(problems))
        self.sink.emit(LogLine(error, LogLevel.ERROR))
        self.sink.emit(JobStateChanged(JobState.FAILED, error))
        # nothing was written, so there is no job to report as saved
        return WorkflowResult(JobState.FAILED, stage, error=error)

    # -- the run ---------------------------------------------------------
    def _run(
        self,
        request: ReleaseRequest,
        context: Any,
        start: Stage,
        answers: dict[str, Any],
        job_path: Path | None,
        *,
        earlier_nfos: Mapping[str, str] | None = None,
        seen_dupes: frozenset[str] | None = None,
    ) -> WorkflowResult:
        policy = _RecordingPolicy(
            policy_for(request.mode, ask=self.ask, answers=answers), answers
        )
        run = Run(
            config=self.config,
            request=request,
            context=context,
            policy=policy,
            sink=self.sink,
            process_backend=self.process_backend,
            search_backend=self.search_backend,
            images_backend=self.images_backend,
            earlier_nfos=earlier_nfos or {},
            seen_dupes=seen_dupes,
            stopping=self.stopping,
        )
        routing = routing_for(request, self.config.settings)
        self.sink.emit(JobStateChanged(JobState.RUNNING))

        stage: Stage | None = start
        while stage is not None:
            run.stage = stage
            self.sink.emit(StageStarted(str(stage)))
            try:
                cancellation.raise_if_cancelled()
                STEPS[stage](run)
            except DecisionStop as stop:
                return self._stopped(run, stop, answers, job_path)
            except WorkflowError as error:
                return self._failed(run, str(error), answers, job_path)
            except Exception as error:
                self.sink.emit(
                    LogLine(scrub_secrets(traceback.format_exc()), LogLevel.DEBUG)
                )
                # what a killed program or a dropped request says is no news
                told = (
                    cancellation.CANCELLED
                    if cancellation.cancelled()
                    else plain_error(error)
                )
                return self._failed(run, told, answers, job_path)
            self.sink.emit(StageFinished(str(stage)))
            stage = next_stage(stage, context.media_search.media_type, routing)

        return self._completed(run, answers, job_path)

    def _stopped(
        self,
        run: Run,
        stop: DecisionStop,
        answers: dict[str, Any],
        job_path: Path | None,
    ) -> WorkflowResult:
        decision = stop.decision
        self.sink.emit(DecisionNeeded(decision.to_dict()))
        if isinstance(stop.resolution, Pending):
            path = self._save(
                run, JobState.WAITING_FOR_INPUT, answers, job_path, decision=decision
            )
            self.sink.emit(JobStateChanged(JobState.WAITING_FOR_INPUT, decision.prompt))
            return WorkflowResult(
                JobState.WAITING_FOR_INPUT,
                run.stage,
                path,
                None if path else "The job could not be saved to wait for input",
                decision,
                dict(run.outcomes),
            )
        return self._failed(run, str(stop), answers, job_path, decision=decision)

    def _failed(
        self,
        run: Run,
        error: str,
        answers: dict[str, Any],
        job_path: Path | None,
        decision: Decision | None = None,
    ) -> WorkflowResult:
        error = scrub_secrets(error)
        self.sink.emit(LogLine(error, LogLevel.ERROR))
        if any(not outcome.is_safe_to_reupload() for outcome in run.outcomes.values()):
            # Something reached a tracker before the failure. Saved as an
            # ordinary job it would resume into a second upload, so it is
            # archived. If that
            # cannot be written, nothing is: a job without the outcomes is
            # the duplicate this avoids.
            path = self._archive(run, JobState.FAILED, answers, error=error)
        else:
            path = self._save(
                run, JobState.FAILED, answers, job_path, decision=decision, error=error
            )
        self.sink.emit(JobStateChanged(JobState.FAILED, error))
        return WorkflowResult(
            JobState.FAILED, run.stage, path, error, decision, dict(run.outcomes)
        )

    def _completed(
        self, run: Run, answers: dict[str, Any], job_path: Path | None
    ) -> WorkflowResult:
        path = job_path
        if run.uploaded and run.outcomes:
            path = self._archive(run, JobState.COMPLETE, answers) or job_path
        elif job_path is not None:
            # a resumed job that ended with nothing to upload (every tracker
            # skipped as a dupe, say) would otherwise stay waiting forever
            path = self._save(run, JobState.COMPLETE, answers, job_path) or job_path
        self.sink.emit(JobStateChanged(JobState.COMPLETE))
        return WorkflowResult(
            JobState.COMPLETE, run.stage, path, outcomes=dict(run.outcomes)
        )

    def _archive(
        self,
        run: Run,
        state: JobState,
        answers: dict[str, Any],
        *,
        error: str | None = None,
    ) -> Path | None:
        """Archive a run that reached a tracker.

        Trackers that uploaded, or may have, are recorded as such, so nothing
        can send to them again. Returns the archive's path, or None (having
        said why) when it could not be written.
        """
        try:
            archive = archive_completed_run(
                run.context,
                run.outcomes,
                working_dir=self.config.settings.general.working_dir,
                config_profile=self.config.program.current_config,
            )
            path = run.context.loaded_job_path
            if path is not None:
                archive.state = state
                archive.stage = str(run.stage)
                archive.request = run.request.to_dict()
                archive.pending_decision = None
                archive.draft = None
                archive.decision_answers = dict(answers)
                archive.error = error
                write_job_document(archive, path)
        except _SAVE_ERRORS as save_error:
            self.sink.emit(
                LogLine(
                    f"The run's archive could not be saved: {save_error}",
                    LogLevel.ERROR,
                )
            )
            return None
        return path

    def _save(
        self,
        run: Run,
        state: JobState,
        answers: dict[str, Any],
        job_path: Path | None,
        *,
        decision: Decision | None = None,
        error: str | None = None,
    ) -> Path | None:
        """Write the run as a job, or say why it could not be. Returns its path.

        Nothing is saved for a run that never read its input: there is no
        release to save yet, and starting over costs nothing. The exception is
        a question asked while reading it (a disc's playlist, an input
        plugin's): the job is what that question waits in.
        """
        context = run.context
        media_input = context.media_input
        waiting_at_input = (
            state is JobState.WAITING_FOR_INPUT and run.stage is Stage.INPUT
        )
        if run.request.dry_run or (
            not media_input.file_list_mediainfo and not waiting_at_input
        ):
            return None
        if not media_input.file_list_mediainfo:
            # waiting at input: the files are found again on resume, and a
            # job cannot hold files it has no MediaInfo for
            media_input.file_list.clear()
            if media_input.input_path is None:
                media_input.input_path = run.request.path.expanduser()
        try:
            if job_path is None:
                job, job_path = save_new_job(
                    context,
                    name=default_job_name(context),
                    working_dir=self.config.settings.general.working_dir,
                    config_profile=self.config.program.current_config,
                )
            else:
                job = load_job(job_path)
                job.context = (
                    rebuild_job_document(job, job_path, context)
                    if job.archived  # its files may be gone
                    else build_job_document(context, job_path)
                )
            job.state = state
            job.stage = str(run.stage)
            job.request = run.request.to_dict()
            job.pending_decision = decision.to_dict() if decision else None
            job.decision_answers = dict(answers)
            job.error = error
            if state is JobState.COMPLETE:
                job.draft = None
            write_job_document(job, job_path)
        except _SAVE_ERRORS as save_error:
            self.sink.emit(
                LogLine(f"The job could not be saved: {save_error}", LogLevel.ERROR)
            )
            return None
        return job_path
