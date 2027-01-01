"""A release put together part by part, for a page that shows all of it at once.

A headless run goes straight through its stages and stops at a question. A
draft runs the same steps (`steps`), but each belongs to a `Part` with a state
of its own: a part that has a question or a problem holds up only the parts
that need it. Any part can be changed at any time. A change is a field of the
request, or an answer; it makes its part, and those that depend on it, stale,
and `work` works them out again.

Nothing is sent and no file is renamed. `prepare_upload` hands the finished
draft to `Workflow.resume`, which does both, and `after_upload` takes it back
if nothing reached a tracker.

A draft is a saved job in state DRAFT, written after every change, so it
outlives the page and the server. What it learned from the trackers (the
duplicates) is not kept: it is looked up again when the draft is opened, and
the review with it.

Two threads use a draft. One at a time, whoever holds the process-wide state
(MediaInfo's cache), calls `work` or `preview_nfo`; only those touch the processing context. The
page's side reads `view` and changes the request, under the draft's lock.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import MISSING, dataclass, field, fields, replace
from datetime import UTC, datetime
from enum import StrEnum
import hashlib
import json
from pathlib import Path
import re
import shutil
import threading
import time
import traceback
from typing import Any

from nfoforge.backend.graphs import GRAPHS_DIR_NAME
from nfoforge.backend.jobs import (
    JobAssetError,
    JobCodecError,
    JobStoreError,
    JobSummary,
    SavedJob,
    attach_archived_base,
    build_job,
    build_job_document,
    context_from_dict,
    copy_images,
    decode_value,
    default_job_name,
    delete_job,
    forget_kept_archive,
    hold_uncertain,
    job_summary,
    keep_archive,
    load_archived,
    load_job,
    read_job_asset,
    rebuild_job_document,
    restore_archive,
    save_job,
    write_job_document,
)
from nfoforge.backend.jobs.store import (
    JOB_BASE_TORRENT_NAME,
    JOB_IMAGES_DIR_NAME,
    JOB_MEDIAINFO_DIR_NAME,
)
from nfoforge.backend.media_search import MediaSearchBackEnd
from nfoforge.backend.send_release import SendError, destination, problem
from nfoforge.backend.torrent_clients.qbittorrent.save_path import (
    get_qbittorrent_save_path_warning,
    resolve_configured_qbittorrent_save_path,
)
from nfoforge.backend.utils.lookup_cache import LOOKUPS
from nfoforge.config.config import ConfigManager
from nfoforge.config.models import TrackerSettings
from nfoforge.context.factory import create_processing_context
from nfoforge.context.processing_context import ProcessingContext
from nfoforge.core.audio_spectrum import (
    AudioSpectrumError,
    audio_tracks,
    draw_spectrum,
)
from nfoforge.core.disc import describe_playlist
from nfoforge.core.metadata.resolve import mal_number
from nfoforge.core.release_checks import film_length
from nfoforge.core.rename.choices import (
    RenameChoices,
    choices_to_dict,
    common_value,
    record_reasons,
    with_choices,
)
from nfoforge.core.rename.planned import planned_names
from nfoforge.core.rename.series import checked_episode_claims
from nfoforge.core.screenshots.plan import COMPARISON_DIR_NAME, SELECTED_DIR_NAME
from nfoforge.core.series.match import (
    checked_episode_map,
    episodes_for_ordering,
    file_labels,
    find_ordering,
)
from nfoforge.core.templates import Preview, fill
from nfoforge.core.trackers.options import with_options
from nfoforge.core.video_frame import VideoFrameError, draw_frame
from nfoforge.core.workflow.answers import AnswerError, check_answer, secret_fields
from nfoforge.core.workflow.decisions import (
    Answered,
    Decision,
    DecisionKind,
    DecisionStop,
    Pending,
    Refused,
    Resolution,
)
from nfoforge.core.workflow.engine import NO_BASE_TORRENT, Workflow, routing_for
from nfoforge.core.workflow.events import (
    Event,
    LoggingSink,
    LogLevel,
    LogLine,
    ProgressEvent,
)
from nfoforge.core.workflow.pairs import clean_pairs
from nfoforge.core.workflow.request import ReleaseRequest
from nfoforge.core.workflow.review import dupes_shown, overview_decision, renames_shown
from nfoforge.core.workflow.stages import Stage
from nfoforge.core.workflow.steps import (
    ENCODE_LOG_FROM,
    ClaimQuery,
    EpisodeMatching,
    Run,
    ScreenshotChoice,
    WorkflowError,
    apply_overrides,
    ask_if_all_held,
    check_templates,
    check_trackers,
    choose_image_hosts,
    claim_query,
    comparison_crop,
    comparison_pair,
    find_objections,
    identify,
    match_episodes,
    note_release,
    read_input,
    rename,
    render_review,
    render_template,
    resolve_trackers,
    screenshots,
    settle_notes,
    unsuited_trackers,
)
from nfoforge.core.workflow.upload import DupeCheckResult
from nfoforge.enums.automation import AutomationMode, JobState
from nfoforge.enums.media_type import MediaType
from nfoforge.enums.series import EpisodeFormat
from nfoforge.enums.torrent_client import TorrentClientSelection
from nfoforge.enums.tracker_selection import TrackerSelection
from nfoforge.exceptions import TrackerClientError, plain_error
from nfoforge.logger.nfo_forge_logger import LOG
from nfoforge.packages.custom_types import DISABLED_HOST, ImageHostRef, ImageUploadData
from nfoforge.payloads.trackers import TrackerInfo
from nfoforge.utils.secret_redaction import scrub_secrets
from nfotokens.link_files import unlink_release
from nfotokens.rename_files import RenameExecutor, RenamePlan
from nfotokens.settings import ClaimSwitches
from nfotokens.utils.filename_claims import detect_file_claims
from nfotokens.utils.media_info_utils import clear_restored_mediainfo

_SAVE_ERRORS = (JobAssetError, JobCodecError, JobStoreError, OSError, RuntimeError)
_KEPT_EVENTS = 500


class Part(StrEnum):
    """One part of a draft, in the order they are worked on."""

    INPUT = "input"
    """Its files, read with MediaInfo."""
    MATCH = "match"
    EPISODES = "episodes"
    """Which episode each file is. Nothing to do for a movie."""
    NAMES = "names"
    TRACKERS = "trackers"
    """Where it goes, and what is there already."""
    NOTES = "notes"
    """Release notes and the values the NFO templates ask for."""
    SCREENSHOTS = "screenshots"
    REVIEW = "review"
    """Each tracker's title and NFO, as they will be uploaded."""


class PartState(StrEnum):
    STALE = "stale"
    """To be worked out, once the parts it needs are ready."""
    WORKING = "working"
    NEEDS_INPUT = "needs_input"
    READY = "ready"
    ERROR = "error"


_NEEDS: Mapping[Part, tuple[Part, ...]] = {
    Part.INPUT: (),
    Part.MATCH: (Part.INPUT,),
    Part.EPISODES: (Part.MATCH,),
    Part.NAMES: (Part.EPISODES,),
    Part.TRACKERS: (Part.NAMES,),
    Part.NOTES: (Part.TRACKERS,),
    # they show the files as they are, whatever the release turns out to be
    Part.SCREENSHOTS: (Part.INPUT,),
    Part.REVIEW: (Part.NOTES, Part.SCREENSHOTS),
}

_FIELD_PARTS: Mapping[str, Part | None] = {
    "playlist": Part.INPUT,
    "comparison_source": Part.INPUT,
    "comparison_script": Part.SCREENSHOTS,
    "plugin_options": Part.INPUT,
    "tmdb_id": Part.MATCH,
    "imdb_id": Part.MATCH,
    "tvdb_id": Part.MATCH,
    "mal_id": Part.MATCH,
    "alt_title": Part.MATCH,
    "year": Part.MATCH,
    "season": Part.EPISODES,
    "episode": Part.EPISODES,
    "episode_order": Part.EPISODES,
    "episode_format": Part.EPISODES,
    "title_match": Part.EPISODES,
    "episode_map": Part.EPISODES,
    "episode_claims": Part.NAMES,
    "rename": Part.NAMES,
    "filename_token": Part.NAMES,
    "token_overrides": Part.NAMES,
    "rename_choices": Part.NAMES,
    "trackers": Part.TRACKERS,
    "skip_dupe_check": Part.TRACKERS,
    "release_notes": Part.NOTES,
    "encode_logs": Part.NOTES,
    "prompt_tokens": Part.NOTES,
    "tracker_templates": Part.NOTES,
    "screenshot_count": Part.SCREENSHOTS,
    "screenshot_dir": Part.SCREENSHOTS,
    "screenshot_urls": Part.SCREENSHOTS,
    "own_comparison": Part.SCREENSHOTS,
    "crop": Part.SCREENSHOTS,
    "re_sync": Part.SCREENSHOTS,
    "no_screenshots": Part.SCREENSHOTS,
    "picks": Part.SCREENSHOTS,
    "image_host": Part.REVIEW,
    "tracker_hosts": Part.REVIEW,
    "save_path": Part.REVIEW,
    "no_inject": None,
    "tracker_requests": None,
    "tracker_uploads": None,
    "tracker_options": None,
}
"""The request's fields a draft can change, and the part each belongs to. None
is for a field only the upload reads."""

_ARCHIVE_PARTS = (Part.TRACKERS, Part.NOTES, Part.REVIEW)
"""The parts of a release that is out already which are worked out again to send
it to more trackers. The others are as they were uploaded."""

_KEEPS_ANSWERS = {"picks", "alt_title", "year"}
"""Fields whose change leaves their own part's answers standing."""

_REMAKES_SCREENSHOTS = {"comparison_script", "crop"}
"""Fields that make other images of the same frames, which the ones made
before would otherwise be taken for."""

_OVERRIDE_KEYS = ("override_tokens", "edition_override", "frame_size_override")


class DraftError(RuntimeError):
    """The draft cannot do that now; the message says why."""


@dataclass(slots=True)
class _Record:
    state: PartState = PartState.STALE
    problem: str = ""
    question: Decision | None = None
    details: dict[str, Any] = field(default_factory=dict)
    """What the page shows of it, as JSON. Kept while it is stale."""
    seq: int = 0
    """The draft's `seq` when this last changed."""
    version: int = 0
    """Raised each time it goes stale, so work begun before is not kept."""

    def to_dict(self) -> dict[str, Any]:
        return {
            "state": str(self.state),
            "problem": self.problem,
            "question": self.question.to_dict() if self.question else None,
            "details": self.details,
        }

    @classmethod
    def from_dict(cls, document: Mapping[str, Any]) -> _Record:
        state = PartState(document.get("state", PartState.STALE))
        question = document.get("question")
        return cls(
            # what was being worked on when the server stopped starts over
            state=PartState.STALE if state is PartState.WORKING else state,
            problem=str(document.get("problem") or ""),
            question=Decision.from_dict(question) if question else None,
            details=dict(document.get("details") or {}),
        )


class _Sink:
    def __init__(self, draft: ReleaseDraft) -> None:
        self._draft = draft

    def emit(self, event: Event, /) -> None:
        self._draft._emit(event)


class _Policy:
    """Answers from what the page gave; anything else becomes its part's
    question."""

    def __init__(self, draft: ReleaseDraft, part: Part) -> None:
        self._draft = draft
        self._part = part

    def resolve(self, decision: Decision, /) -> Resolution:
        return self.given(decision) or Pending(decision)

    def given(self, decision: Decision, /) -> Answered | None:
        draft = self._draft
        with draft.lock:
            draft._asked[decision.id] = (self._part, decision)
            for answers in (draft._secrets, draft.answers):
                if decision.id in answers:
                    return Answered(answers[decision.id])
        return None


def _content(file: Path) -> str:
    with file.open("rb") as opened:
        return hashlib.file_digest(opened, "sha256").hexdigest()


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _plan_to_dict(plan: RenamePlan | None) -> dict[str, Any] | None:
    if plan is None:
        return None
    return {
        "files": [[str(old), str(new)] for old, new in plan.file_targets.items()],
        "folders": [
            [str(old), str(new)] for old, new in plan.directory_targets.items()
        ],
        "input": str(plan.input_path) if plan.input_path else None,
        "link_folder": str(plan.link_folder) if plan.link_folder else None,
    }


def _plan_from_dict(document: Mapping[str, Any] | None) -> RenamePlan | None:
    if not document:
        return None
    return RenamePlan(
        {Path(old): Path(new) for old, new in document["files"]},
        {Path(old): Path(new) for old, new in document["folders"]},
        Path(document["input"]) if document["input"] else None,
        Path(document["link_folder"]) if document.get("link_folder") else None,
    )


def _reversed(plan: RenamePlan) -> RenamePlan:
    """The rename that takes `plan` back."""
    return RenamePlan.build(
        {new: old for old, new in plan.file_targets.items()},
        plan.final_path(plan.input_path) if plan.input_path else None,
        {new: old for old, new in plan.directory_targets.items()},
    )


def _carried_out(plan: RenamePlan) -> bool:
    """Whether everything `plan` renames has its new name."""
    moves = {**plan.directory_targets, **plan.file_targets}
    return bool(moves) and all(
        new.exists() and not old.exists() for old, new in moves.items()
    )


def _made_at(choice: ScreenshotChoice | None) -> int:
    """When the screenshots were made, so a page asks again for a new image
    with an old one's name."""
    if choice is None:
        return 0
    # the picked ones have been moved out from among the candidates
    images = [
        image
        for folder in (COMPARISON_DIR_NAME, SELECTED_DIR_NAME)
        for image in (choice.output_directory / folder).glob("*.png")
    ]
    return max((image.stat().st_mtime_ns // 1_000_000 for image in images), default=0)


def _drop_release_data(shared: dict[str, Any], keep: Iterable[str]) -> None:
    """Take the titles and NFOs made before out of a saved context, so new ones
    are made, but for the trackers in `keep`."""
    for key in ("tracker_release_data", "template_fingerprints"):
        if isinstance(saved := shared.get(key), dict):
            shared[key] = {name: saved[name] for name in saved if name in keep}


def cut_off_trackers(job: SavedJob) -> list[str]:
    """The trackers a job was being sent to when NfoForge closed, by name.
    Empty for one that is not in the middle of a draft's upload."""
    if job.state is not JobState.RUNNING or not job.draft:
        return []
    return [str(name) for name in job.draft.get("sending") or ()]


def _tracker(name: str) -> TrackerSelection:
    try:
        return TrackerSelection[name]
    except KeyError:
        raise ValueError(f"Not a tracker: {name!r}") from None


def drafted(request: ReleaseRequest) -> ReleaseRequest:
    """`request` as a draft holds it: what a run would ask about is shown on
    the page instead, and it is always reviewed."""
    return replace(
        request,
        path=request.path.expanduser(),
        mode=AutomationMode.INTERACTIVE,
        review=True,
        review_screenshots=False,
        dry_run=False,
    )


def _changed(request: ReleaseRequest, changes: Mapping[str, Any]) -> ReleaseRequest:
    """`request` with `changes`, given as JSON. None puts a field back to what
    it is when nobody says."""
    document = request.to_dict()
    for item in fields(ReleaseRequest):
        if item.name not in changes:
            continue
        value = changes[item.name]
        if value is None:
            value = (
                item.default_factory()
                if item.default_factory is not MISSING
                else item.default
            )
        document[item.name] = value
    changed = ReleaseRequest.from_dict(document)
    if changed.screenshot_count is not None and changed.screenshot_count < 1:
        raise ValueError("The screenshot count must be at least 1")
    if changed.crop and (len(changed.crop) != 4 or min(changed.crop) < 0):
        raise ValueError("A crop is four numbers from 0: top, bottom, left, right")
    with_choices(RenameChoices(), changed.rename_choices)
    if (
        changed.episode_format
        and changed.episode_format not in EpisodeFormat.__members__
    ):
        raise ValueError(f"Not an episode format: {changed.episode_format!r}")
    if changed.title_match is not None and not 0 <= changed.title_match <= 100:
        raise ValueError("How alike titles have to be is a percentage")
    changed = replace(
        changed,
        mal_id=mal_number(changed.mal_id) if changed.mal_id else None,
        episode_map=checked_episode_map(changed.episode_map),
        episode_claims=checked_episode_claims(changed.episode_claims),
    )
    for name in (
        *changed.tracker_hosts,
        *changed.tracker_templates,
        *changed.tracker_uploads,
    ):
        _tracker(name)
    changed.requests()
    return changed


class ReleaseDraft:
    def __init__(self, workflow: Workflow, job: SavedJob, path: Path) -> None:
        """Use `create` or `open`."""
        self.lock = threading.Condition(threading.RLock())
        self.path = path
        self.seq = time.time_ns() // 1_000_000
        """Raised with each change. It starts at the time in milliseconds, so a
        page that followed this draft before a restart is behind, not ahead."""
        self.events: list[dict[str, Any]] = []
        self.progress: dict[str, Any] | None = None
        self.uploading = False
        self.archive = job.archived
        """It is out already, and being sent to more trackers."""
        self.closed = False
        """Uploaded or deleted: nothing can change it any more."""
        self.save_error = ""
        self._workflow = workflow
        self._job = job
        self._context: ProcessingContext | None = None
        self._dupes: DupeCheckResult | None = None
        self.claim_query: ClaimQuery | None = None
        """What the Enc0re sites are asked about it, once it is known."""
        self._review: Decision | None = None
        self._made: dict[str, str] = {}
        """Each reviewed tracker's NFO as it was made, before any edit."""
        self._secrets: dict[str, Any] = {}
        """Answers with a password in them: used, never written down."""
        self._fresh_screenshots = False
        """Make them again, though they were made already."""
        self.run_id = ""
        """The run that uploads it, or did last."""
        self._sending: list[str] = []
        """The trackers its upload goes to, on disk only while it runs."""
        self._plan: RenamePlan | None = None
        """The rename the review was made with."""
        self._online: dict[str, dict[Any, ImageUploadData]] = {}
        """The screenshots uploaded so far: by content, then by host."""
        self._shown: dict[str, Any] | None = None
        with self.lock:
            self._read(job)

    # -- opening and saving ------------------------------------------------
    @classmethod
    def create(cls, workflow: Workflow, request: ReleaseRequest) -> ReleaseDraft:
        """Start a draft of `request`, saved before any of it is worked out."""
        by_itself = not request.review
        request = drafted(request)
        if not request.path.exists():
            raise ValueError(f"There is nothing at {request.path}")
        job = build_job(
            name=request.path.stem if request.path.is_file() else request.path.name,
            summary=JobSummary(
                input_name=request.path.name, input_path=str(request.path)
            ),
            context={},
            config_profile=workflow.config.program.current_config,
        )
        job.state = JobState.DRAFT
        job.request = request.to_dict()
        job.draft = {"by_itself": by_itself}
        path = save_job(job, workflow.config.settings.general.working_dir)
        return cls(workflow, job, path)

    @classmethod
    def extend(cls, workflow: Workflow, path: Path) -> ReleaseDraft:
        """Open the uploaded release at `path` to send it to more trackers.

        It is worked on in place, so there is one job for it throughout, and
        the archive it was is kept beside it until then (`delete` goes back).
        """
        job = load_job(path)
        if job.archived and job.state is JobState.DRAFT:
            return cls.open(workflow, path)
        if not job.archived:
            raise DraftError("This release has not been uploaded anywhere yet")
        profile = workflow.config.program.current_config
        if job.config_profile and job.config_profile != profile:
            raise DraftError(
                f"It was uploaded with the profile {job.config_profile!r}; open it there"
            )
        if job.state is JobState.RUNNING and job.draft:
            # the server stopped while it was being sent to these
            hold_uncertain(job, job.draft.get("sending") or ())
            job.state, job.draft = JobState.COMPLETE, None
            write_job_document(job, path)
        context = create_processing_context(
            workflow.config.settings, workflow.config.plugin_manager
        )
        if not attach_archived_base(job, path, context):
            raise DraftError(NO_BASE_TORRENT)

        shared = dict(job.context.get("shared_data") or {})
        settled = {*job.uploaded_trackers, *job.uncertain_trackers}
        left = [
            name
            for name in shared.get("selected_trackers") or ()
            if name not in settled and name in TrackerSelection.__members__
        ]
        # none when it was uploaded from the old desktop app
        given = {"path": job.name, **(job.request or {})}
        if job.summary.input_path:  # its upload can have renamed it
            given["path"] = job.summary.input_path
        request = ReleaseRequest.from_dict(given)
        request = replace(
            request,
            trackers=tuple(left),
            tracker_uploads={},  # it is opened again to be sent
            nfo_edits={
                name: text for name, text in request.nfo_edits.items() if name in left
            },
        )
        keep_archive(path)
        job.state = JobState.DRAFT
        job.request = drafted(request).to_dict()
        job.pending_decision = job.error = None
        job.decision_answers = {}
        _drop_release_data(shared, keep=job.uncertain_trackers)
        job.context = {**job.context, "shared_data": shared}
        overrides = (job.context.get("torrent_client_options") or {}).get(
            "save_path_overrides"
        ) or {}
        images = bool(shared.get("loaded_images") or shared.get("url_data"))
        details = {Part.SCREENSHOTS: {"enabled": images}}
        job.draft = {
            "parts": {
                str(part): _Record(
                    PartState.READY, details=details.get(part, {})
                ).to_dict()
                for part in Part
                if part not in _ARCHIVE_PARTS
            },
            "baseline": {
                "release_notes": shared.get("release_notes"),
                "encode_logs": shared.get("encode_logs"),
                "save_path": overrides.get(TorrentClientSelection.QBITTORRENT.name),
            },
        }
        write_job_document(job, path)
        return cls(workflow, job, path)

    @classmethod
    def open(cls, workflow: Workflow, path: Path) -> ReleaseDraft:
        """Carry on the draft saved at `path`."""
        job = load_job(path)
        if job.state is not JobState.DRAFT or not job.request:
            raise DraftError("This release is not a draft")
        return cls(workflow, job, path)

    @classmethod
    def reopen(
        cls, workflow: Workflow, path: Path, there: Collection[str]
    ) -> ReleaseDraft:
        """Make a draft again of one whose upload was cut off by NfoForge
        closing. `there` are the trackers, of those it was being sent to, that
        have it: the draft leaves them out. Nobody else can tell, so a person
        has to have looked. It is worked out, checked for dupes and reviewed
        again, and never goes out by itself."""
        job = load_job(path)
        sent = cut_off_trackers(job)
        if job.archived or not sent or not job.request:
            raise DraftError("This release was not cut off while it was uploading")
        if job.config_profile and (
            job.config_profile != workflow.config.program.current_config
        ):
            raise DraftError(
                f"It was started with the profile {job.config_profile!r}; open it there"
            )
        unknown = sorted(set(there) - set(sent))
        if unknown:
            raise ValueError(f"It was not being sent to {', '.join(unknown)}")
        left = [name for name in sent if name not in there]
        if not left:
            raise DraftError(
                "It is on every tracker it was going to, so there is nothing left to do"
            )
        draft = cls(workflow, job, path)
        with draft.lock:
            edits = draft.request.nfo_edits
            draft.request = replace(
                draft.request,
                trackers=tuple(left),
                nfo_edits={name: edits[name] for name in left if name in edits},
            )
            # from here it is an upload that failed
            draft.uploading = True
            draft.after_upload(
                "NfoForge was closed while this was uploading. Check it again."
            )
            if draft.closed:
                raise DraftError(draft.save_error or "This release cannot be reopened")
            draft._invalidate(Part.INPUT, drop_answers=False)
            draft._write()
        return draft

    def _read(self, job: SavedJob) -> None:
        saved = job.draft or {}
        self.request = ReleaseRequest.from_dict(job.request or {})
        self.answers: dict[str, Any] = dict(job.decision_answers)
        parts = saved.get("parts") or {}
        self._parts = {
            part: _Record.from_dict(parts.get(str(part)) or {}) for part in Part
        }
        self._asked: dict[str, tuple[Part, Decision]] = {
            key: (Part(item["part"]), Decision.from_dict(item["decision"]))
            for key, item in (saved.get("asked") or {}).items()
        }
        self._baseline: dict[str, Any] = dict(saved.get("baseline") or {})
        self._edited_from: dict[str, str] = dict(saved.get("edited_from") or {})
        self._renamed: RenamePlan | None = _plan_from_dict(saved.get("renamed"))
        """What a failed upload renamed, until it is undone."""
        self._fresh_screenshots = bool(saved.get("fresh_screenshots"))
        self.by_itself = bool(saved.get("by_itself"))
        """Its review is turned off: it is approved once it is ready, unless a
        person changes something first."""
        self._approval: dict[str, Any] | None = saved.get("approval")
        """The trackers it was approved for, when, and what was reviewed."""
        folder = saved.get("screenshots")
        self._screenshots: Path | None = Path(folder) if folder else None
        self._logged_progress = ""
        for record in self._parts.values():
            record.seq = self.seq
        if not job.context:
            self._invalidate(Part.INPUT, drop_answers=False)
        elif self._parts[Part.TRACKERS].state is PartState.READY:
            self._invalidate(Part.TRACKERS, drop_answers=False)

    def _write(self) -> None:
        """Save the draft as it stands. The lock is held."""
        if self.closed:
            return
        job = self._job
        job.request = self.request.to_dict()
        job.decision_answers = dict(self.answers)
        job.stage = str(Stage.PROCESS)
        job.draft = {
            "parts": {str(part): item.to_dict() for part, item in self._parts.items()},
            "asked": {
                key: {"part": str(part), "decision": decision.to_dict()}
                for key, (part, decision) in self._asked.items()
            },
            "baseline": self._baseline,
            "edited_from": self._edited_from,
            "renamed": _plan_to_dict(self._renamed),
            "screenshots": str(self._screenshots) if self._screenshots else None,
            "fresh_screenshots": self._fresh_screenshots,
            "approval": self._approval,
            "by_itself": self.by_itself,
            "sending": self._sending,
        }
        try:
            write_job_document(job, self.path)
            self.save_error = ""
        except _SAVE_ERRORS as error:
            self.save_error = f"The draft could not be saved: {error}"

    def _capture(self, context: ProcessingContext) -> None:
        """Put `context` in the job. Slow, so the lock is not held for it."""
        job = self._job
        if job.context:
            document = rebuild_job_document(job, self.path, context)
        else:
            document = build_job_document(context, self.path)
        with self.lock:
            job.context = document
            if self.archive:
                uploaded = job.summary.uploaded_trackers
                uncertain = job.summary.uncertain_trackers
                job.summary = job_summary(context)
                job.summary.uploaded_trackers = uploaded
                job.summary.uncertain_trackers = uncertain
                return
            job.name = default_job_name(context)
            job.summary = job_summary(context)

    # -- changing it -------------------------------------------------------
    def _touch(self) -> None:
        """Something changed. The lock is held."""
        self.seq += 1
        self.lock.notify_all()

    def _edited(self, by_itself: bool = False) -> None:
        """Save a change made by a person. The lock is held."""
        self._approval = None
        self.by_itself = by_itself
        self._write()

    def _editable(self) -> None:
        if self.closed:
            raise DraftError("This draft was uploaded or deleted")
        if self.uploading:
            raise DraftError("This draft is being uploaded")

    def _changeable(self, part: Part | None) -> None:
        if self.archive and part is not None and part not in _ARCHIVE_PARTS:
            raise DraftError("This release is uploaded already, so that is settled")

    def _invalidate(self, part: Part, *, drop_answers: bool = True) -> None:
        """Make `part` and all that depends on it stale. The lock is held."""
        stale = {part}
        for later in Part:  # in an order where needs come first
            if any(need in stale for need in _NEEDS[later]):
                stale.add(later)
        self._touch()
        for item in stale:
            record = self._parts[item]
            record.state = PartState.STALE
            record.problem = ""
            record.question = None
            record.version += 1
            record.seq = self.seq
        for key, (asked, _decision) in list(self._asked.items()):
            # an answer about what has changed is not an answer any more
            if asked in stale and (asked is not part or drop_answers):
                self.answers.pop(key, None)
                self._secrets.pop(key, None)
                del self._asked[key]

    def change(
        self,
        changes: Mapping[str, Any] | None = None,
        answers: Mapping[str, Any] | None = None,
    ) -> None:
        """Change fields of the request, and answer questions.

        All of it or, if anything does not fit, none: ValueError for a field,
        AnswerError for an answer.
        """
        changes, answers = dict(changes or {}), dict(answers or {})
        for name in changes:
            if name not in _FIELD_PARTS:
                raise ValueError(f"A draft cannot change {name!r}")
            self._changeable(_FIELD_PARTS[name])
        with self.lock:
            self._editable()
            try:
                request = _changed(self.request, changes)
            except TypeError as error:
                raise ValueError(str(error)) from error
            if "tracker_options" in changes:
                with_options(self.config.settings.trackers, request.tracker_options)
            checked: dict[str, tuple[Part, Decision, Any]] = {}
            for key, value in answers.items():
                if key not in self._asked:
                    raise AnswerError(f"The draft has no question {key!r}")
                part, decision = self._asked[key]
                checked[key] = (part, decision, check_answer(decision, value))

            changed = [
                name
                for name in changes
                if getattr(request, name) != getattr(self.request, name)
            ]
            self.request = request
            if any(
                _FIELD_PARTS[name] is Part.MATCH and name not in ("alt_title", "year")
                for name in changed
            ) or any(
                part is Part.MATCH and self.answers.get(key) != value
                for key, (part, _decision, value) in checked.items()
            ):
                # they were about another title and its episodes
                self.request = replace(
                    self.request,
                    alt_title=request.alt_title if "alt_title" in changes else None,
                    year=request.year if "year" in changes else None,
                    episode_order=request.episode_order
                    if "episode_order" in changes
                    else None,
                    episode_map=request.episode_map if "episode_map" in changes else {},
                )
            for name in changed:
                part = _FIELD_PARTS[name]
                if (
                    name == "tracker_templates"
                    and self._parts[Part.TRACKERS].state is PartState.ERROR
                ):
                    # it may be what the problem is: a tracker without one
                    part = Part.TRACKERS
                if (
                    name == "no_inject"
                    and self._parts[Part.REVIEW].state is PartState.ERROR
                ):
                    # it may be about a save location that is not needed now
                    part = Part.REVIEW
                if name in _REMAKES_SCREENSHOTS:
                    self._fresh_screenshots = True
                if part is not None:
                    self._invalidate(part, drop_answers=name not in _KEEPS_ANSWERS)
            for key, (part, decision, value) in checked.items():
                self._invalidate(part, drop_answers=False)
                if decision.kind is DecisionKind.PROMPT_TOKENS:
                    # what was typed for a template still holds when something
                    # earlier changes, and does not answer for a new token
                    given = {
                        **dict.fromkeys(decision.context.get("tokens") or (), ""),
                        **{token: str(text) for token, text in value.items()},
                    }
                    self.request = _changed(
                        self.request,
                        {"prompt_tokens": {**self.request.prompt_tokens, **given}},
                    )
                    continue
                if decision.kind is DecisionKind.EPISODE_MAPPING:
                    # kept with what is typed in the table, to change there
                    given = {
                        file: {
                            **self.request.episode_map.get(file, {}),
                            "season": numbers["season"],
                            "episodes": [numbers["episode"]],
                        }
                        for file, numbers in value.items()
                    }
                    self.request = _changed(
                        self.request,
                        {"episode_map": {**self.request.episode_map, **given}},
                    )
                    continue
                kept = self._secrets if secret_fields(decision) else self.answers
                kept[key] = value
                for other in decision.context.get("reopens") or ():
                    if other not in checked:
                        self.answers.pop(other, None)
                self._asked[key] = (part, decision)
            self._touch()
            by_itself = self.by_itself and not changes  # an answer only helps it on
            self._edited(by_itself)

    def edit_nfo(self, tracker: str, text: str | None) -> None:
        """Change the NFO `tracker` is sent, or with None go back to the made
        one. Everything else in the review stands."""
        name = _tracker(tracker).name
        with self.lock:
            self._editable()
            review = self._parts[Part.REVIEW]
            if self._review is None or review.state is not PartState.READY:
                raise DraftError("The review is not ready")
            if name not in self._made:
                raise ValueError(f"{name} is not one of the trackers reviewed")
            edits = dict(self.request.nfo_edits)
            made = self._made[name]
            text = text.replace("\r\n", "\n") if text is not None else None
            if text is None or text == made.replace("\r\n", "\n"):
                edits.pop(name, None)
                self._edited_from.pop(name, None)
            else:
                edits[name] = text
                self._edited_from[name] = _digest(made)
            self.request = replace(self.request, nfo_edits=edits)
            self._show_edits()
            self._touch()
            review.seq = self.seq
            self._edited()

    def redo(self, part: Part) -> None:
        """Work `part` out again: after a problem outside it was fixed, for
        new screenshots, or for what TMDB, TVDB and AniList say now."""
        with self.lock:
            self._editable()
            self._changeable(part)
            if part is Part.SCREENSHOTS:
                self._fresh_screenshots = True
                # the numbers were of the old ones
                self.request = replace(self.request, picks=())
            drop_answers = True
            if part is Part.MATCH:
                LOOKUPS.clear()
                # which title it is still holds, unless that was the problem
                drop_answers = self._parts[part].state is PartState.ERROR
            self._invalidate(part, drop_answers=drop_answers)
            self._edited()

    def rebase(self, workflow: Workflow) -> None:
        """Go on with a changed profile. The files need no second reading."""
        with self.lock:
            before, after = self._workflow.config, workflow.config
            if before is after or self.uploading:
                return
            self._workflow = workflow
            # what is kept for reuse, which no draft reads
            same = replace(
                before.settings,
                release_notes=after.settings.release_notes,
                presets=after.settings.presets,
                trackers=_ticked_as(before.settings.trackers, after.settings.trackers),
            )
            if after.settings == same:
                return
            hosts = after.settings.trackers.last_used_image_host
            if after.settings == replace(
                same, trackers=replace(same.trackers, last_used_image_host=hosts)
            ):
                # another release was uploaded: only where screenshots go
                self._invalidate(Part.REVIEW, drop_answers=False)
                self._write()
                return
            remade = (Part.MATCH, Part.SCREENSHOTS)
            for part in (Part.TRACKERS,) if self.archive else remade:
                self._invalidate(part, drop_answers=False)
            self._write()

    def delete(self) -> None:
        """Delete the draft. The release's own files are not touched, and one
        that was uploaded already is what it was again."""
        with self.lock:
            self._editable()
            self.closed = True
            self._touch()
            if self.archive:
                restore_archive(self.path)
            else:
                delete_job(self.path)

    # -- working it out ----------------------------------------------------
    def _next(self) -> Part | None:
        """The next part that can be worked out. The lock is held."""
        if self.closed or self.uploading:
            return None
        for part, record in self._parts.items():
            if record.state is not PartState.STALE:
                continue
            if any(
                self._parts[need].state is not PartState.READY for need in _NEEDS[part]
            ):
                continue
            if part is Part.SCREENSHOTS and self._nowhere_to_go():
                continue
            return part
        return None

    def _nowhere_to_go(self) -> bool:
        """Whether every tracker may have this release already or bans its
        group, and nobody said to go on: it is being asked, or the answer was
        no. The lock is held."""
        trackers, asked = self._parts[Part.TRACKERS], str(DecisionKind.DUPES_FOUND)
        if trackers.question is not None:
            return trackers.question.id == asked
        return (
            trackers.state is not PartState.READY and self.answers.get(asked) is False
        )

    @property
    def has_work(self) -> bool:
        with self.lock:
            return self._next() is not None

    def park(self) -> None:
        """Let go of the processing context; it is read back from the job.
        Only for whoever calls `work`: another release's context, and its
        cached MediaInfo, must not be mixed with this one's."""
        self._context = None

    def work(self) -> bool:
        """Work out one part. Returns whether there was one to do."""
        with self.lock:
            part = self._next()
            if part is None:
                return False
            record = self._parts[part]
            version, request = record.version, self.request
            fresh = part is Part.SCREENSHOTS and self._fresh_screenshots
            if fresh:
                # from here on it means asked for again, while these are made
                self._fresh_screenshots = False
            record.state = PartState.WORKING
            self._touch()
            record.seq = self.seq
        self._shown = None
        self._logged_progress = ""
        started = time.monotonic()
        LOG.info(LOG.LOG_SOURCE.BE, f"{self._job.name}: {part} started")

        state, problem, question = PartState.READY, "", None
        try:
            context = self._context_for(part)
            details = _WORK[part](self, self._run(part, context, request, fresh))
            self._emit(ProgressEvent(str(_STAGES[part]), "Saving the draft"))
            self._capture(context)
        except DecisionStop as stop:
            state, question, details = (
                PartState.NEEDS_INPUT,
                stop.decision,
                self._shown,
            )
            if isinstance(stop.resolution, Refused):
                problem = stop.resolution.reason
                with self.lock:  # an answer that does not fit; ask again
                    self.answers.pop(stop.decision.id, None)
                    self._secrets.pop(stop.decision.id, None)
        except WorkflowError as error:
            state, problem, details = PartState.ERROR, str(error), self._shown
        except _SAVE_ERRORS as error:
            self._emit(LogLine(scrub_secrets(traceback.format_exc()), LogLevel.DEBUG))
            state, problem, details = PartState.ERROR, str(error), self._shown
        except Exception as error:
            self._emit(LogLine(scrub_secrets(traceback.format_exc()), LogLevel.DEBUG))
            state, problem = PartState.ERROR, plain_error(error)
            details = self._shown

        if part is Part.INPUT and state is not PartState.READY:
            self._context = None  # half read; it starts over
        self._log_outcome(part, time.monotonic() - started, state, problem, question)
        with self.lock:
            self.progress = None
            if state is PartState.ERROR and fresh:
                self._fresh_screenshots = True  # none were made
            if self.closed:
                # deleted meanwhile, and this may have written to it since
                if not self.archive:
                    shutil.rmtree(self.path, ignore_errors=True)
                return True
            self._touch()
            record.seq = self.seq
            if record.version != version:
                record.state = PartState.STALE  # changed meanwhile: do it again
            else:
                record.state = state
                record.problem = scrub_secrets(problem)
                record.question = question
                if details is not None:
                    record.details = details
            self._check_approval()
            self._write()
        return True

    def _log_outcome(
        self,
        part: Part,
        seconds: float,
        state: PartState,
        problem: str,
        question: Decision | None,
    ) -> None:
        """Say in the log how a part ended, and how long it took."""
        said = f"{self._job.name}: {part}"
        if state is PartState.ERROR:
            LOG.error(
                LOG.LOG_SOURCE.BE, f"{said} failed after {seconds:.1f} s: {problem}"
            )
        elif question is not None:
            LOG.info(
                LOG.LOG_SOURCE.BE,
                f"{said} waits for an answer after {seconds:.1f} s: {question.prompt}",
            )
        else:
            LOG.info(LOG.LOG_SOURCE.BE, f"{said} done in {seconds:.1f} s")

    def _remember_uploads(self, context: ProcessingContext) -> None:
        """Keep where the screenshots of `context` are online by what is in
        them, since their positions, and the context itself, can go."""
        shared = context.shared_data
        if not shared.uploaded_images_by_host:
            return
        for index, image in enumerate(sorted(shared.loaded_images or ())):
            if not image.is_file():
                continue
            hosts = self._online.setdefault(_content(image), {})
            for host, images in shared.uploaded_images_by_host.items():
                if index in images:
                    hosts[host] = images[index]

    def _recall_uploads(self, context: ProcessingContext) -> None:
        """File what `_remember_uploads` kept under the positions of now, so
        only a picture that is not online yet is uploaded."""
        shared = context.shared_data
        if not self._online:
            return
        # in the order they are uploaded in
        for index, image in enumerate(sorted(shared.loaded_images or ())):
            if image.is_file():
                for host, sent in self._online.get(_content(image), {}).items():
                    shared.uploaded_images_by_host.setdefault(host, {})[index] = sent

    def _context_for(self, part: Part) -> ProcessingContext:
        if part is Part.INPUT:
            try:
                before = self._context
                saved = self._job.context.get("shared_data") or {}
                if before is None and saved.get("uploaded_images_by_host"):
                    before = self._new_context()
                    context_from_dict(
                        self._job.context,
                        before,
                        lambda name: read_job_asset(self.path, name),
                    )
                if before is not None:
                    self._remember_uploads(before)
            except Exception as error:
                # they are only uploaded again then
                LOG.warning(
                    LOG.LOG_SOURCE.BE,
                    f"The uploaded screenshots could not be kept: {error}",
                )
            clear_restored_mediainfo()
            self._context = self._new_context()
            with self.lock:
                self._job.context = {}
            shutil.rmtree(self.path / JOB_MEDIAINFO_DIR_NAME, ignore_errors=True)
            return self._context
        if self._context is None:
            clear_restored_mediainfo()
            context = self._new_context()
            context_from_dict(
                self._job.context,
                context,
                lambda name: read_job_asset(self.path, name),
            )
            if self.archive and not load_archived(self._job, self.path, context):
                raise WorkflowError(NO_BASE_TORRENT)
            self._context = context
        return self._context

    def _new_context(self) -> ProcessingContext:
        config = self._workflow.config
        return create_processing_context(config.settings, config.plugin_manager)

    def _run(
        self,
        part: Part,
        context: ProcessingContext,
        request: ReleaseRequest,
        fresh_screenshots: bool = False,
    ) -> Run:
        workflow = self._workflow
        workflow.process_backend.nfo_templates = request.templates()
        return Run(
            config=workflow.config,
            request=request,
            context=context,
            policy=_Policy(self, part),
            sink=_Sink(self),
            process_backend=workflow.process_backend,
            search_backend=workflow.search_backend,
            images_backend=workflow.images_backend,
            stage=_STAGES[part],
            draft=True,
            fresh_screenshots=fresh_screenshots,
        )

    def _log_event(self, event: Event) -> None:
        if isinstance(event, LogLine):
            LoggingSink().emit(event)
        elif isinstance(event, ProgressEvent):
            # each step once, not every count of it
            step = re.sub(r"\d+", "", event.message)
            if step != self._logged_progress:
                self._logged_progress = step
                LOG.debug(LOG.LOG_SOURCE.BE, event.message)

    def _emit(self, event: Event) -> None:
        self._log_event(event)
        with self.lock:
            if isinstance(event, ProgressEvent):
                self.progress = event.to_dict()
            elif isinstance(event, LogLine) and event.level is not LogLevel.DEBUG:
                self.seq += 1
                self.events.append({"seq": self.seq, **event.to_dict()})
                del self.events[:-_KEPT_EVENTS]
            else:
                return
            self.lock.notify_all()

    # -- uploading it ------------------------------------------------------
    @property
    def ready(self) -> bool:
        with self.lock:
            return (
                not self.closed
                and not self.uploading
                and not self.save_error
                and self._review is not None
                and all(
                    record.state is PartState.READY for record in self._parts.values()
                )
            )

    def approve(self, trackers: list[str] | None = None) -> None:
        """Say it may be uploaded as it is now reviewed, for `trackers` or,
        with None, all that have no possible duplicate. Any change takes it
        back, and so does anything else that makes the review another one."""
        with self.lock:
            self._editable()
            overview, review = self._overview(trackers)
            self._approval = {
                "trackers": overview["trackers"],
                "at": datetime.now(UTC).isoformat(),
                "of": self._reviewed(review),
            }
            self._job.error = None
            self._touch()
            self._write()
            if self.save_error:
                self._approval = None
                raise DraftError(self.save_error)

    def approve_itself(self) -> bool:
        """Approve a draft whose review is turned off, once it is ready. One
        that may be a duplicate anywhere is left for a person."""
        with self.lock:
            if not self.by_itself or not self.ready or self._review is None:
                return False
            self.by_itself = False
            if any(item["problem"] for item in self._review.context["trackers"]):
                self._touch()
                self._write()
                return False
            try:
                self.approve()
            except DraftError as error:
                LOG.warning(LOG.LOG_SOURCE.BE, f"Not uploaded by itself: {error}")
                return False
            return True

    @property
    def goes_by_itself(self) -> bool:
        """Whether nobody has to look at it: its review is turned off, and no
        tracker may have it already."""
        with self.lock:
            return (
                self.by_itself
                and self._review is not None
                and not any(
                    item["problem"] for item in self._review.context["trackers"]
                )
            )

    def waits_for(self) -> str:
        """The questions and problems that hold it up, as text."""
        with self.lock:
            found = [
                record.question.prompt if record.question else record.problem
                for record in self._parts.values()
                if record.state in (PartState.NEEDS_INPUT, PartState.ERROR)
            ]
        return "\n".join(text for text in found if text)

    def take_back(self) -> None:
        """Undo `approve`, or have one that goes by itself wait."""
        with self.lock:
            self._editable()
            self._touch()
            self._edited()

    @property
    def approved(self) -> list[str] | None:
        """The trackers it is approved for."""
        with self.lock:
            return list(self._approval["trackers"]) if self._approval else None

    @property
    def approved_at(self) -> str | None:
        with self.lock:
            return self._approval["at"] if self._approval else None

    @property
    def problem(self) -> str | None:
        """What went wrong with it as a whole: an upload that failed, or an
        approval that no longer holds."""
        with self.lock:
            return self.save_error or self._job.error

    def _reviewed(self, review: Decision) -> str:
        """What the review shows, to tell whether another one is the same."""
        shown = {
            "request": self.request.to_dict(),
            "renames": review.context["renames"],
            "trackers": [
                [item[key] for key in ("name", "title", "problem", "image_host")]
                for item in review.context["trackers"]
            ],
            "nfos": self._made,
        }
        return _digest(json.dumps(shown, sort_keys=True, default=str))

    def _check_approval(self) -> None:
        """Take the approval back when what it was for is not what is there
        now. The lock is held."""
        if self._approval is None or self.state == "working":
            return
        review = self._review if self.ready else None
        if review is None or self._reviewed(review) != self._approval["of"]:
            self._approval = None
            self._job.error = (
                "It was approved, but came out differently when it was checked "
                "again. Look at it and approve it again."
            )

    def _overview(self, trackers: list[str] | None) -> tuple[dict[str, Any], Decision]:
        """The review's answer, for `trackers`, and the review. The lock is
        held."""
        if not self.ready or self._review is None:
            raise DraftError(self.save_error or "The draft is not ready to upload")
        overview = check_answer(
            self._review, {"trackers": trackers} if trackers is not None else True
        )
        overview["nfos"] = {
            name: text
            for name, text in self.request.nfo_edits.items()
            if name in overview["trackers"]
        }
        return overview, self._review

    def prepare_upload(
        self, trackers: list[str] | None = None, *, attended: bool = True
    ) -> tuple[dict[str, Any], frozenset[str]]:
        """Approve the draft as reviewed, for `trackers` or, with None, all
        that have no possible duplicate. With nobody there (not `attended`)
        the upload asks nothing: what it would ask about stops it.

        Returns what `Workflow.resume` takes: the review's answer, and the
        trackers whose duplicate check was seen not to have cleared. From here
        until `after_upload` the draft cannot be changed, and its job is not a
        draft: if the server stops during the upload, it does not come back as
        one that was never sent.
        """
        with self.lock:
            self._editable()
            overview, review = self._overview(trackers)
            seen = frozenset(
                str(item["label"])
                for item in review.context["trackers"]
                if item["problem"]
            )
            self._job.state = JobState.RUNNING
            self._job.error = None
            sending = overview["trackers"]  # in doubt if the server stops
            self._sending = list(sending)
            asked = self.request
            if not attended:
                self.request = replace(asked, mode=AutomationMode.UNATTENDED)
            self._write()
            self.request, self._sending = asked, []
            if self.save_error:
                self._job.state = JobState.DRAFT
                raise DraftError(self.save_error)
            self.uploading = True
            self._touch()
            return {str(DecisionKind.OVERVIEW): overview}, seen

    def picked_hosts(
        self, trackers: Collection[str]
    ) -> dict[TrackerSelection, ImageHostRef]:
        """The image host picked here for each of `trackers` (by name). One
        sent no screenshots is left out: that is for this release alone."""
        with self.lock:
            if self._context is None:
                return {}
            hosts = self._context.shared_data.tracker_image_hosts
            return {
                tracker: chosen.img_to
                for tracker, chosen in hosts.items()
                if tracker.name in trackers
                and tracker.name in self.request.tracker_hosts
                and isinstance(chosen.img_to, ImageHostRef)
                and chosen.img_to != DISABLED_HOST
            }

    def uploading_in(self, run_id: str) -> None:
        """Say which run the upload is, for a page that did not start it."""
        with self.lock:
            self.run_id = run_id
            self._touch()

    def cancel_upload(self) -> None:
        """Take back `prepare_upload` when the upload never started."""
        with self.lock:
            self.uploading = False
            self._job.state = JobState.DRAFT
            self._touch()
            self._write()

    def after_upload(self, error: str | None = None) -> None:
        """Settle the draft once its upload ended. It is a draft again unless
        something reached, or may have reached, a tracker."""
        with self.lock:
            self.uploading = False
            self._approval = None
            self.by_itself = False
            self._touch()
            try:
                job = load_job(self.path)
            except _SAVE_ERRORS as problem:
                # without its job nothing says what was sent, so not again
                self.closed = True
                self.save_error = f"The draft's job could not be read: {problem}"
                return
            if job.draft is None or job.state is JobState.COMPLETE:
                self.closed = True
                if self.archive:
                    forget_kept_archive(self.path)
                return
            self._job = job
            job.state = JobState.DRAFT
            job.error = error or job.error
            job.pending_decision = None
            self._context = None
            if self.archive:
                _drop_release_data(
                    job.context.get("shared_data") or {}, keep=job.uncertain_trackers
                )
                self._invalidate(Part.TRACKERS, drop_answers=False)
                self._write()
                return
            moved = bool(job.context) and self._forget_upload(job.context)
            # the episodes are listed by their files' names
            part = Part.EPISODES if moved and self._is_series() else Part.NAMES
            if self._plan is not None and self._plan.link_folder is not None:
                part = Part.INPUT  # it was looked at through its links
            self._invalidate(part, drop_answers=False)
            self._write()

    def _is_series(self) -> bool:
        return bool(self._parts[Part.EPISODES].details.get("series"))

    def _relabel(self, now: list[Path], before: RenamePlan) -> None:
        """What was said of each file goes on under the name it has now, as
        `before` gives the name it had. The lock is held."""
        old = file_labels([before.final_path(path) for path in now])
        renamed = dict(zip(old.values(), file_labels(now).values(), strict=True))
        self.request = replace(
            self.request,
            episode_map={
                renamed.get(file, file): edit
                for file, edit in self.request.episode_map.items()
            },
            episode_claims={
                renamed.get(file, file): claims
                for file, claims in self.request.episode_claims.items()
            },
        )

    def _files(self) -> list[Path]:
        """The release's files, as the job has them."""
        media_input = self._job.context.get("media_input") or {}
        return [Path(path) for path in media_input.get("file_list") or ()]

    def _forget_upload(self, document: dict[str, Any]) -> bool:
        """Take what the failed upload made out of the saved context, since
        the names and NFOs it was made for can change now. Returns whether it
        had renamed the files."""
        shared = document.get("shared_data") or {}
        for name in ("tracker_release_data", "template_fingerprints"):
            if name in shared:
                shared[name] = {}
        document.pop("base_torrent", None)
        (self.path / JOB_BASE_TORRENT_NAME).unlink(missing_ok=True)
        if self._plan is not None and self._plan.link_folder is not None:
            # its files are where they were; the links are made again with
            # whatever names it has by then
            unlink_release(self._plan)
            return False
        # the upload may have got as far as renaming the files
        media_input = document.get("media_input") or {}
        moved = Path(str(media_input.get("input_path") or ""))
        if not self.request.path.exists() and moved.name and moved.exists():
            self.request = replace(self.request, path=moved)
        if self._plan is None or not _carried_out(self._plan):
            return False
        self._renamed = self._plan
        self._relabel(self._files(), _reversed(self._plan))
        return True

    def undo_rename(self) -> None:
        """Give the files the names they had before the upload that failed."""
        with self.lock:
            self._editable()
            plan = self._renamed
            if plan is None:
                raise DraftError("There is no rename to undo")
            back = _reversed(plan)
            result = RenameExecutor.execute(back)
            if not result.success:
                raise DraftError(result.message or "The files could not be renamed")
            self._renamed = None
            # an input plugin's release can be elsewhere than the path it was
            # given, and that path was not renamed
            if plan.input_path and self.request.path == plan.final_path(
                plan.input_path
            ):
                self.request = replace(self.request, path=plan.input_path)
            self._relabel([back.final_path(path) for path in self._files()], plan)
            self._invalidate(Part.INPUT, drop_answers=False)
            self._edited()

    # -- showing it --------------------------------------------------------
    @property
    def profile(self) -> str:
        return self._job.config_profile

    @property
    def name(self) -> str:
        return self._job.name

    @property
    def config(self) -> ConfigManager:
        """The profile it is worked out with."""
        return self._workflow.config

    def outdated_by(self, config: ConfigManager) -> bool:
        """Whether the profile was read again since, as `config`."""
        return self._workflow.config is not config

    def wait(self, seq: int, progress: str, timeout: float) -> bool:
        """Wait up to `timeout` for a change after `seq`, or for progress
        other than `progress` (as JSON). Returns whether there was one."""
        with self.lock:
            return (
                self.seq > seq
                or json.dumps(self.progress) != progress
                or self.lock.wait(timeout)
            )

    @property
    def state(self) -> str:
        with self.lock:
            if self.uploading:
                return "uploading"
            if self.closed:
                return "closed"
            states = {record.state for record in self._parts.values()}
            if PartState.WORKING in states or self._next() is not None:
                return "working"
            for state in (PartState.NEEDS_INPUT, PartState.ERROR):
                if state in states:
                    return str(state)
            return "ready"

    def view(self, after: int = 0) -> dict[str, Any]:
        """The draft as it stands: every part, or those changed since the
        `after`th change. Questions are `Decision`s."""
        with self.lock:
            return {
                "id": self.path.name,
                "profile": self._job.config_profile,
                "name": self._job.name,
                "state": self.state,
                "ready": self.ready,
                "seq": self.seq,
                "request": self.request.to_dict(),
                "answers": dict(self.answers),
                "parts": {
                    str(part): {
                        "state": str(record.state),
                        "problem": record.problem,
                        "question": record.question,
                        "details": record.details,
                    }
                    for part, record in self._parts.items()
                    if not after or record.seq > after
                },
                "progress": self.progress,
                "events": [event for event in self.events if event["seq"] > after],
                "error": self.problem,
                "run": self.run_id or None,
                "renamed": renames_shown(self._renamed),
                "approved": self.approved,
                "by_itself": self.by_itself,
                "archive": {
                    "uploaded": list(self._job.uploaded_trackers),
                    "uncertain": list(self._job.uncertain_trackers),
                }
                if self.archive
                else None,
            }

    def tvdb_episodes(self) -> list[dict[str, Any]]:
        """The episodes TVDB lists in the ordering the files are matched to,
        to look one up in. Empty when it has none, or before they are matched."""
        with self.lock:
            search = self._job.context.get("media_search") or {}
            order = self._parts[Part.EPISODES].details.get("order")
        by_type = (decode_value(search.get("tvdb_data")) or {}).get("episodes_by_type")
        found = episodes_for_ordering(
            by_type or {}, find_ordering(by_type or {}, order)
        )
        return [
            {
                "season": season,
                "episode": number,
                "name": episode.get("name"),
                "aired": episode.get("aired"),
            }
            for season, episodes in sorted(found.items())
            for number, episode in sorted(episodes.items())
        ]

    def audio(self) -> dict[str, Any]:
        """The audio tracks of the release's first file, to look into one."""
        file = self._sounding()
        return {"file": file.name, "tracks": audio_tracks(file)}

    def spectrum(self, track: int) -> bytes:
        return draw_spectrum(
            self._workflow.config.settings.dependencies.ffmpeg, self._sounding(), track
        )

    def pair_frame(self, number: int, side: str, at: float) -> bytes:
        """The same moment of a pair's `source` or `encode`, `at` of the way in.
        IndexError when there is no such pair."""
        with self.lock:
            pairs = self._parts[Part.INPUT].details.get("pairs") or []
            pair = pairs[number]
        file = pair.get(f"{side}_path")
        if not file:
            raise VideoFrameError(f"It is not known where the {side} is")
        return draw_frame(
            self._workflow.config.settings.dependencies.ffmpeg,
            Path(file),
            at,
            min(pair.get("lengths") or [0]),
        )

    def _sounding(self) -> Path:
        with self.lock:
            files = self._files()
        if not files or not files[0].is_file():
            raise AudioSpectrumError("The release's file is not there")
        return files[0]

    def nfo(self, tracker: str) -> dict[str, Any]:
        """The NFO `tracker` is sent. KeyError when it is not reviewed."""
        with self.lock:
            made = self._made[tracker]
            edit = self.request.nfo_edits.get(tracker)
            return {
                "nfo": made if edit is None else edit,
                "made": made,
                "edited": edit is not None,
                "outdated": self._outdated(tracker),
            }

    def preview_nfo(
        self, text: str, template: str, prompts: Mapping[str, str] | None = None
    ) -> tuple[str, Preview]:
        """What the template `template` makes of this release if its text is
        `text`, and the tracker it is made for: one that uses it, if any does.

        Reads the processing context, so it is only for whoever may call
        `work`. DraftError unless the draft is `ready`."""
        with self.lock:
            self._editable()
            if not self.ready:
                raise DraftError("This release needs something first: open it to see")
            request = self.request
        run = self._run(Part.REVIEW, self._context_for(Part.REVIEW), request)
        trackers = _selected(run)
        if not trackers:
            raise DraftError("This release goes to no tracker")
        tracker = next(
            (t for t in trackers if run.process_backend._nfo_template(t) == template),
            trackers[0],
        )
        apply_overrides(run)
        given = dict(run.context.shared_data.prompt_token_answers) | {
            name: value for name, value in (prompts or {}).items() if value
        }
        tokens = run.config.settings.user_tokens.tokens
        return str(tracker), fill(
            text,
            run.context.jinja_engine.environment,
            {name: value for name, (value, _) in tokens.items()},
            lambda names: render_template(
                run, tracker, text, {name: f"[{name}]" for name in names} | given
            ),
        )

    def file(self, kind: str, name: str) -> Path | None:
        """A picture the page may show: a screenshot of the `candidates` or one
        `picked`, one of the `graphs`, or a file of the screenshots' `question`."""
        with self.lock:
            question = self._parts[Part.SCREENSHOTS].question
            folder = self._screenshots
        roots: list[Path] = []
        if kind == "graphs":
            media_input = self._job.context.get("media_input") or {}
            if folder := media_input.get("working_dir"):
                roots = [Path(folder) / GRAPHS_DIR_NAME]
        elif kind == "picked":
            roots = [self.path / JOB_IMAGES_DIR_NAME]
        elif kind == "candidates" and folder is not None:
            roots = [folder / COMPARISON_DIR_NAME, folder / SELECTED_DIR_NAME]
        elif kind == "question" and question is not None:
            images = question.context.get("images")
            roots = [Path(images)] if isinstance(images, str) and images else []
        for root in roots:
            root = root.resolve()
            file = (root / name).resolve()
            if root in file.parents and file.is_file():
                return file
        return None

    def _outdated(self, name: str) -> bool:
        """Whether the NFO is made differently now than when it was edited."""
        return (
            name in self.request.nfo_edits
            and name in self._made
            and self._edited_from.get(name) != _digest(self._made[name])
        )

    def _show_edits(self) -> None:
        """Mark the reviewed trackers whose NFO was edited. The lock is held."""
        for item in self._parts[Part.REVIEW].details.get("trackers") or ():
            item["edited"] = item["name"] in self.request.nfo_edits
            item["outdated"] = self._outdated(item["name"])


# --------------------------------------------------------------------------
# what each part does, and what it shows
# --------------------------------------------------------------------------
def _input(draft: ReleaseDraft, run: Run) -> dict[str, Any]:
    with draft.lock:
        before = {
            key: value
            for key, value in draft._parts[Part.INPUT].details.items()
            if key != "pairs"
        }
    pairs: list[dict[str, Any]] = []

    def show_pairs(given: Any) -> None:
        pairs[:] = clean_pairs(given)
        draft._shown = {**before, "pairs": list(pairs)}

    run.show_pairs = show_pairs
    read_input(run)
    media_input, shared = run.context.media_input, run.context.shared_data
    # an input plugin can set these, and later parts write over them
    with draft.lock:
        draft._baseline = {
            "overrides": {
                key: shared.dynamic_data[key]
                for key in _OVERRIDE_KEYS
                if shared.dynamic_data.get(key)
            },
            "episode_format": media_input.series_episode_format.name,
            "release_notes": shared.release_notes,
            "encode_logs": shared.encode_logs,
            "save_path": _save_paths(run).get(TorrentClientSelection.QBITTORRENT),
        }
    disc = media_input.discs[0] if media_input.discs else None
    pair = media_input.comparison_pair
    return {
        "path": str(media_input.input_path),
        "files": [path.name for path in media_input.file_list],
        "disc": disc.label if disc else None,
        "playlist": disc.selected[0] if disc and disc.selected else None,
        "playlists": [
            {"value": item.playlist_id, "label": describe_playlist(item)}
            for item in disc.playlists
        ]
        if disc
        else [],
        "comparison": pair.source.name if pair else None,
        "pairs": pairs,
        "length": film_length(run.context),
    }


def _match(_draft: ReleaseDraft, run: Run) -> dict[str, Any]:
    search = run.context.media_search
    # the rest is replaced by the search; these only when AniList has it
    search.anilist_id = search.anilist_data = search.mal_id = None
    identify(run)
    _title, file_year = MediaSearchBackEnd._guessit(
        run.context.media_input.require_input_path().name
    )
    return {
        "title": search.title,
        "tmdb_title": run.tmdb_title,
        "known_by": run.library_match[0] if run.library_match else None,
        "alt_titles": [
            {"title": item.title, "countries": list(item.countries), "type": item.type}
            for item in MediaSearchBackEnd.parse_alternative_titles(
                search.tmdb_data, run.tmdb_title
            )
        ],
        "original_title": search.original_title,
        "year": search.year,
        "tmdb_year": run.tmdb_year,
        "file_year": int(file_year) if file_year.isdecimal() else None,
        "media_type": str(search.media_type) if search.media_type else None,
        "tmdb_id": search.tmdb_id,
        "imdb_id": search.imdb_id,
        "tvdb_id": search.tvdb_id,
        "mal_id": search.mal_id,
        "genres": list(search.genre_names),
        "plot": search.plot,
        "poster_url": search.poster_url,
    }


def _save_paths(run: Run) -> dict[TorrentClientSelection, str]:
    return run.context.torrent_client_options.save_path_overrides


def _is_series(run: Run) -> bool:
    return run.context.media_search.media_type is MediaType.SERIES


def _episodes(draft: ReleaseDraft, run: Run) -> dict[str, Any]:
    media_input = run.context.media_input
    media_input.series_episode_map = None
    media_input.series_episode_format = EpisodeFormat[
        draft._baseline.get("episode_format") or EpisodeFormat.STANDARD.name
    ]
    if not _is_series(run):
        return {"series": False, "files": []}
    try:
        match_episodes(run)
    finally:
        if run.matching is not None:  # also shown when some file has none
            draft._shown = _episodes_shown(run.matching, run.request) | {
                "notes": list(run.notes)
            }
    return draft._shown or {}


def _episodes_shown(
    matching: EpisodeMatching, request: ReleaseRequest
) -> dict[str, Any]:
    matcher = matching.matcher
    shared = {
        path for _episode, files in matcher.overlapping_claims() for path in files
    }
    scores = {score.type_id: score.summary() for score in matching.ranked}
    files: list[dict[str, Any]] = []
    for path, label in matching.labels.items():
        mapping = matcher.mappings.get(path)
        row: dict[str, Any] = {
            "file": label,
            "season": None,
            "episodes": [],
            "name": None,
            "problem": "" if mapping else "unmatched",
            "suggested": None,
        }
        if mapping:
            season, episode = mapping["season"], mapping["episode"]
            row |= {
                "season": season,
                "episodes": list(mapping["episode_list"]),
                "name": mapping["episode_name"],
            }
            check = matcher.title_check_for(path, season, episode)
            given = bool((request.episode_map.get(label) or {}).get("episodes"))
            if path in shared:
                row["problem"] = "shared"
            elif not mapping["verified"]:
                row["problem"] = "unlisted"
            elif check.disagrees and not given:
                row["problem"] = "title"
                row["suggested"] = check.suggested_episode
            elif mapping["assignment_method"] in ("fuzzy", "title"):
                row["problem"] = "guessed"
        files.append(row)
    return {
        "series": True,
        "format": matcher.series_format.name,
        "title_match": round(matcher.fuzzy_threshold) if matcher.fuzzy_enabled else 0,
        "order": None if matcher.order_type_id is None else str(matcher.order_type_id),
        "orders": [
            {
                "value": str(type_id),
                "label": str(data.get("type_name") or f"Type {type_id}"),
                "fit": scores.get(type_id) or f"{len(data.get('episodes') or ())} eps",
            }
            for type_id, data in matcher.episodes_by_type.items()
        ],
        "files": files,
    }


def _names(draft: ReleaseDraft, run: Run) -> dict[str, Any]:
    context = run.context
    dynamic = context.shared_data.dynamic_data
    for key in _OVERRIDE_KEYS:
        dynamic.pop(key, None)
    dynamic.update(draft._baseline.get("overrides") or {})
    record_reasons(context, RenameChoices(), None)
    context.media_input.rename_plan = None

    routing = routing_for(run.request, run.settings)
    if not (routing.rename_series if _is_series(run) else routing.rename_movies):
        edition = common_value(
            detect_file_claims(path.stem, ClaimSwitches()).edition
            for path in context.media_input.file_list
        )
        note_release(run, edition or "", renamed=False)
        return {
            "enabled": False,
            "names": [],
            "renames": [],
            "notes": list(run.notes),
        }
    rename(run)
    planned = run.renaming
    if planned is None:
        raise WorkflowError("No name was worked out")
    labels = file_labels(context.media_input.file_list)
    return {
        "enabled": True,
        "notes": list(run.notes),
        "names": list(planned.names),
        "renames": renames_shown(context.media_input.rename_plan),
        "folder": _final_folder(context),
        "link_folder": str(run.settings.general.link_folder or ""),
        "choices": choices_to_dict(planned.choices),
        "detected": choices_to_dict(planned.detected),
        "given": sorted(run.request.rename_choices),
        "episodes": [
            {"file": labels[row.file], "detected": row.detected, "claims": row.claims}
            for row in planned.claims
        ],
        # the profile's group tag goes before the file name's
        "from_profile": ["release_group"] if run.settings.general.release_group else [],
    }


def _final_folder(context: ProcessingContext) -> str:
    """Where the files are once they have their names."""
    media_input = context.media_input
    if not media_input.file_list:
        return ""
    file = media_input.file_list[0]
    plan = media_input.rename_plan
    return str((plan.final_path(file) if plan else file).parent)


def _ticked_as(trackers: TrackerSettings, other: TrackerSettings) -> TrackerSettings:
    """`trackers` with those ticked for new uploads that are in `other`."""
    ticks: dict[str, Any] = {
        one.name: replace(info, enabled=getattr(other, one.name).enabled)
        for one in fields(trackers)
        if isinstance(info := getattr(trackers, one.name), TrackerInfo)
    }
    return replace(trackers, **ticks)


def _trackers(draft: ReleaseDraft, run: Run) -> dict[str, Any]:
    query = claim_query(run)
    with draft.lock:
        draft.claim_query = query
    trackers = check_trackers(run)
    checked = not run.request.skip_dupe_check
    dupes = find_objections(run, trackers, dupes=checked)
    details = {
        "checked": checked,
        "trackers": [
            {
                "name": tracker.name,
                "code": tracker.short_name,
                "label": str(tracker),
                **dupes_shown(tracker, dupes),
            }
            for tracker in trackers
        ],
        "unsuited": [
            {"code": tracker.short_name, "reason": reason}
            for tracker, reason in unsuited_trackers(run, resolve_trackers(run)).items()
        ],
    }
    with draft.lock:
        draft._dupes = dupes
    draft._shown = details  # what the question below is about
    ask_if_all_held(run, trackers, dupes)
    return details


def _selected(run: Run) -> list[TrackerSelection]:
    return list(run.context.shared_data.selected_trackers or ())


def _notes(draft: ReleaseDraft, run: Run) -> dict[str, Any]:
    shared = run.context.shared_data
    shared.release_notes = draft._baseline.get("release_notes")
    shared.encode_logs = draft._baseline.get("encode_logs")
    shared.prompt_token_answers.clear()
    check_templates(run, _selected(run))
    settle_notes(run, _selected(run))
    return {
        "release_notes": shared.release_notes or "",
        "encode_logs": shared.encode_logs or "",
        "encode_log_from": shared.dynamic_data.get(ENCODE_LOG_FROM),
        "prompt_tokens": dict(shared.prompt_token_answers),
    }


def _screenshots(draft: ReleaseDraft, run: Run) -> dict[str, Any]:
    shared, shots = run.context.shared_data, run.settings.screenshots
    media_input = run.context.media_input
    draft._remember_uploads(run.context)
    # filed by a screenshot's position, which is about to change
    run.context.uploaded_images.clear()
    shared.uploaded_images.clear()
    shared.uploaded_image_hosts.clear()
    shared.uploaded_images_by_host.clear()
    shared.loaded_images = None
    shared.url_data.clear()
    shared.generated_images = shared.is_comparison_images = False
    enabled = routing_for(run.request, run.settings).screenshots
    if run.request.comparison_source is not None:
        # the script can have changed since the files were read
        media_input.comparison_pair = comparison_pair(
            run.request, media_input.file_list, None
        )
    crop = comparison_crop(run) if enabled else None
    if enabled:
        draft._shown = {"enabled": True, "crop": crop}  # what a problem is about
        screenshots(run)
    choice = run.shots
    # copied to the job, so the review still has them if the working folder is
    # cleaned up; the ones not picked stay there to pick from
    shutil.rmtree(draft.path / JOB_IMAGES_DIR_NAME, ignore_errors=True)
    shared.loaded_images = copy_images(draft.path, list(shared.loaded_images or ()))
    draft._recall_uploads(run.context)
    with draft.lock:
        draft._screenshots = choice.output_directory if choice else None
    return {
        "enabled": enabled,
        "generated": choice is not None,
        "comparison": shared.is_comparison_images,
        "candidates": [[image.name for image in group] for group in choice.groups]
        if choice
        else [],
        "automatic": [pick + 1 for pick in choice.automatic] if choice else [],
        "picks": [pick + 1 for pick in choice.picks] if choice else [],
        "minimum": shots.min_required_selected,
        "maximum": shots.max_required_selected,
        "images": [image.name for image in shared.loaded_images],
        "links": [
            {"url": item.url or "", "shown": item.medium_url or item.url or ""}
            for item in shared.url_data
        ],
        "crop": crop,
        "made": _made_at(choice),
    }


def _save_location(run: Run) -> dict[str, Any] | None:
    """Where qBittorrent is told to find the release; None when it is not
    used. `path` is None when that is left to qBittorrent."""
    client = run.settings.torrent_clients.qbittorrent
    if not client.enabled:
        return None
    configured, problem = None, ""
    try:
        with planned_names(run.context.media_input):
            configured = resolve_configured_qbittorrent_save_path(
                run.settings, run.context
            )
    except TrackerClientError as error:
        problem = str(error)
    path = _save_paths(run).get(TorrentClientSelection.QBITTORRENT) or configured
    return {
        "configured": configured,
        "path": path,
        "problem": problem,
        "warning": get_qbittorrent_save_path_warning(client.host, path) or "",
    }


def _send_location(run: Run) -> dict[str, str] | None:
    """Where the upload sends the release; None when it sends none."""
    if run.request.no_inject:
        return None
    try:
        with planned_names(run.context.media_input):
            place = destination(run.settings, run.context)
        if place is None:
            return None
        return {"folder": str(place.folder), "problem": problem(place)}
    except (SendError, TrackerClientError) as error:
        return {"folder": "", "problem": str(error)}


def _review(draft: ReleaseDraft, run: Run) -> dict[str, Any]:
    shared, trackers = run.context.shared_data, _selected(run)
    choose_image_hosts(run, trackers)
    hosts = {
        tracker.name: str(chosen.img_to)
        for tracker, chosen in shared.tracker_image_hosts.items()
    }
    # also when an NFO cannot be made, which may be for want of a host
    draft._shown = {"hosts": hosts}
    by_selection = run.settings.trackers.by_selection()
    _save_paths(run).pop(TorrentClientSelection.QBITTORRENT, None)
    if given := draft._baseline.get("save_path"):
        _save_paths(run)[TorrentClientSelection.QBITTORRENT] = given
    apply_overrides(run)
    location = _save_location(run)
    if location and location["problem"] and not location["path"]:
        draft._shown |= {"save_path": location}
        if not run.request.no_inject:
            raise WorkflowError(location["problem"])
    send = _send_location(run)
    if send and send["problem"]:
        draft._shown |= {"save_path": location, "send": send}
        raise WorkflowError(send["problem"])
    release_data, images = render_review(run, trackers)
    decision = overview_decision(
        release_data,
        dupes=draft._dupes or DupeCheckResult(),
        images=images,
        hosts=shared.tracker_image_hosts,
        screenshots=list(shared.loaded_images or ()),
        comparison=shared.is_comparison_images,
        rename_plan=run.context.media_input.rename_plan,
    )
    with draft.lock:
        draft._review = decision
        draft._plan = run.context.media_input.rename_plan
        draft._made = {
            item["name"]: item["nfo"] for item in decision.context["trackers"]
        }
        return {
            "hosts": hosts,
            # the NFOs are asked for one at a time (`ReleaseDraft.nfo`)
            "trackers": [
                {key: value for key, value in item.items() if key != "nfo"}
                | {
                    "edited": item["name"] in draft.request.nfo_edits,
                    "outdated": draft._outdated(item["name"]),
                    "uploads": by_selection[
                        TrackerSelection[item["name"]]
                    ].upload_enabled,
                }
                for item in decision.context["trackers"]
            ],
            "screenshots": [
                Path(image).name for image in decision.context["screenshots"]
            ],
            "graphs": [
                {"file": path.name, "label": graph.label}
                for graph, path in run.graphs.items()
            ],
            "graph_problems": run.graph_problems,
            "comparison": decision.context["comparison"],
            "renames": decision.context["renames"],
            "save_path": location,
            "send": send,
        }


_WORK: Mapping[Part, Callable[[ReleaseDraft, Run], dict[str, Any]]] = {
    Part.INPUT: _input,
    Part.MATCH: _match,
    Part.EPISODES: _episodes,
    Part.NAMES: _names,
    Part.TRACKERS: _trackers,
    Part.NOTES: _notes,
    Part.SCREENSHOTS: _screenshots,
    Part.REVIEW: _review,
}

_STAGES: Mapping[Part, Stage] = {
    Part.INPUT: Stage.INPUT,
    Part.MATCH: Stage.SEARCH,
    Part.EPISODES: Stage.SERIES_MATCH,
    Part.NAMES: Stage.RENAME,
    Part.TRACKERS: Stage.TRACKERS,
    Part.NOTES: Stage.PRE_UPLOAD,
    Part.SCREENSHOTS: Stage.SCREENSHOTS,
    Part.REVIEW: Stage.PROCESS,
}
