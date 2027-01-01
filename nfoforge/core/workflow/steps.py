"""What each stage of a headless run does.

One function per `Stage`, each taking the `Run` it belongs to. They are built
from the core functions. Where somebody has to be asked, these raise a
`Decision` through `run.decide`; what stops the run is a `WorkflowError`.
"""

from __future__ import annotations

import asyncio
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
import html
from pathlib import Path
import re
import traceback
from typing import TYPE_CHECKING, Any

from nfoforge.backend.graphs import Graph, has
from nfoforge.backend.images import ImagesBackEnd
from nfoforge.backend.media_input import MediaInputBackEnd
from nfoforge.backend.media_search import MediaSearchBackEnd
from nfoforge.backend.process import ProcessBackEnd
from nfoforge.backend.rename_encode import RenameEncodeBackEnd
from nfoforge.backend.rename_encode_series import RenameEncodeSeriesBackEnd
from nfoforge.backend.send_release import (
    SendError,
    destination,
    release_files,
    send_release,
)
from nfoforge.backend.template_selector import TemplateSelectorBackEnd
from nfoforge.backend.trackers.anthelion import GENRES
from nfoforge.backend.trackers.media_support import disc_refusal
from nfoforge.backend.upload_retry import TrackerRunOutcome
from nfoforge.backend.utils import cancellation, enc0re_client
from nfoforge.backend.utils.arr_client import (
    Library,
    LibraryError,
    LibraryMatch,
    library_at,
    likely_first,
)
from nfoforge.backend.utils.encode_log import find_encode_log
from nfoforge.backend.utils.file_utilities import generate_unique_date_name
from nfoforge.backend.utils.images import compare_resolutions, extract_images_from_str
from nfoforge.backend.utils.ngpre_client import NgpreError, find_ngpre_release
from nfoforge.backend.utils.srrdb_client import (
    SceneRelease,
    SrrdbError,
    find_scene_release,
)
from nfoforge.backend.utils.title_inference import MediaTitleInferer, TitleWeight
from nfoforge.backend.utils.tmdb_reference import TmdbReference, parse_tmdb_reference
from nfoforge.backend.utils.working_dir import processing_dir
from nfoforge.context.processing_context import ProcessingContext
from nfoforge.core.disc import (
    Disc,
    DiscError,
    DiscType,
    choose_playlist,
    describe_disc,
    describe_playlist,
    detect_disc,
    disc_warnings,
    format_duration,
    is_disc_image,
    needs_playlist_choice,
    preferred_playlist,
)
from nfoforge.core.metadata.resolve import (
    ReleaseIds,
    apply_search_result,
    imdb_number,
    lookup_metadata,
    mal_number,
    metadata_errors,
    metadata_transformer_id,
    run_imdb_id_lookup,
    run_media_search,
    run_tmdb_id_lookup,
)
from nfoforge.core.release_checks import (
    SCENE_RELEASE,
    TRACKER_GENRES,
    TRACKER_REQUESTS,
    banned_groups,
    pack_notes,
    release_name,
    runtime_note,
)
from nfoforge.core.rename.choices import (
    RenameChoices,
    quality_problem,
    record_reasons,
    rename_override_tokens,
    with_choices,
)
from nfoforge.core.rename.movie import (
    commit_movie_rename,
    detect_movie_choices,
    disc_rename_plan,
    movie_name_problems,
    movie_rename_map,
    render_movie_name,
)
from nfoforge.core.rename.name_checks import (
    blocking_issues,
    release_name_issues,
    series_release_names,
    warning_issues,
)
from nfoforge.core.rename.planned import planned_names
from nfoforge.core.rename.series import (
    EpisodeClaimRow,
    SeriesRenameError,
    build_series_rename,
    commit_series_rename,
    detect_series_choices,
    episode_claim_rows,
    episode_token,
)
from nfoforge.core.screenshots.plan import (
    COMPARISON_DIR_NAME,
    SYNC_DIR_NAME,
    CropSource,
    ScreenshotPlan,
    already_generated,
    auto_picks,
    forget_generated,
    generate_screenshots,
    mark_generated,
    move_to_selected,
    plan_screenshots,
    resolve_crop,
    restore_candidates,
    screenshot_groups,
    sync_confirmed,
)
from nfoforge.core.screenshots.review import (
    AUTO,
    parse_picks,
    pick_problem,
    write_review_page,
)
from nfoforge.core.series.match import (
    EpisodeMatcher,
    file_labels,
    find_ordering,
    ordering_format,
    parsed_file_summary,
)
from nfoforge.core.trackers.image_hosts import (
    available_image_hosts,
    default_image_hosts,
    find_image_host,
)
from nfoforge.core.trackers.validate import (
    disc_unsupported_trackers,
    missing_nfo_templates,
    multi_season_pack_warning,
    resolve_tracker_names,
    series_unsupported_trackers,
    tracker_profile_problems,
    with_templates,
)
from nfoforge.core.workflow.answers import AnswerError, check_answer
from nfoforge.core.workflow.decisions import (
    Decision,
    DecisionKind,
    DecisionPolicy,
    DecisionStop,
    Refused,
    require,
)
from nfoforge.core.workflow.events import (
    EventSink,
    LogLevel,
    LogLine,
    ProgressEvent,
    TrackerStatus,
)
from nfoforge.core.workflow.request import ReleaseRequest
from nfoforge.core.workflow.retry import LiveQuestions
from nfoforge.core.workflow.review import overview_decision
from nfoforge.core.workflow.stages import Stage
from nfoforge.core.workflow.upload import (
    DupeCheckResult,
    banned_decision,
    check_dupes,
    dupe_decision,
    run_tracker_data,
)
from nfoforge.enums.automation import AutomationMode
from nfoforge.enums.cropping import Cropping
from nfoforge.enums.image_host import ImageSource
from nfoforge.enums.media_search_mode import MediaSearchMode
from nfoforge.enums.media_type import MediaType
from nfoforge.enums.series import EpisodeFormat
from nfoforge.enums.torrent_client import TorrentClientSelection
from nfoforge.enums.tracker_selection import TrackerSelection
from nfoforge.enums.upload_process import RunPhase
from nfoforge.exceptions import PluginError, ProcessCancelled, TrackerClientError
from nfoforge.packages.custom_types import (
    ComparisonPair,
    CropValues,
    ImageUploadData,
    ImageUploadFromTo,
)
from nfoforge.payloads.script import ScriptValues
from nfoforge.payloads.series import (
    build_series_release_info,
    describe_missing_upload_fields,
)
from nfoforge.plugins.api import (
    InputPreparer,
    InputPrepareRequest,
    PluginInputError,
    PluginRecord,
)
from nfoforge.plugins.manager import resolve_input_preparer
from nfotokens.link_files import link_problem, link_release
from nfotokens.rename_files import RenameExecutor, RenamePlan
from nfotokens.utils.episode_matching import (
    OrderingScore,
    rank_episode_orderings,
)
from nfotokens.utils.filename_claims import PER_FILE_CLAIM_KEYS
from nfotokens.utils.media_files import filter_media_files

if TYPE_CHECKING:
    from nfoforge.config.config import ConfigManager


class WorkflowError(Exception):
    """A stage cannot go on, and no decision would change that."""


@dataclass(slots=True)
class Run:
    """Everything one run's stages share."""

    config: ConfigManager
    request: ReleaseRequest
    context: ProcessingContext
    policy: DecisionPolicy
    sink: EventSink
    process_backend: ProcessBackEnd
    search_backend: MediaSearchBackEnd
    images_backend: ImagesBackEnd
    stage: Stage = Stage.INPUT
    outcomes: dict[TrackerSelection, TrackerRunOutcome] = field(default_factory=dict)
    uploaded: bool = False
    """Whether anything was published, so the run is archived afterwards."""
    earlier_nfos: Mapping[str, str] = field(default_factory=dict)
    """NFOs changed in a review this run got past before it stopped, by
    tracker name. The next review starts from them."""
    seen_dupes: frozenset[str] | None = None
    """The trackers whose duplicate check had not cleared when a draft was
    approved. One found since is asked about; None for any other run."""
    draft: bool = False
    """Worked out part by part for a page (`draft.ReleaseDraft`), where what a
    run would ask about is shown and can be changed instead."""
    fresh_screenshots: bool = False
    """Make the screenshots again, even if they were already made."""
    notes: list[str] = field(default_factory=list)
    """What was worth a second look, as `note` was told it."""
    matching: EpisodeMatching | None = None
    """How the files were matched to episodes, also when some were not."""
    renaming: _PlannedRename | None = None
    """The names worked out by the rename stage."""
    shots: ScreenshotChoice | None = None
    """What the screenshots were chosen from."""
    graphs: dict[Graph, Path] = field(default_factory=dict)
    """The audio and HDR pictures made for the review."""
    graph_problems: list[str] = field(default_factory=list)
    tmdb_title: str = ""
    """TMDB's own title for the release, whichever one is used."""
    tmdb_year: int | None = None
    """And its year."""
    library_match: tuple[str, LibraryMatch] | None = None
    """The Radarr, Sonarr or Scryer that knew the release, and as what."""
    show_pairs: Callable[[Any], None] = lambda _pairs: None
    """Given each encode and its source by an input plugin, for a page."""
    stopping: Callable[[], bool] = lambda: False
    """Whether somebody asked for the run to stop."""

    @property
    def settings(self) -> Any:
        return self.config.settings

    def decide(self, decision: Decision) -> Any:
        """The answer to `decision`, held to its shape.

        An answer that does not fit refuses the run at that question, so it
        can be answered again and resumed.
        """
        return self._held(decision, require(self.policy, decision))

    def offer(self, decision: Decision) -> Any:
        """The answer to `decision` if there is one; None without asking.

        For what a run gets by without, but a person may want to change.
        """
        answer = self.policy.given(decision)
        return None if answer is None else self._held(decision, answer.value)

    def _held(self, decision: Decision, value: Any) -> Any:
        try:
            return check_answer(decision, value)
        except AnswerError as error:
            raise DecisionStop(
                Refused(
                    decision,
                    f"Not an answer to {decision.id}: {error}. Answer it again "
                    f"with --answer {decision.id}=VALUE",
                )
            ) from None

    def log(self, message: str, level: LogLevel = LogLevel.INFO) -> None:
        self.sink.emit(LogLine(message, level))

    def note(self, *notes: str) -> None:
        """Things worth a second look: warned about, and kept for a page."""
        self.notes.extend(notes)
        for text in notes:
            self.log(text, LogLevel.WARNING)

    def log_html(self, text: str) -> None:
        """A backend status line, which is HTML, as a plain log line."""
        plain = _plain(text)
        if plain:
            self.log(plain)

    def progress(
        self,
        message: str,
        *,
        current: int | None = None,
        total: int | None = None,
        percent: float | None = None,
    ) -> None:
        self.sink.emit(ProgressEvent(str(self.stage), message, current, total, percent))


class _ProgressSignal:
    """A backend progress signal that reports into the run."""

    def __init__(self, run: Run) -> None:
        self._run = run

    def emit(self, message: str, progress: float, /) -> None:
        self._run.progress(message, percent=progress)


class _FileProgressSignal:
    def __init__(self, run: Run) -> None:
        self._run = run

    def emit(self, percent: int, completed: int, total: int, /) -> None:
        self._run.progress(
            "Reading MediaInfo", current=completed, total=total, percent=percent
        )


class _ErrorSignal:
    def __init__(self, run: Run) -> None:
        self._run = run

    def emit(self, message: str, /) -> None:
        self._run.log(message, LogLevel.ERROR)


_TAG = re.compile(r"<[^>]+>")


def _plain(text: str) -> str:
    """The backend's HTML status lines, as plain text."""
    return html.unescape(_TAG.sub("", text.replace("<br />", "\n"))).strip()


# --------------------------------------------------------------------------
# input
# --------------------------------------------------------------------------
def collect_media_files(
    input_path: Path, playlist: str | None = None, *, settle_playlist: bool = True
) -> list[Path]:
    """The release's video files, in a stable order.

    The same filter the input page applies: subtitles, NFOs and samples are
    not episodes. The rename step still moves sidecars with their episode.

    A full disc is one release, not its clips: it yields only the primary clip
    of its `playlist`. `settle_playlist=False` is for callers that only need a
    file to look at and must not fail on a disc with several main candidates.
    """
    return collect_input(input_path, playlist, settle_playlist)[0]


def read_disc(
    input_path: Path, playlist: str | None = None, settle_playlist: bool = True
) -> Disc | None:
    """The disc at `input_path`, or None if it is not a disc.

    With `settle_playlist` the disc's playlist is chosen too, which fails for
    a disc with several main candidates and no `playlist` named.
    """
    try:
        disc = detect_disc(input_path)
        if disc is not None and (settle_playlist or playlist):
            choose_playlist(disc, playlist)
    except DiscError as error:
        raise WorkflowError(str(error)) from error
    return disc


def collect_input(
    input_path: Path, playlist: str | None = None, settle_playlist: bool = True
) -> tuple[list[Path], Disc | None]:
    """`collect_media_files`, plus the disc those files stand for, if any."""
    image = is_disc_image(input_path)
    if input_path.is_file() and not image:
        if not filter_media_files([input_path]):
            raise WorkflowError(f"Not a supported media file: {input_path}")
        return [input_path], None
    if not input_path.is_dir() and not image:
        raise WorkflowError(f"Input does not exist: {input_path}")
    # before the file walk: a disc's clips are not a pile of loose videos
    disc = read_disc(input_path, playlist, settle_playlist)
    if disc is not None:
        primary = disc.primary_media_file()
        if primary is None:
            raise WorkflowError(f"No playable clip found on {disc.label}")
        return [primary], disc
    files = sorted(filter_media_files(sorted(input_path.rglob("*"))))
    if not files:
        raise WorkflowError(f"No supported video files found in {input_path}")
    return files, None


def comparison_pair(
    request: ReleaseRequest, files: Sequence[Path], disc: Disc | None
) -> ComparisonPair | None:
    """The source/encode pair the request's `--source` describes, if it has one.

    The encode is the release's first file: for a pack, the episode the
    source belongs to is expected to sort first.
    """
    source, script = request.comparison_source, request.comparison_script
    if source is None:
        if script is not None:
            raise WorkflowError("--script needs --source: it crops a comparison")
        return None
    if disc is not None:
        raise WorkflowError("A full disc is never compared against a source")
    source = source.expanduser()
    if not source.is_file():
        raise WorkflowError(f"Comparison source does not exist: {source}")
    if script is not None:
        script = script.expanduser()
        if not script.is_file():
            raise WorkflowError(f"Comparison script does not exist: {script}")
    if not files:
        raise WorkflowError("There is no file to compare against the source")
    return ComparisonPair(source=source, media=files[0], script=script)


def input_plugin(config: ConfigManager) -> tuple[PluginRecord, InputPreparer] | None:
    """The plugin that prepares this profile's input, and its preparer.

    None when the profile reads its input the built-in way. Raises
    `WorkflowError` when it names one that is not loaded or prepares no input.
    """
    settings = config.settings
    plugin_id = settings.plugins.wizard_page
    if not settings.general.enable_plugins or not plugin_id:
        return None
    record = config.plugin_manager.get(plugin_id)
    if record is None:
        raise WorkflowError(
            f"This profile's input plugin {plugin_id!r} is not loaded. Install "
            "it, or choose no input plugin in the profile's settings"
        )
    definition = record.definition
    if definition.input_preparer is None:
        raise WorkflowError(
            f"This profile's input plugin, {definition.display_name}, does not "
            "prepare input. Choose another, or none, in the profile's settings"
        )
    try:
        return record, resolve_input_preparer(definition.input_preparer)
    except PluginError as error:
        raise WorkflowError(f"{definition.display_name}: {error}") from error


def read_input(run: Run) -> None:
    plugin = input_plugin(run.config)
    if plugin is not None:
        _prepare_with_plugin(run, *plugin)
        return

    media_input = run.context.media_input
    input_path = run.request.path.expanduser()
    if _has_work_folders(input_path):
        run.log(
            f"{input_path} holds the work folders of encodes (_tmp or _temp), but "
            "this profile has no input plugin, so everything in it is taken as the "
            "release. To release the encodes, choose an input plugin in Settings > "
            "Plugins",
            LogLevel.WARNING,
        )
    # an ambiguous disc is asked about below rather than refused here
    files, disc = collect_input(input_path, run.request.playlist, settle_playlist=False)
    if disc is not None and not disc.selected:
        files = [_settle_playlist(run, disc)]

    media_input.input_path = input_path
    media_input.file_list[:] = files
    media_input.discs[:] = [disc] if disc else []
    if disc:
        # sized here, from the whole folder: a tracker sizing a disc release
        # must never fall back to `stat()` of a directory. An image is one file.
        media_input.input_kind = "file" if disc.is_image else "directory"
        media_input.content_size = disc.size
        chosen = disc.selected_playlists()[0]
        run.log(
            f"{disc.disc_type.value.upper()} disc {disc.label}: "
            f"using {chosen.playlist_id} ({format_duration(chosen.duration)})"
        )
        for warning in disc_warnings(disc):
            run.log(warning, LogLevel.WARNING)
    media_input.working_dir = _new_working_dir(run, input_path)

    pair = comparison_pair(run.request, files, disc)
    media_input.comparison_pair = pair
    if pair is not None and len(files) > 1:
        run.log(f"Comparing {pair.media.name} against {pair.source.name}")

    run.log(f"Reading {len(files)} file(s) from {input_path}")
    _read_media_info(run)
    if disc:
        _describe_disc(run, disc)


def _has_work_folders(path: Path) -> bool:
    """Whether it is, or holds, a folder StaxRip or VideoForge works in."""
    suffixes = ("_temp", "_tmp")
    if not path.is_dir():
        return False
    try:
        return path.name.endswith(suffixes) or any(
            entry.name.endswith(suffixes) and entry.is_dir() for entry in path.iterdir()
        )
    except OSError:
        return False


def _new_working_dir(run: Run, input_path: Path) -> Path:
    return processing_dir(run.settings.general.working_dir) / generate_unique_date_name(
        input_path.stem
    )


def _read_media_info(run: Run) -> None:
    """Read every input file, and the comparison source, not read yet.

    The source is read too (screenshots need its MediaInfo), but it is not
    part of the release.
    """
    media_input = run.context.media_input
    to_read = list(media_input.file_list)
    pair = media_input.comparison_pair
    if pair is not None and pair.source not in to_read:
        to_read.append(pair.source)
    to_read = [path for path in to_read if path not in media_input.file_list_mediainfo]
    if not to_read:
        return
    parsed, failures = MediaInputBackEnd(_FileProgressSignal(run)).get_media_info_files(
        to_read
    )
    if failures:
        # a file MediaInfo cannot read cannot be
        # described, sized or renamed
        details = "\n".join(f"  {path}: {reason}" for path, reason in failures.items())
        raise WorkflowError(f"MediaInfo could not read:\n{details}")
    media_input.file_list_mediainfo.update(parsed)


def _prepare_with_plugin(
    run: Run, record: PluginRecord, preparer: InputPreparer
) -> None:
    """Let the input plugin fill the input."""
    name = record.definition.display_name
    media_input = run.context.media_input
    run.log(f"Preparing the input with {name}")
    request = InputPrepareRequest(
        config=run.config,
        context=run.context,
        release=run.request,
        ask=run.decide,
        log=run.log,
        warn=lambda message: run.log(message, LogLevel.WARNING),
        progress=lambda message, percent=None: run.progress(message, percent=percent),
        offer=run.offer,
        show_pairs=run.show_pairs,
    )
    try:
        preparer(request)
    except (DecisionStop, WorkflowError):
        raise
    except PluginInputError as error:
        raise WorkflowError(f"{name}: {error}") from error
    except Exception as error:
        run.log(traceback.format_exc(), LogLevel.DEBUG)
        raise WorkflowError(f"{name} failed to prepare the input: {error}") from error

    files = list(media_input.file_list)
    if not files:
        raise WorkflowError(f"{name} found no files to release")
    if media_input.input_path is None:
        media_input.input_path = run.request.path.expanduser()
    if media_input.working_dir is None:
        media_input.working_dir = _new_working_dir(run, media_input.input_path)
    if run.request.comparison_source is not None:
        # given for this run, so it wins over the plugin's
        media_input.comparison_pair = comparison_pair(run.request, files, None)
    _read_media_info(run)
    run.log(f"{name} prepared {len(files)} file(s)")


def _settle_playlist(run: Run, disc: Disc) -> Path:
    """Select the disc's playlist, asking when it has several main candidates.

    Returns the clip that stands in for the disc once the choice is made.
    """
    try:
        if needs_playlist_choice(disc):
            preferred = preferred_playlist(disc)
            answer = run.decide(
                Decision(
                    DecisionKind.PLAYLIST,
                    f"{disc.label} has {len(disc.main_playlists())} possible main "
                    "playlists. Which one is the release?",
                    options=tuple(p.playlist_id for p in disc.playlists),
                    default=preferred.playlist_id if preferred else None,
                    hint="pass --playlist",
                    context={
                        p.playlist_id: describe_playlist(p) for p in disc.playlists
                    },
                )
            )
            disc.select(str(answer))
        else:
            choose_playlist(disc)
    except DiscError as error:
        raise WorkflowError(str(error)) from error
    primary = disc.primary_media_file()
    if primary is None:
        raise WorkflowError(f"No playable clip found on {disc.label}")
    return primary


def _describe_disc(run: Run, disc: Disc) -> None:
    """Scan the disc for the report its trackers will be sent."""
    working_dir = run.context.media_input.require_working_dir()
    scanning = disc.disc_type is DiscType.BDMV
    if scanning:
        run.log(f"Scanning {disc.selected[0]} with BDInfo")
    try:
        describe_disc(
            disc,
            run.settings.dependencies.bdinfo,
            working_dir / "bdinfo",
            lambda percent: run.progress("Scanning disc", percent=percent),
        )
    except DiscError as error:
        raise WorkflowError(str(error)) from error
    if scanning:
        run.log("BDInfo report ready")


# --------------------------------------------------------------------------
# search
# --------------------------------------------------------------------------
def _describe(item: Mapping[str, Any]) -> str:
    year = item.get("year")
    kind = item.get("media_type") or ""
    return f"{item.get('title')}{f' ({year})' if year else ''} [{kind}]"


def _result_labels(results: Mapping[str, Mapping[str, Any]]) -> dict[str, str]:
    """How each result is listed, those that would read the same told apart."""
    labels = {name: _describe(item) for name, item in results.items()}
    alike = Counter(labels.values())
    for name, item in results.items():
        if alike[labels[name]] == 1:
            continue
        original = str(item.get("original_title") or "")
        if original and original != item.get("title"):
            labels[name] += f", originally {original}"
        labels[name] += f", TMDB {item.get('tmdb_id') or name}"
    return labels


def about_result(item: Mapping[str, Any]) -> dict[str, str]:
    """What tells one search result from another, for a page to show."""
    tmdb_id = str(item.get("tmdb_id") or "")
    series = item.get("media_type") == "Series"
    title, original = (str(item.get(key) or "") for key in ("title", "original_title"))
    poster = str(item.get("poster_path") or "").strip()
    if poster and not poster.startswith(("http://", "https://")):
        poster = f"https://image.tmdb.org/t/p/w185/{poster.lstrip('/')}"
    return {
        "title": title,
        "year": str(item.get("year") or ""),
        "kind": str(item.get("media_type") or ""),
        "original": original if original != title else "",
        "plot": str(item.get("plot") or ""),
        "poster": poster,
        "source": f"TMDB {tmdb_id}" if tmdb_id else "",
        "link": f"https://www.themoviedb.org/{'tv' if series else 'movie'}/{tmdb_id}"
        if tmdb_id
        else "",
    }


def _equally_good(results: Mapping[str, Mapping[str, Any]], key: str) -> list[str]:
    """Other results sharing the chosen one's title and year -- a remake."""
    chosen = results[key]
    title = str(chosen.get("title") or "").casefold()
    return [
        other
        for other, item in results.items()
        if other != key
        and str(item.get("title") or "").casefold() == title
        and item.get("year") == chosen.get("year")
    ]


def _choose_result(
    run: Run, results: Mapping[str, Mapping[str, Any]], query: str
) -> str:
    """The search result this release is.

    The closest title-and-year match is taken when it is unambiguous: the
    search page pre-selects the same one. It is asked about when there is no
    confident match or when another result shares its title and year, and then
    none is suggested: nothing says which one it is.
    """
    key = MediaSearchBackEnd.best_match_key(query, results)
    if key is not None and not _equally_good(results, key):
        return key
    reason = (
        f"None of the {len(results)} TMDB results for {query!r} is a confident match."
        if key is None
        else f"TMDB has several results for {query!r} with the same title and year."
    )
    return str(
        run.decide(
            Decision(
                DecisionKind.SEARCH_RESULT,
                f"{reason} Which one is this release?",
                options=tuple(results),
                hint="pass --tmdb-id to identify the release directly",
                context={
                    "labels": _result_labels(results),
                    "about": {
                        name: about_result(item) for name, item in results.items()
                    },
                },
            )
        )
    )


def libraries(settings: Any) -> list[Library]:
    """The Radarrs, Sonarrs and Scryers to ask, in their order in Settings."""
    return [
        library_at(one.app, one.base_url, one.api_key, one.label)
        for one in settings.libraries
        if one.enabled and one.base_url and one.api_key
    ]


def _library_match(run: Run) -> tuple[Library, LibraryMatch] | None:
    """What one of them has the release as, by its name. A name none of them
    has, or one that does not answer, leaves it to the search."""
    mode = run.settings.general.media_search_mode
    path = run.context.media_input.require_input_path()
    name = path.stem if path.is_file() else path.name
    wanted = {
        MediaSearchMode.MOVIES: (MediaType.MOVIE,),
        MediaSearchMode.TV: (MediaType.SERIES,),
    }.get(mode, (MediaType.MOVIE, MediaType.SERIES))
    for library in likely_first(libraries(run.settings), name):
        if library.media_type not in (None, *wanted):
            continue
        try:
            found = library.match(name, run.settings.general.timeout)
        except LibraryError as error:
            run.log(f"{error}; searching TMDB instead", LogLevel.WARNING)
            continue
        if found is not None and found.media_type in wanted:
            return library, found
    return None


def _search(run: Run) -> tuple[str, dict[str, Any]]:
    """Find the release on TMDB; returns the chosen result key and its row."""
    run.library_match = None
    backend = run.search_backend
    mode = run.settings.general.media_search_mode

    if run.request.tmdb_id:
        reference = parse_tmdb_reference(run.request.tmdb_id) or TmdbReference(
            tmdb_id=run.request.tmdb_id.strip(), media_type=None
        )
        results = run_tmdb_id_lookup(backend, reference, mode).results
        if not results:
            raise WorkflowError(f"TMDB has no record for {run.request.tmdb_id!r}")
        key = next(iter(results))
        return key, results[key]

    if run.request.imdb_id:
        try:
            imdb_id = imdb_number(run.request.imdb_id)
        except ValueError as error:
            raise WorkflowError(str(error)) from None
        results = run_imdb_id_lookup(backend, imdb_id).results
        if results:
            key = next(iter(results))
            return key, results[key]
        run.log(
            f"TMDB has {imdb_id} on no title; searching by name instead",
            LogLevel.WARNING,
        )

    known = _library_match(run)
    if known is not None:
        library, found = known
        reference = TmdbReference(found.tmdb_id, found.media_type)
        results = run_tmdb_id_lookup(backend, reference, mode).results
        if found.tmdb_id and results:
            run.library_match = (library.name, found)
            run.log(f"{library.name} has it as {found.title} ({found.year or '?'})")
            key = next(iter(results))
            return key, results[key]

    input_path = run.context.media_input.require_input_path()
    try:
        inference = MediaTitleInferer().infer(
            input_path, video_files=tuple(run.context.media_input.file_list)
        )
    except Exception as error:
        raise WorkflowError(
            f"Could not work out a title to search for from {input_path.name}: {error}"
        ) from error
    # A title read only off enclosing folders ("downloads", "media") can still
    # produce one confident-looking hit; the release itself has to name it.
    if max((score for _title, score in inference.candidates), default=0) < (
        TitleWeight.VIDEO_FILENAME
    ):
        raise WorkflowError(
            f"The title {inference.title!r} came from the folder names around "
            f"{input_path.name}, not the release itself. Pass --tmdb-id."
        )

    run.log(f"Searching TMDB for {inference.title!r}")
    run.progress(f"Searching TMDB for {inference.title}")
    results = run_media_search(
        backend,
        inference.title,
        input_path,
        tuple(run.context.media_input.file_list),
        mode,
    ).results
    if not results:
        raise WorkflowError(f"TMDB has no results for {inference.title!r}")
    key = _choose_result(run, results, inference.title)
    return key, results[key]


def identify(run: Run) -> None:
    run.progress("Looking the title up")
    _key, item = _search(run)
    known = run.library_match[1] if run.library_match else None
    try:
        given_imdb = imdb_number(run.request.imdb_id) if run.request.imdb_id else ""
    except ValueError as error:
        raise WorkflowError(str(error)) from None
    ids = ReleaseIds(
        # what the search page's ID entries show for the chosen row
        imdb_id=given_imdb
        or str(item.get("imdb_id") or "")
        or (known.imdb_id if known else ""),
        # the request may name it by its TMDB page, which says movie or series
        tmdb_id=str(item.get("tmdb_id") or run.request.tmdb_id or ""),
        tvdb_id=run.request.tvdb_id or (known.tvdb_id if known else ""),
    )
    try:
        mal_id = mal_number(run.request.mal_id) if run.request.mal_id else None
    except ValueError as error:
        raise WorkflowError(str(error)) from None
    context = run.context
    alt_title = run.request.alt_title or None
    apply_search_result(context, item, ids, alternative_title=alt_title)
    run.log(f"Identified as {_describe(item)}")

    run.progress(f"Getting the details of {_describe(item)}")
    media_data = asyncio.run(
        lookup_metadata(
            run.search_backend,
            item,
            ids,
            config=run.config,
            context=context,
            transformer_id=metadata_transformer_id(
                run.settings, run.config.plugin_manager
            ),
        )
    )

    def ask_mal_id() -> int | None:
        answer = run.decide(
            Decision(
                DecisionKind.MAL_ID,
                "AniList has this release but no MyAnimeList ID. Enter it, or "
                "leave it empty to skip.",
            )
        )
        if answer is None or answer is False or not str(answer).strip():
            return None
        # `True` is an int too, and "yes" parses to it
        if isinstance(answer, bool) or not str(answer).strip().isdigit():
            raise WorkflowError(f"Not a MyAnimeList ID: {answer!r}")
        return int(str(answer).strip())

    apply_search_result(
        context,
        item,
        ids,
        media_data=media_data,
        alternative_title=alt_title,
        ask_mal_id=None if mal_id else ask_mal_id,
    )
    if mal_id:
        context.media_search.mal_id = mal_id
    run.tmdb_title = str(item.get("title") or "")
    run.tmdb_year = context.media_search.year
    if run.request.year:
        context.media_search.year = run.request.year

    errors = metadata_errors(media_data)
    if errors.transformer:
        run.log(
            f"Metadata transformer failed, TMDb data is used: {errors.transformer}",
            LogLevel.WARNING,
        )
    if context.media_search.media_type is MediaType.SERIES and errors.tvdb:
        if not run.decide(
            Decision(
                DecisionKind.CONTINUE_WITHOUT_TVDB,
                f"TVDB metadata could not be loaded ({errors.tvdb}). Continue and "
                "map episodes by hand?",
            )
        ):
            raise WorkflowError(f"TVDB metadata could not be loaded: {errors.tvdb}")


# --------------------------------------------------------------------------
# series episode matching
# --------------------------------------------------------------------------
@dataclass(frozen=True, slots=True)
class EpisodeMatching:
    """How a series' files were matched to episodes."""

    matcher: EpisodeMatcher
    labels: dict[Path, str]
    """Every file, in the release's order, with what it is called."""
    ranked: list[OrderingScore]
    """The TVDB orderings that could be told to fit, best first."""


def _overlap_problem(matching: EpisodeMatching) -> str | None:
    lines = [
        f"S{season:02d}E{episode:02d}: "
        + ", ".join(matching.labels[path] for path in files)
        for (season, episode), files in matching.matcher.overlapping_claims()
    ]
    if not lines:
        return None
    return "More than one file is the same episode.\n" + "\n".join(lines)


def match_episodes(run: Run) -> None:
    media_input = run.context.media_input
    tvdb_data = run.context.media_search.tvdb_data or {}
    matcher = EpisodeMatcher(
        episodes_by_type=dict(tvdb_data.get("episodes_by_type") or {}),
        show_title=run.context.media_search.title,
    )
    if (alike := run.request.title_match) is not None:
        matcher.fuzzy_enabled, matcher.fuzzy_threshold = alike > 0, float(alike)
    files = list(media_input.file_list)
    labels = file_labels(files)

    wanted = run.request.episode_format
    series_format = (
        EpisodeFormat[wanted] if wanted else media_input.series_episode_format
    )
    ranked: list[OrderingScore] = []
    if matcher.episodes_by_type:
        ranked = rank_episode_orderings(
            [parsed_file_summary(matcher.parse(path)) for path in files],
            matcher.episodes_by_type,
            allow_absolute=series_format is EpisodeFormat.ANIME_ABSOLUTE,
        )
        best = find_ordering(matcher.episodes_by_type, run.request.episode_order)
        if best is None:
            best = ranked[0].type_id if ranked else next(iter(matcher.episodes_by_type))
        matcher.use_ordering(best)
        if not wanted and series_format is EpisodeFormat.STANDARD:
            series_format = ordering_format(matcher.episodes_by_type[best])
    matcher.series_format = series_format
    run.matching = EpisodeMatching(matcher, labels, ranked)

    by_label = {label: path for path, label in labels.items()}
    given = {
        by_label[label]: edit
        for label, edit in run.request.episode_map.items()
        if label in by_label
    }
    for path, edit in given.items():
        if edit.get("episodes"):
            matcher.store_given(path, edit["season"], edit["episodes"])
    # around those, so a title is not matched to an episode a person gave away
    matcher.match_files(files, preserve_existing=True)

    # a single file whose name carries no numbering can be told them
    if (
        len(files) == 1
        and not given.get(files[0], {}).get("episodes")
        and run.request.season is not None
        and run.request.episode is not None
    ):
        season, episode = run.request.season, run.request.episode
        data = matcher.available_episodes.get(season, {}).get(episode)
        if data is None:
            matcher.store_unverified_parse(files[0], season, episode)
        else:
            matcher.store_mapping(files[0], season, episode, data, 1.0, "given")

    unmapped = [path for path in files if path not in matcher.mappings]
    if unmapped:
        answers = run.decide(
            Decision(
                DecisionKind.EPISODE_MAPPING,
                f"{len(unmapped)} file(s) could not be matched to an episode.",
                hint="pass --season and --episode for a single file",
                context={"files": [labels[path] for path in unmapped]},
            )
        )
        for label, numbers in dict(answers or {}).items():
            path = by_label.get(label)
            if path in unmapped:
                matcher.store_given(
                    path, int(numbers["season"]), [int(numbers["episode"])]
                )
        still = [labels[path] for path in unmapped if path not in matcher.mappings]
        if still:
            raise WorkflowError("No episode given for: " + ", ".join(still))

    for path, edit in given.items():
        matcher.mappings[path]["episode_title_override"] = edit.get("title")
    # refused at once in a draft; a run is left to its rename to stop it
    problem = _overlap_problem(run.matching) if run.draft else None
    if problem:
        raise WorkflowError(problem)

    media_input.series_episode_map = dict(matcher.mappings)
    media_input.series_episode_format = series_format
    missing = describe_missing_upload_fields(build_series_release_info(media_input))
    if missing:
        raise WorkflowError(missing)
    run.log(f"Matched {len(files)} file(s) to episodes")
    run.note(*pack_notes(matcher.mappings, labels))


# --------------------------------------------------------------------------
# rename
# --------------------------------------------------------------------------
def _check_release_names(run: Run, names: Sequence[str]) -> None:
    """Apply the plugins' name rules before anything is renamed.

    A rule that blocks fails the run. One that warns is asked, and a run
    told not to go on fails the same way.
    """
    issues = release_name_issues(run.config, run.context, names)
    blocked = blocking_issues(issues)
    if blocked:
        raise WorkflowError("Release name not allowed:\n" + "\n".join(blocked))
    warned = warning_issues(issues)
    if warned and not run.decide(
        Decision(
            DecisionKind.RELEASE_NAME,
            "\n".join(warned) + "\nContinue with this name?",
            context={"warnings": warned},
        )
    ):
        raise WorkflowError("Release name declined:\n" + "\n".join(warned))


@dataclass(frozen=True, slots=True)
class _PlannedRename:
    """What the rename stage worked out, before anything is changed."""

    plan: RenamePlan | None
    """What moves, or None when every name stays."""
    commit: Callable[[], None]
    """Records the names' choices on the run, for its titles and NFOs."""
    choices: RenameChoices
    detected: RenameChoices
    """The choices before the request had its say."""
    names: tuple[str, ...] = ()
    """The release's new name; for a series, its folders' and episodes'."""
    claims: tuple[EpisodeClaimRow, ...] = ()
    """Each episode's own claims, for a series."""


@dataclass(frozen=True, slots=True)
class ScreenshotChoice:
    """The generated screenshots and which were picked (0-based)."""

    output_directory: Path
    groups: list[list[Path]]
    automatic: list[int]
    picks: list[int]
    comparison: bool


def _rename_moves(plan: RenamePlan) -> tuple[dict[Path, Path], str]:
    """What `plan` moves, and what those are called."""
    # a plan with no files is a disc folder: only the folder is renamed
    if plan.file_targets:
        return plan.file_targets, "file(s)"
    return plan.directory_targets, "folder(s)"


def _rename_agreed(run: Run, plan: RenamePlan) -> bool:
    if run.request.rename or run.draft:
        return True
    targets, what = _rename_moves(plan)
    when = " once the upload is approved" if run.request.review else ""
    if run.decide(
        Decision(
            DecisionKind.RENAME,
            f"Rename {len(targets)} {what}{when}?"
            if plan.link_folder is None
            else f"Make hard links with the new names{when}?",
            hint="pass --rename to confirm, or --no-rename to skip renaming",
            context={"files": {str(src): str(trg) for src, trg in targets.items()}},
        )
    ):
        return True
    run.log(f"Rename declined; {what} keep their names", LogLevel.WARNING)
    return False


EARLIER_NAMES = "names_before_rename"
"""In the shared data: the names each file had before it was renamed, by its
path now. A release may have been sent to the seeding machine under them."""


def _keep_earlier_names(run: Run, plan: RenamePlan) -> dict[str, list[str]]:
    """The names the plan's files have now, to be kept once it is carried out."""
    known = run.context.shared_data.dynamic_data.get(EARLIER_NAMES) or {}
    if plan.input_path is None:
        return known
    return {
        str(plan.final_path(path)): [str(name), *known.get(str(path), ())]
        for path, name in release_files(plan.input_path).items()
    }


def _execute_rename(run: Run, plan: RenamePlan) -> None:
    """Rename the files on disk and point the run at them."""
    media_input = run.context.media_input
    targets, what = _rename_moves(plan)
    # a mounted image cannot be renamed; it is mounted again just below
    media_input.unmount_disc_images()
    linked = plan.link_folder is not None
    earlier_names = _keep_earlier_names(run, plan)
    result = link_release(plan) if linked else RenameExecutor.execute(plan)
    if result.path_mapping or result.updated_input_path != media_input.input_path:
        media_input.apply_rename_mapping(result.path_mapping, result.updated_input_path)
    if not result.success:
        if not result.rollback_complete and media_input.rename_plan is not None:
            # some names changed, so the held plan is wrong: plan it again
            media_input.rename_plan = None
            run.stage = Stage.RENAME
        raise WorkflowError(result.message or "The rename failed")
    media_input.rename_plan = None
    run.context.shared_data.dynamic_data[EARLIER_NAMES] = earlier_names
    media_input.require_existing_media_paths(include_comparison=True)
    if linked:
        run.log(f"Made hard links with the new names in {plan.link_folder}")
    else:
        run.log(f"Renamed {len(targets)} {what}")


def _check_held_rename(run: Run) -> None:
    """Fail now if the held rename could not be carried out after a review."""
    plan = run.context.media_input.rename_plan
    if plan is None:
        return
    if plan.link_folder is not None:
        if problem := link_problem(plan):
            raise WorkflowError(f"The hard links could not be made: {problem}")
    elif problem := RenameExecutor.problem(plan):
        raise WorkflowError(f"The files could not be renamed: {problem}")


def look_up_scene(run: Run) -> SceneRelease | None:
    """The scene release this is, if the profile asks for that. What was found
    is kept with the release, for the trackers that are told."""
    context = run.context
    context.shared_data.dynamic_data.pop(SCENE_RELEASE, None)
    if not run.settings.general.check_scene:
        return None
    name = release_name(context)
    scene: SceneRelease | None = None
    unanswered: SrrdbError | NgpreError | None = None
    try:
        scene = find_scene_release(name)
    except SrrdbError as error:
        unanswered = error
    if scene is None:
        try:
            scene = find_ngpre_release(name)
        except NgpreError as error:
            unanswered = unanswered or error
    if scene is None and unanswered is not None:
        run.log(f"{unanswered}, so it is not known if this is a scene release")
        return None
    context.shared_data.dynamic_data[SCENE_RELEASE] = scene.name if scene else ""
    return scene


def note_release(run: Run, edition: str, *, renamed: bool) -> None:
    """Look at the release's length and whether the scene made it."""
    context = run.context
    if context.media_search.media_type is not MediaType.SERIES:
        if note := runtime_note(context, edition):
            run.note(note)
    if (scene := look_up_scene(run)) is not None:
        run.note(
            f"This is a scene release: {scene.name}. "
            + (
                "Many trackers want those under their own name, and it is renamed"
                if renamed
                else "It keeps its name"
            )
        )


def rename(run: Run) -> None:
    media_input = run.context.media_input
    media_input.rename_plan = None  # from an earlier pass through this stage
    planned = run.renaming = plan_rename(run)
    plan = planned.plan
    note_release(run, planned.choices.edition, renamed=plan is not None)
    if plan is not None and run.settings.general.link_folder is not None:
        plan = replace(plan, link_folder=run.settings.general.link_folder)
    if plan is not None and _rename_agreed(run, plan):
        targets, what = _rename_moves(plan)
        if run.request.dry_run:
            for src, trg in targets.items():
                run.log(
                    f"Would rename {src} -> {trg}"
                    if plan.link_folder is None
                    else f"Would link {src} -> {plan.final_path(src)}"
                )
        elif run.request.review:
            media_input.rename_plan = plan
            _check_held_rename(run)
            how = "renamed" if plan.link_folder is None else "hard linked"
            run.log(f"{len(targets)} {what} will be {how} once the upload is approved")
        else:
            _execute_rename(run, plan)
    planned.commit()


def _episode_claims(
    run: Run, detected: RenameChoices, choices: RenameChoices
) -> list[EpisodeClaimRow]:
    """Each episode's claims, with the request's say on them."""
    context, given = run.context, run.request.rename_choices
    labels = file_labels(context.media_input.file_list)
    edits = {
        path: dict(run.request.episode_claims.get(label) or {})
        for path, label in labels.items()
    }
    if len(edits) == 1:
        # a lone episode is the release, so what is set for one is for both
        (own,) = edits.values()
        for claim in PER_FILE_CLAIM_KEYS & given.keys():
            value = getattr(choices, claim)
            if isinstance(value, bool):
                value = claim.upper() if value else ""
            own.setdefault(claim, value)
    return episode_claim_rows(
        context, run.settings, edits, choices.quality, (detected, choices)
    )


def plan_rename(run: Run) -> _PlannedRename:
    """Work out the release's names, holding them to the plugins' rules."""
    context, settings = run.context, run.settings
    media_input = context.media_input
    is_series = context.media_search.media_type is MediaType.SERIES

    detected = (
        detect_series_choices(context, settings)
        if is_series
        else detect_movie_choices(context, settings)
    )
    try:
        choices = with_choices(detected, run.request.rename_choices)
    except ValueError as error:
        raise WorkflowError(str(error)) from error
    tokens = rename_override_tokens(choices) | dict(run.request.token_overrides)
    problem = quality_problem(choices.quality, media_input)
    if problem:
        raise WorkflowError(problem)

    if is_series:
        series_backend = RenameEncodeSeriesBackEnd(
            context.flat_filters, context.custom_edition_info, context.custom_cut_names
        )
        series_backend.override_tokens = tokens
        claims = _episode_claims(run, detected, choices)
        by_file = {row.file: row.claims for row in claims}
        try:
            targets = build_series_rename(
                context,
                settings,
                series_backend,
                token=run.request.filename_token or episode_token(context, settings),
                episode_claims=lambda path: by_file.get(path, {}),
            )
        except SeriesRenameError as error:
            raise WorkflowError(str(error)) from error
        for path in targets.failed:
            run.log(f"No name could be generated for {path.name}", LogLevel.WARNING)
        names = series_release_names(media_input, targets)
        _check_release_names(run, names)
        plan = (
            None
            if targets.is_empty
            else RenamePlan.build(
                targets.files,
                media_input.input_path,
                directory_targets=targets.directories,
            )
        )
        return _PlannedRename(
            plan,
            lambda: commit_series_rename(context, choices, tokens),
            choices,
            detected,
            tuple(names),
            tuple(claims),
        )

    def commit_as(name: str) -> Callable[[], None]:
        return lambda: commit_movie_rename(context, choices, tokens, name)

    if media_input.is_disc() and not settings.disc.rename_root_folder:
        # the choices still feed the titles and the NFO; the disc is left alone
        run.log("Full disc: nothing on it is renamed")
        name = media_input.release_name()
        _check_release_names(run, [name])
        return _PlannedRename(None, commit_as(name), choices, detected, (name,))

    backend = RenameEncodeBackEnd(
        context.flat_filters, context.custom_edition_info, context.custom_cut_names
    )
    backend.override_tokens = tokens
    rendered = render_movie_name(context, settings, backend, run.request.filename_token)
    if rendered is None:
        raise WorkflowError("No filename could be generated from the token template")
    output_name = str(rendered.with_suffix(""))
    problems = movie_name_problems(output_name, media_input.file_list[0])
    if problems:
        raise WorkflowError(problems[0])
    _check_release_names(run, [output_name])
    if media_input.is_disc():
        # only the root folder or the image: renaming anything inside breaks
        # the disc
        plan = disc_rename_plan(media_input, output_name)
    else:
        rename_map = movie_rename_map(media_input, output_name)
        plan = (
            RenamePlan.build(rename_map, media_input.input_path) if rename_map else None
        )
    return _PlannedRename(
        plan, commit_as(output_name), choices, detected, (output_name,)
    )


# --------------------------------------------------------------------------
# screenshots
# --------------------------------------------------------------------------
_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg"}


def screenshot_dir_images(folder: Path) -> list[Path]:
    """The screenshots a `--screenshot-dir` folder holds, in name order."""
    folder = folder.expanduser()
    if not folder.is_dir():
        raise WorkflowError(f"Screenshot folder does not exist: {folder}")
    images = sorted(
        path for path in folder.iterdir() if path.suffix.lower() in _IMAGE_SUFFIXES
    )
    if not images:
        raise WorkflowError(f"No images found in {folder}")
    return images


def pasted_images(text: str) -> list[ImageUploadData]:
    """The images `text` links to, in its order."""
    images = extract_images_from_str(text)[2]
    if not images:
        raise WorkflowError(
            "No image links found in what was pasted. Links to .png and .jpg "
            "images are used, alone or as BBCode or HTML"
        )
    return images


def _check_own_pairs(run: Run, count: int) -> None:
    if run.request.own_comparison and count % 2:
        raise WorkflowError(
            f"A comparison takes a source and an encode image for each frame, "
            f"but there are {count} images"
        )


def _settle_early_dupes(run: Run) -> None:
    """Look for duplicates before the slow work of a run that is reviewed.

    The review checks again and shows what each tracker has; this only saves
    making screenshots for a release every tracker already has.
    """
    request = run.request
    if (
        run.draft  # looked for with its trackers
        or not request.review
        or request.dry_run
    ):
        return
    trackers = resolve_trackers(run)
    objections = find_objections(run, trackers, dupes=not request.skip_dupe_check)
    ask_if_all_held(run, trackers, objections)


def ask_if_all_held(
    run: Run, trackers: list[TrackerSelection], dupes: DupeCheckResult
) -> None:
    """Ask whether to go on when every tracker may already have the release or
    bans its group."""
    for name in dupes.found:
        run.log(f"{name} may already have this release", LogLevel.WARNING)
    held = {*dupes.found, *dupes.banned}
    unattended = run.request.mode is AutomationMode.UNATTENDED
    if len(held) < len(trackers) or unattended:
        return
    one = len(trackers) == 1
    reasons = [
        *(["may already have this release"] if dupes.found else []),
        *(["bans the release's group"] if dupes.banned else []),
    ]
    what = (
        f"{trackers[0] if one else 'Every tracker'} "
        f"{(' and ' if one else ' or ').join(reasons)}"
    )
    decision = Decision(
        DecisionKind.DUPES_FOUND,
        f"{what}. Go on to the review anyway?",
        hint="leave those trackers out"
        if dupes.banned
        else "pass --skip-dupe-check to upload without checking",
        context={
            "matches": [
                f"{name}: {getattr(item, 'name', None) or item}"
                for name in dupes.found
                for item in dupes.matches.get(name, [])
            ]
            + list(dupes.banned.values())
        },
    )
    if not run.decide(decision):
        raise WorkflowError(f"Stopped: {what}")


def screenshots(run: Run) -> None:
    shared = run.context.shared_data
    if run.request.screenshot_urls:
        pasted = pasted_images(run.request.screenshot_urls)
        _check_own_pairs(run, len(pasted))
        shared.url_data[:] = pasted
        shared.loaded_images = None
        shared.generated_images = False
        shared.is_comparison_images = run.request.own_comparison
        run.log(f"Using {len(pasted)} screenshot(s) that are online already")
        return
    chosen_dir = run.request.screenshot_dir
    if chosen_dir is not None:
        images = screenshot_dir_images(chosen_dir)
        _check_own_pairs(run, len(images))
        shared.loaded_images = images
        shared.generated_images = False
        shared.is_comparison_images = run.request.own_comparison
        run.log(f"Using {len(images)} screenshot(s) from {chosen_dir}")
        return

    plan = _plan_screenshots(run)
    # Reviewing needs real images, so an interactive dry run that asks to
    # review generates them; they are still never uploaded. A safe-mode dry
    # run could only stop at the pick with no job to answer it in.
    if run.request.dry_run and not (
        run.request.review_screenshots
        and run.request.mode is AutomationMode.INTERACTIVE
    ):
        run.log(f"Would generate {plan.total_images} screenshot(s) ({plan.mode})")
        return

    groups = _generate_screenshots(run, plan)
    picks = _pick_screenshots(run, plan, groups)
    images = move_to_selected(plan.output_directory, [groups[i] for i in picks])
    shared.loaded_images = images
    shared.generated_images = True
    shared.is_comparison_images = plan.is_comparison


def comparison_crop(run: Run) -> dict[str, Any] | None:
    """How a comparison's source is cropped, for a page to show and change.
    None when there is nothing to crop: no comparison, or both of a size."""
    pair = run.context.media_input.comparison_pair
    mediainfo = run.context.media_input.file_list_mediainfo
    if pair is None or not mediainfo:
        return None
    source, encode = mediainfo[pair.source], mediainfo[pair.media]
    if not run.request.crop and compare_resolutions(source, encode):
        return None
    found, script = resolve_crop(run.context, run.settings)
    values, by = tuple(run.request.crop), "given"
    if not values:
        by = "none"
        if found is CropSource.SCRIPT and script and script.crop_values:
            values, by = tuple(script.crop_values), "script"
        elif found is CropSource.MANUAL:
            by = "manual"
        elif run.settings.screenshots.crop_mode is Cropping.AUTO:
            by = "auto"
    return {
        "by": by,
        "values": list(values),
        "source": [
            int(source.video_tracks[0].width),
            int(source.video_tracks[0].height),
        ],
        "encode": [
            int(encode.video_tracks[0].width),
            int(encode.video_tracks[0].height),
        ],
    }


def _crop(run: Run) -> tuple[ScriptValues | None, Cropping | None]:
    """The crop of a comparison, and the crop mode it needs instead of the
    profile's."""
    source, script_values = resolve_crop(run.context, run.settings)
    if run.request.crop:
        given = CropValues(*run.request.crop)
        if not any(given):
            return None, Cropping.DISABLED
        resize = script_values.advanced_resize if script_values else None
        return ScriptValues(given, resize), Cropping.MANUAL
    if source is CropSource.MANUAL:
        if run.draft:
            raise WorkflowError(
                "The source and the encode differ in size, and this profile has "
                "the crop entered by hand. Enter what to cut off the source"
            )
        run.log(
            "This profile has the crop entered by hand, which the web UI asks "
            "for; generating without one (pass --script to crop from the encode's script)",
            LogLevel.WARNING,
        )
    return script_values, None


def _plan_screenshots(run: Run) -> ScreenshotPlan:
    settings = run.settings
    script_values, crop_mode = _crop(run)
    # No viewer here: an advanced comparison is checked for sync by FrameForge
    # (below), and the images are chosen automatically or from the review page.
    plan = plan_screenshots(
        run.context,
        settings,
        script_values=script_values,
        re_sync=run.request.re_sync,
        auto_accept=True,
    )
    if crop_mode is not None:
        plan = replace(plan, crop_mode=crop_mode)
    if run.request.review_screenshots or run.draft:
        # a reviewer needs more to choose from than will be used
        plan = replace(
            plan, total_images=max(plan.total_images, settings.screenshots.count)
        )
    if run.request.screenshot_count:
        plan = replace(plan, total_images=run.request.screenshot_count)
    return _meet_minimum(run, plan)


def _generate_screenshots(run: Run, plan: ScreenshotPlan) -> list[list[Path]]:
    """The generated images: one per group, or a source/encode pair."""
    if already_generated(plan) and not run.fresh_screenshots:
        # resumed after a question about these very images: keep them
        run.log("Using the screenshots generated before the run stopped")
        restore_candidates(plan.output_directory)
    else:
        _settle_early_dupes(run)
        forget_generated(plan)
        run.log(f"Generating {plan.total_images} screenshot(s) ({plan.mode})")
        code = generate_screenshots(plan, run.images_backend, _ProgressSignal(run))
        if code != 0:
            raise WorkflowError(f"Screenshot generation failed ({code})")
        mark_generated(plan)

    groups = screenshot_groups(plan.output_directory, comparison=plan.is_comparison)
    if not groups:
        # nothing to pick from or upload; asking would be a question with no answer
        raise WorkflowError(
            f"No screenshots were produced in {plan.output_directory / COMPARISON_DIR_NAME}"
        )
    return groups


def _pick_screenshots(
    run: Run, plan: ScreenshotPlan, groups: list[list[Path]]
) -> list[int]:
    """Which of `groups` to use (0-based), asking what has to be asked."""
    shots, comparison = run.settings.screenshots, plan.is_comparison
    automatic = auto_picks(
        len(groups), comparison=comparison, maximum=shots.max_required_selected
    )
    unsynced = sync_confirmed(plan) is False
    page = (
        write_review_page(
            plan.output_directory,
            groups,
            comparison=comparison,
            automatic=automatic,
            minimum=shots.min_required_selected,
            maximum=shots.max_required_selected,
            title=run.context.media_input.require_first_file().name,
            sync_images=(
                sorted((plan.output_directory / SYNC_DIR_NAME).rglob("*.png"))
                if unsynced
                else ()
            ),
            labels=(shots.comparison_source_name, shots.comparison_encode_name),
        )
        if run.request.review_screenshots and not run.draft
        else None
    )

    if unsynced:
        where = page or plan.output_directory / SYNC_DIR_NAME
        if not run.decide(
            Decision(
                DecisionKind.SCREENSHOTS,
                "FrameForge could not confirm that the source and encode are in "
                f"sync; check the images in {where}. Use the comparison anyway?",
                subject="sync",
                hint="check the images, then pass --answer screenshots:sync=yes",
                context={"images": str(where)},
            )
        ):
            raise WorkflowError("Comparison sync not confirmed")

    picks = automatic
    if page is not None:
        picks = _reviewed_picks(run, page, groups, automatic, comparison)
    elif run.request.picks:
        picks = _requested_picks(run, len(groups), comparison)

    size = 2 if comparison else 1
    minimum = shots.min_required_selected
    if minimum and len(picks) * size < minimum:
        if not run.decide(
            Decision(
                DecisionKind.SCREENSHOTS,
                f"Only {len(picks) * size} screenshot(s) were produced; this "
                f"profile requires {minimum}. Continue anyway?",
                subject="count",
                hint="pass --answer screenshots:count=yes",
            )
        ):
            raise WorkflowError("Not enough screenshots")
    run.shots = ScreenshotChoice(
        plan.output_directory, groups, automatic, picks, comparison
    )
    return picks


def _meet_minimum(run: Run, plan: ScreenshotPlan) -> ScreenshotPlan:
    """`plan`, generating at least as many images as the profile requires.

    A count below the minimum could only ever end at the "not enough
    screenshots" question, so it is raised rather than asked about.
    """
    minimum = run.settings.screenshots.min_required_selected
    size = 2 if plan.is_comparison else 1
    needed = -(-minimum // size) if minimum else 0
    if plan.total_images >= needed:
        return plan
    run.log(
        f"Generating {needed} rather than {plan.total_images}: this profile needs "
        f"at least {minimum} screenshot image(s)",
        LogLevel.WARNING,
    )
    return replace(plan, total_images=needed)


def _requested_picks(run: Run, total: int, comparison: bool) -> list[int]:
    """The groups the request picks (0-based)."""
    shots = run.settings.screenshots
    try:
        picks = parse_picks(list(run.request.picks), total) or []
    except ValueError as error:
        raise WorkflowError(str(error)) from error
    problem = pick_problem(
        len(picks),
        comparison=comparison,
        # too few is asked about, as it is for the automatic selection
        minimum=0,
        maximum=shots.max_required_selected,
    )
    if problem:
        raise WorkflowError(problem)
    return picks


def _reviewed_picks(
    run: Run,
    page: Path,
    groups: list[list[Path]],
    automatic: list[int],
    comparison: bool,
) -> list[int]:
    """The groups a person picked on the review page (0-based)."""
    shots = run.settings.screenshots
    answer = run.decide(
        Decision(
            DecisionKind.SCREENSHOT_PICK,
            f"Pick the screenshots to use from {page}: their numbers (e.g. "
            f"1,4,7), or auto for the {len(automatic)} ticked there.",
            default=AUTO,
            hint="pass --answer screenshot_pick=1,4,7 (or auto)",
            context={
                "review_page": str(page),
                "candidates": len(groups),
                # each candidate's image files, so an interface can show them
                # without reading the page
                "images": [[str(image) for image in group] for group in groups],
                "automatic": [index + 1 for index in automatic],
                "comparison": comparison,
                "minimum": shots.min_required_selected,
                "maximum": shots.max_required_selected,
            },
        )
    )
    resume = "; resume the job with --answer screenshot_pick=NUMBERS once fixed"
    try:
        picks = parse_picks(answer, len(groups))
    except ValueError as error:
        raise WorkflowError(f"{error}{resume}") from error
    if picks is None:
        return automatic
    problem = pick_problem(
        len(picks),
        comparison=comparison,
        minimum=shots.min_required_selected,
        maximum=shots.max_required_selected,
    )
    if problem:
        raise WorkflowError(f"{problem}{resume}")
    return picks


# --------------------------------------------------------------------------
# trackers
# --------------------------------------------------------------------------
def resolve_trackers(run: Run) -> list[TrackerSelection]:
    """The trackers named in the request. Never inferred from the profile."""
    if not run.request.trackers:
        raise WorkflowError("No trackers were named for this release")
    trackers = run.settings.trackers
    chosen, unknown = resolve_tracker_names(
        run.request.trackers, trackers.by_selection(), trackers.order
    )
    if unknown:
        raise WorkflowError(f"Unknown tracker {unknown[0]!r}")
    return chosen


def choose_trackers(run: Run) -> None:
    choose_image_hosts(run, check_trackers(run))


def unsuited_trackers(
    run: Run, trackers: list[TrackerSelection]
) -> dict[TrackerSelection, str]:
    """Those of `trackers` that do not take this kind of release, with why."""
    context = run.context
    discs = context.media_input.discs
    disc_type = discs[0].disc_type if discs else None
    image = bool(discs) and discs[0].is_image
    unsuited: dict[TrackerSelection, str] = {}
    if disc_type is not None:
        for tracker in disc_unsupported_trackers(trackers, disc_type, image=image):
            unsuited[tracker] = disc_refusal(tracker, disc_type, image=image)
    for tracker in series_unsupported_trackers(
        trackers, context.media_search.media_type
    ):
        unsuited[tracker] = f"{tracker} does not take series."
    return unsuited


def check_trackers(run: Run) -> list[TrackerSelection]:
    """The run's trackers, held to what each of them takes and needs. One that
    does not take this kind of release is left out of this run only: the
    request keeps it. Raises when that leaves none."""
    context = run.context
    trackers = resolve_trackers(run)
    _refuse_settled(run, trackers)

    unsuited = unsuited_trackers(run, trackers)
    trackers = [tracker for tracker in trackers if tracker not in unsuited]
    if not trackers:
        raise WorkflowError("\n".join(unsuited.values()))
    for reason in unsuited.values():
        run.log(f"Left out of this upload: {reason}", LogLevel.WARNING)
    check_templates(run, trackers)
    warning = multi_season_pack_warning(trackers, context)
    if warning and not run.decide(
        Decision(DecisionKind.MULTI_SEASON_PACK, f"{warning} Continue?")
    ):
        raise WorkflowError(warning)

    context.shared_data.selected_trackers = trackers
    return trackers


def _refuse_settled(run: Run, trackers: list[TrackerSelection]) -> None:
    """An uploaded release never goes to a tracker again that has it, or may."""
    context = run.context
    for settled, reason in (
        (context.loaded_uploaded_trackers, "This release is already on"),
        (
            context.loaded_uncertain_trackers,
            "Its upload could not be confirmed either way, which has to be settled "
            "first, on",
        ),
    ):
        if again := [str(tracker) for tracker in trackers if tracker in settled]:
            raise WorkflowError(f"{reason}: {', '.join(again)}")


def check_templates(run: Run, trackers: list[TrackerSelection]) -> None:
    """Refuse a tracker the profile cannot upload to, or has no NFO for."""
    by_selection = with_templates(
        run.settings.trackers.by_selection(), run.request.templates()
    )
    problems = tracker_profile_problems(
        trackers, by_selection, TemplateSelectorBackEnd()
    )
    if problems:
        raise WorkflowError("\n".join(problems))
    missing = missing_nfo_templates(trackers, by_selection)
    if missing:
        raise WorkflowError(
            "No NFO template is assigned to: " + ", ".join(map(str, missing))
        )


def choose_image_hosts(run: Run, trackers: list[TrackerSelection]) -> None:
    """Where each tracker's screenshots go. Needs the screenshots: a release
    without any goes to no host."""
    context = run.context
    try:
        hosts, notes = default_image_hosts(
            context,
            run.settings,
            run.config.plugin_manager,
            trackers,
            preferred=run.request.image_host,
        )
        online = bool(context.shared_data.url_data)
        if context.shared_data.loaded_images or online:
            available = available_image_hosts(run.settings, run.config.plugin_manager)
            for tracker in trackers:
                if name := run.request.tracker_hosts.get(tracker.name):
                    hosts[tracker] = ImageUploadFromTo(
                        ImageSource.URLS if online else ImageSource.IMAGES,
                        find_image_host(name, available),
                    )
    except ValueError as error:
        raise WorkflowError(str(error)) from error
    context.shared_data.tracker_image_hosts = hosts
    for note in notes:
        if any(
            tracker.name in run.request.tracker_hosts
            and note.startswith(f"{tracker}: ")
            for tracker in trackers
        ):
            continue
        run.log(f"No screenshots will be uploaded for {note}", LogLevel.WARNING)


def pre_upload(run: Run) -> None:
    """Nothing to settle headlessly: templates were checked with the trackers."""
    del run


# --------------------------------------------------------------------------
# process
# --------------------------------------------------------------------------
def find_dupes(run: Run, trackers: list[TrackerSelection]) -> DupeCheckResult:
    with planned_names(run.context.media_input):
        result = asyncio.run(check_dupes(run.process_backend, run.context, trackers))
    if result.failure:
        run.log(f"Duplicate check failed: {result.failure}", LogLevel.ERROR)
    return result


def find_objections(
    run: Run, trackers: list[TrackerSelection], *, dupes: bool
) -> DupeCheckResult:
    """What there is against uploading to each of `trackers`: a group it does
    not take and, with `dupes`, a release it may have already."""
    result = find_dupes(run, trackers) if dupes else DupeCheckResult()
    with planned_names(run.context.media_input):
        banned = banned_groups(trackers, run.settings, run.context)
    return replace(result, banned=banned)


@dataclass(frozen=True, slots=True)
class ClaimQuery:
    """What an Enc0re site is asked about."""

    name: str
    media_type: MediaType
    tmdb_id: str


def claim_query(run: Run) -> ClaimQuery | None:
    """What to ask the Enc0re sites; None when it is not known on TMDB."""
    search = run.context.media_search
    tmdb_id = str(search.tmdb_id or "").strip()
    if search.media_type is None or not tmdb_id.isdecimal():
        return None
    with planned_names(run.context.media_input):
        name = release_name(run.context)
    return ClaimQuery(name, search.media_type, tmdb_id)


def check_claims(
    run: Run,
) -> list[tuple[enc0re_client.Enc0re, enc0re_client.Standing]]:
    """Ask each Enc0re site who has claimed the release, and whoever runs this
    whether to go on when it is somebody else. A site that does not answer
    stops nothing. Returns what is to be claimed or renewed."""
    sites = enc0re_client.sites_of(run.settings)
    query = claim_query(run) if sites else None
    if query is None:
        return []
    wanted = []
    for site in sites:
        try:
            standing = site.standing(
                query.name,
                query.media_type,
                query.tmdb_id,
                run.settings.general.timeout,
            )
        except enc0re_client.Enc0reError as error:
            run.log(f"{error}, so its claims were not looked at", LogLevel.WARNING)
            continue
        held = standing.claim
        if standing.problem:
            run.log(f"Nothing to claim on {site.name}: {standing.problem}")
        elif held is not None and not held.mine:
            until = enc0re_client.day(held.expires)
            asked = Decision(
                DecisionKind.CLAIMED,
                f"{held.member} has claimed {standing.name} on {site.name}"
                f"{f' until {until}' if until else ''}. Upload anyway?",
                subject=site.name,
            )
            if not run.decide(asked):
                raise WorkflowError(
                    f"Stopped: {held.member} has claimed it on {site.name}"
                )
        elif site.claims_uploads:
            wanted.append((site, standing))
    return wanted


def claim_release(
    run: Run, wanted: list[tuple[enc0re_client.Enc0re, enc0re_client.Standing]]
) -> None:
    """Claim the release for the member, or renew the claim they have. What
    the site will not do, or wants to be asked about, is only said."""
    timeout = run.settings.general.timeout
    for site, standing in wanted:
        try:
            if standing.claim is not None:
                if standing.claim.expires:
                    site.renew(standing.claim.claim_id, timeout)
                    run.log(f"Renewed your claim on {site.name}")
            elif standing.blocked or standing.warnings:
                why = standing.blocked or " ".join(standing.warnings)
                run.log(f"Not claimed on {site.name}: {why}", LogLevel.WARNING)
            else:
                site.claim(standing, timeout)
                run.log(f"Claimed {standing.name} on {site.name}")
        except enc0re_client.Enc0reError as error:
            run.log(f"Not claimed: {error}", LogLevel.WARNING)


def _settled(run: Run, tracker: TrackerSelection, result: DupeCheckResult) -> bool:
    """Whether `tracker` goes ahead, asking about anything against it."""
    asked = (banned_decision(tracker, result), dupe_decision(tracker, result))
    return all(run.decide(decision) for decision in asked if decision is not None)


def _settle_dupes(
    run: Run, trackers: list[TrackerSelection], result: DupeCheckResult
) -> list[TrackerSelection]:
    """The trackers still going ahead once possible duplicates are settled."""
    keep: list[TrackerSelection] = []
    for tracker in trackers:
        if _settled(run, tracker, result):
            keep.append(tracker)
        else:
            run.log(f"Skipping {tracker}", LogLevel.WARNING)
            run.outcomes[tracker] = TrackerRunOutcome.SKIPPED
    return keep


def render_review(
    run: Run, trackers: list[TrackerSelection]
) -> tuple[
    dict[TrackerSelection, dict[str, str | None]],
    dict[TrackerSelection, dict[int, ImageUploadData]],
]:
    """Each tracker's title and NFO as they would be uploaded, but with
    stand-in links to its screenshots, and those stand-ins. Sends nothing."""
    context, backend = run.context, run.process_backend
    _check_held_rename(run)
    run.log("Working out the titles and NFOs to review")
    images = backend.stand_in_images(context, trackers)
    wanted, homeless = backend.graphs_wanted(
        context,
        [t for t in trackers if t not in context.shared_data.tracker_release_data],
    )
    run.graphs, run.graph_problems = backend.make_graphs(
        context,
        {graph for graphs in wanted.values() for graph in graphs},
        lambda message, percent: run.progress(message, percent=percent),
    )
    if homeless:
        run.graph_problems.append(
            f"No graphs for {', '.join(map(str, homeless))}: they go where its "
            "screenshots go, and that is nowhere"
        )
    for problem in run.graph_problems:
        run.log(problem, LogLevel.WARNING)
    graphs = backend.stand_in_graphs(context, wanted, run.graphs)
    # both as `process_trackers` does first: the review must match the upload
    backend.template_selector_be.load_templates()
    with planned_names(context.media_input):
        backend._seed_claim_overrides(context)
        release_data = backend.render_release_data(
            context,
            trackers,
            images,
            context.shared_data.prompt_token_answers,
            graphs,
        )
    return release_data, images


def render_template(
    run: Run, tracker: TrackerSelection, text: str, answers: Mapping[str, str]
) -> str:
    """The NFO `tracker` would get if its template were `text`. Sends nothing."""
    context, backend = run.context, run.process_backend
    images = backend.stand_in_images(context, [tracker])
    wanted, _homeless = backend.graphs_wanted(context, [tracker], text)
    media = context.media_input.primary_media_file() if wanted else None
    info = context.media_input.get_mediainfo(media) if media else None
    # none is made for this: it is asked for with every key pressed
    graphs = backend.stand_in_graphs(
        context, wanted, [g for g in Graph if has(g, info)]
    )
    with planned_names(context.media_input):
        backend._seed_claim_overrides(context)
        rendered = backend.render_release_data(
            context, [tracker], images, answers, graphs, template_text=text
        )
    return rendered[tracker]["nfo"] or ""


def _review(
    run: Run, trackers: list[TrackerSelection], dupes: DupeCheckResult
) -> tuple[list[TrackerSelection], dict[TrackerSelection, str]]:
    """Put what is about to be sent to a person, before any of it is.

    Returns the trackers to go ahead with and the NFOs that were changed.
    """
    context, shared = run.context, run.context.shared_data
    release_data, images = render_review(run, trackers)
    edits: dict[TrackerSelection, str] = {}
    for tracker in trackers:
        earlier = run.earlier_nfos.get(tracker.name)
        # an NFO kept with the job already has its changes in it
        if earlier is not None and tracker not in shared.tracker_release_data:
            edits[tracker] = earlier
            release_data[tracker] = {**release_data[tracker], "nfo": earlier}
    answer = run.decide(
        overview_decision(
            release_data,
            dupes=dupes,
            images=images,
            hosts=shared.tracker_image_hosts,
            screenshots=sorted(shared.loaded_images or ()),
            comparison=shared.is_comparison_images,
            rename_plan=context.media_input.rename_plan,
        )
    )
    for name, text in answer["nfos"].items():
        edits[TrackerSelection[name]] = text
    keep = [
        tracker
        for tracker in trackers
        if tracker.name in answer["trackers"] and _dupe_was_seen(run, tracker, dupes)
    ]
    for tracker in trackers:
        if tracker not in keep:
            run.log(f"Skipping {tracker}", LogLevel.WARNING)
            run.outcomes[tracker] = TrackerRunOutcome.SKIPPED
        elif not dupes.clears(tracker):
            run.log(
                f"Uploading to {tracker} past its warning, as reviewed",
                LogLevel.WARNING,
            )
    return keep, {tracker: edits[tracker] for tracker in keep if tracker in edits}


def _dupe_was_seen(run: Run, tracker: TrackerSelection, dupes: DupeCheckResult) -> bool:
    """Whether `tracker` may go ahead: asked when a draft was approved before
    its possible duplicate was found."""
    if run.seen_dupes is None or str(tracker) in run.seen_dupes:
        return True
    return _settled(run, tracker, dupes)


def _narrow(run: Run, trackers: list[TrackerSelection]) -> None:
    """Leave only `trackers` in the run."""
    shared = run.context.shared_data
    shared.tracker_image_hosts = {
        tracker: shared.tracker_image_hosts[tracker] for tracker in trackers
    }


def upload(run: Run) -> None:
    context, request = run.context, run.request
    shared = context.shared_data
    # Selected trackers only: a saved job keeps per-tracker state for trackers
    # it must never send to again (one that may already have the release), and
    # `selected_trackers` is what leaves them out.
    trackers = [
        tracker
        for tracker in shared.selected_trackers or ()
        if tracker in shared.tracker_image_hosts
    ]

    _refuse_settled(run, trackers)
    if request.dry_run:
        run.log("Dry run: stopping before anything is uploaded")
        return

    claims = check_claims(run)
    dupes = find_objections(run, trackers, dupes=not request.skip_dupe_check)
    if not request.review:  # a review shows them instead
        trackers = _settle_dupes(run, trackers, dupes)
        _narrow(run, trackers)
    if not trackers:
        run.log("Nothing left to upload", LogLevel.WARNING)
        return

    run.process_backend.skip_injection = request.no_inject
    run.process_backend.upload_overrides = request.uploads()
    run.process_backend.tracker_options = request.tracker_options
    settle_notes(run, trackers)
    apply_overrides(run)

    nfo_edits: dict[TrackerSelection, str] = {}
    if request.review:
        trackers, nfo_edits = _review(run, trackers, dupes)
        _narrow(run, trackers)
        if not trackers:
            run.log("Nothing left to upload", LogLevel.WARNING)
            return

    claim_release(run, claims)
    _publish(run, trackers, nfo_edits)


def _settle_genres(run: Run, trackers: list[TrackerSelection]) -> None:
    """Ask for the genres of a film that TMDB lists none for, when it goes to a
    tracker that then needs them."""
    media = run.context.media_search
    given = run.context.shared_data.dynamic_data
    given.pop(TRACKER_GENRES, None)
    if (
        TrackerSelection.ANTHELION not in trackers
        or media.genres
        or (media.tmdb_data or {}).get("genres")
    ):
        return
    given[TRACKER_GENRES] = run.decide(
        Decision(
            DecisionKind.GENRES,
            f"TMDB lists no genres for this film, and {TrackerSelection.ANTHELION} "
            "needs at least one. Which are they?",
            options=GENRES,
            hint="pass --answer genres=drama,comedy",
            context={"minimum": 1},
        )
    )


ENCODE_LOG_FROM = "encode_log_from"
"""In the shared data: the job record the encode's log was taken from."""


def _settle_encode_logs(run: Run) -> None:
    """The encode's log: the one given, else the input plugin's, else the one in
    VideoForge's record of the job that made the file."""
    shared, media_input = run.context.shared_data, run.context.media_input
    shared.dynamic_data.pop(ENCODE_LOG_FROM, None)
    if run.request.encode_logs is not None:
        shared.encode_logs = run.request.encode_logs or None
        return
    if shared.encode_logs or media_input.discs:
        return
    pair = media_input.comparison_pair
    found = find_encode_log(media_input.file_list, pair.source if pair else None)
    if found:
        shared.encode_logs, record = found
        shared.dynamic_data[ENCODE_LOG_FROM] = str(record)
        run.log(f"The encode's log is from VideoForge's record {record}")


def settle_notes(run: Run, trackers: list[TrackerSelection]) -> None:
    """The release's notes, and the values its NFO templates ask for."""
    request, backend = run.request, run.process_backend
    shared = run.context.shared_data
    if request.release_notes:
        shared.release_notes = request.release_notes
    _settle_encode_logs(run)
    requests = request.requests()
    shared.dynamic_data[TRACKER_REQUESTS] = {
        tracker.name: number for tracker, number in requests.items()
    }
    for tracker in requests:
        if tracker not in trackers:
            run.log(
                f"This does not go to {tracker}, so no request is filled there",
                LogLevel.WARNING,
            )
    _settle_genres(run, trackers)
    shared.prompt_token_answers.update(request.prompt_tokens)
    unanswered = backend.unresolved_prompt_tokens(trackers, shared.prompt_token_answers)
    if unanswered:
        answers = run.decide(
            Decision(
                DecisionKind.PROMPT_TOKENS,
                "The NFO templates ask for: " + ", ".join(unanswered),
                hint="pass --token NAME=VALUE for each",
                context={"tokens": unanswered},
            )
        )
        shared.prompt_token_answers.update(
            {token: str(value) for token, value in dict(answers or {}).items()}
        )


def apply_overrides(run: Run) -> None:
    """Put the request's own values over the names' claims."""
    context, request = run.context, run.request
    media_input = context.media_input
    if save_path := (request.save_path or "").strip():
        context.torrent_client_options.save_path_overrides[
            TorrentClientSelection.QBITTORRENT
        ] = save_path
    reasons = {
        name: value
        for name, value in request.rename_choices.items()
        if name in ("repack_reason", "proper_reason") and value
    }
    if reasons:
        # recorded by the rename stage, but a saved job does not keep them
        is_series = context.media_search.media_type is MediaType.SERIES
        with planned_names(media_input):
            name = None if is_series else media_input.release_name()
        record_reasons(context, with_choices(RenameChoices(), reasons), name)
    if request.token_overrides:
        with planned_names(media_input):
            run.process_backend._seed_claim_overrides(context)
        context.shared_data.dynamic_data["override_tokens"] = dict(
            context.shared_data.dynamic_data.get("override_tokens") or {}
        ) | dict(request.token_overrides)


def _send(run: Run, trackers: list[TrackerSelection]) -> None:
    """Have the release where the torrent client looks for it, before any
    tracker gets it: a release that cannot be sent is not uploaded."""
    context, backend = run.context, run.process_backend
    by_selection = run.settings.trackers.by_selection()
    if run.request.no_inject or not any(
        backend.upload_overrides.get(tracker, by_selection[tracker].upload_enabled)
        for tracker in trackers
    ):
        return
    backend._seed_claim_overrides(context)
    try:
        place = destination(run.settings, context)
        if place is None:
            return
        run.log(f"Sending the release to {place.folder}")
        sent = send_release(
            context.media_input.require_input_path(),
            place,
            context.shared_data.dynamic_data.get(EARLIER_NAMES) or {},
            lambda text, percent: run.progress(text, percent=percent),
            run.stopping,
        )
    except (SendError, TrackerClientError, ProcessCancelled) as error:
        raise WorkflowError(str(error)) from error
    run.log(str(sent))


def _publish(
    run: Run,
    trackers: list[TrackerSelection],
    nfo_edits: Mapping[TrackerSelection, str],
) -> None:
    """Everything that changes or sends something, once all is settled."""
    context, request, backend = run.context, run.request, run.process_backend
    held = context.media_input.rename_plan
    if held is not None:
        _execute_rename(run, held)

    # a run that renames nothing has not looked yet
    if (
        TrackerSelection.ANTHELION in trackers
        and SCENE_RELEASE not in context.shared_data.dynamic_data
    ):
        look_up_scene(run)

    _send(run, trackers)

    tracker_data = run_tracker_data(context)
    for tracker in trackers:
        run.outcomes.setdefault(tracker, TrackerRunOutcome.NOT_ATTEMPTED)
        run.sink.emit(TrackerStatus(tracker.name, str(tracker)))

    def record(tracker: TrackerSelection, outcome: TrackerRunOutcome) -> None:
        run.outcomes[tracker] = outcome
        made = outcome is TrackerRunOutcome.UPLOAD_DISABLED
        run.sink.emit(
            TrackerStatus(
                tracker.name,
                str(tracker),
                outcome=outcome.name.lower(),
                folder=str(tracker_data[str(tracker)]["path"].parent) if made else "",
            )
        )

    def status(name: str, text: str) -> None:
        tracker = TrackerSelection(name)
        run.log(f"{tracker}: {text}")
        run.sink.emit(TrackerStatus(tracker.name, str(tracker), _plain(text)))

    # Only the latest progress is shown, so a replaced line carries the percentage
    # along; without it the bar would forget how far it was.
    last_percent: float | None = None

    def append_text(text: str) -> None:
        nonlocal last_percent
        last_percent = None  # a new line is new work
        run.log_html(text)

    def replace_last_line(text: str) -> None:
        run.progress(_plain(text), percent=last_percent)

    def set_percent(percent: float) -> None:
        nonlocal last_percent
        last_percent = percent
        run.progress("Processing", percent=percent)

    # Only a run somebody is following asks about a failure as it happens. Any
    # other fails the tracker, or the run, once the automatic retries are spent.
    live = (
        LiveQuestions(
            run.decide,
            lambda: sorted(
                available_image_hosts(run.settings, run.config.plugin_manager), key=str
            ),
        )
        if request.mode is AutomationMode.INTERACTIVE
        else None
    )
    backend.prompt_2fa = live.two_factor if live else None
    backend.confirm_trump = live.trump if live else None
    try:
        backend.process_trackers(
            process_dict=tracker_data,
            queued_status_update=status,
            queued_text_update=append_text,
            queued_text_update_replace_last_line=replace_last_line,
            progress_bar_cb=set_percent,
            caught_error=_ErrorSignal(run),
            context=context,
            upload_retry_cb=live.upload_retry if live else None,
            image_retry_cb=live.image_retry if live else None,
            run_outcome_cb=record,
            phase=RunPhase.FULL,
            nfo_edits=nfo_edits,
            stop_requested=run.stopping,
        )
    except ProcessCancelled as error:
        if cancellation.cancelled():
            raise WorkflowError(cancellation.CANCELLED) from error
        reason = live.stopped_at if live else ""
        raise WorkflowError(
            f"Stopped when asked, after {reason}"
            if reason
            else "The upload was stopped when asked"
        ) from error
    run.uploaded = True


STEPS: dict[Stage, Callable[[Run], None]] = {
    Stage.INPUT: read_input,
    Stage.SEARCH: identify,
    Stage.SERIES_MATCH: match_episodes,
    Stage.RENAME: rename,
    Stage.SCREENSHOTS: screenshots,
    Stage.TRACKERS: choose_trackers,
    Stage.PRE_UPLOAD: pre_upload,
    Stage.PROCESS: upload,
}
