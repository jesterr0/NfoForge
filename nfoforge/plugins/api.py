from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import TYPE_CHECKING, Any, Protocol

from nfotokens.settings import FlatFilter

if TYPE_CHECKING:
    from pymediainfo import MediaInfo

    from nfoforge.backend.image_host_uploading.base_image_host import (
        BaseImageHostUploader,
    )
    from nfoforge.config.config import ConfigManager
    from nfoforge.context.processing_context import ProcessingContext
    from nfoforge.core.workflow.decisions import Decision
    from nfoforge.core.workflow.request import ReleaseRequest
    from nfoforge.enums.media_type import MediaType
    from nfoforge.enums.tracker_selection import TrackerSelection
    from nfoforge.packages.custom_types import ImageUploadData, RenameNormalization
    from nfoforge.payloads.media_inputs import MediaInputPayload
    from nfoforge.payloads.media_search import MediaSearchPayload
    from nfoforge.payloads.tracker_search_result import TrackerSearchResult


PLUGIN_API_VERSION = 3


class MetadataMediaKind(Enum):
    """Normalized media kinds a metadata transformer may report."""

    MOVIE = "movie"
    TV_MOVIE = "tv_movie"
    SHORT = "short"
    MINI_SERIES = "mini_series"
    STAND_UP_COMEDY = "stand_up_comedy"
    LIVE_PERFORMANCE = "live_performance"


@dataclass(frozen=True, slots=True)
class TokenReplaceRequest:
    """Inputs supplied to a token-replacer plugin."""

    config: ConfigManager
    context: ProcessingContext
    text: str
    trackers: Sequence[TrackerSelection]
    tracker_images: Mapping[int, ImageUploadData] | None = None
    formatted_screens: str | None = None
    preview: bool = False
    source_available: bool = True


class TokenReplacer(Protocol):
    def __call__(self, request: TokenReplaceRequest, /) -> str | None: ...


@dataclass(frozen=True, slots=True)
class UploadReporter:
    """Thread-safe UI reporting callbacks available during pre-upload work."""

    append_text: Callable[[str], None]
    replace_last_line: Callable[[str], None]
    set_progress: Callable[[float], None]


@dataclass(frozen=True, slots=True)
class PreUploadRequest:
    """Inputs supplied to a pre-upload plugin."""

    config: ConfigManager
    context: ProcessingContext
    tracker: TrackerSelection
    torrent_file: Path
    reporter: UploadReporter
    source_available: bool = True


class PreUploadDecision(Enum):
    CONTINUE = "continue"
    SKIP = "skip"


class PreUploadProcessor(Protocol):
    def __call__(self, request: PreUploadRequest, /) -> PreUploadDecision: ...


class PostUploadOutcome(Enum):
    """What happened to one tracker's upload-and-injection cycle."""

    SUCCESS = "success"
    UPLOAD_FAILED = "upload_failed"
    INJECTION_FAILED = "injection_failed"
    SKIPPED = "skipped"


@dataclass(frozen=True, slots=True)
class PostUploadRequest:
    """Inputs supplied to a post-upload plugin, once per tracker."""

    config: ConfigManager
    context: ProcessingContext
    tracker: TrackerSelection
    torrent_file: Path
    reporter: UploadReporter
    outcome: PostUploadOutcome
    error: str | None = None
    source_available: bool = True


class PostUploadProcessor(Protocol):
    def __call__(self, request: PostUploadRequest, /) -> None: ...


@dataclass(frozen=True, slots=True)
class MetadataInputContext:
    """Immutable media-input facts available to metadata transformers."""

    input_path: Path | None
    media_type: MediaType | None
    working_dir: Path | None
    files: tuple[Path, ...]


@dataclass(frozen=True, slots=True)
class MetadataTransformContext:
    """Isolated processing context exposed to a metadata transformer."""

    media_input: MetadataInputContext
    media_search: MediaSearchPayload


@dataclass(frozen=True, slots=True)
class MetadataTransformRequest:
    """An isolated payload and context snapshot supplied to a transformer."""

    config: ConfigManager
    context: MetadataTransformContext
    payload: MediaSearchPayload
    timeout: int


class MetadataTransformer(Protocol):
    def __call__(
        self, request: MetadataTransformRequest, /
    ) -> MediaSearchPayload | None: ...


@dataclass(frozen=True, slots=True)
class DuplicateCheckRequest:
    """Inputs supplied to a duplicate-checker plugin, once per tracker."""

    config: ConfigManager
    tracker: TrackerSelection
    media_input: MediaInputPayload
    media_search: MediaSearchPayload
    timeout: int
    source_available: bool = True


class DuplicateChecker(Protocol):
    def __call__(
        self, request: DuplicateCheckRequest, /
    ) -> Sequence[TrackerSearchResult]: ...


class ReleaseNameSeverity(Enum):
    """How hard a release-name check objects."""

    BLOCK = "block"
    """The name cannot go out; the user has to change it."""
    WARN = "warn"
    """The user is asked whether to carry on with it."""


@dataclass(frozen=True, slots=True)
class ReleaseNameIssue:
    """One objection a release-name check raises."""

    message: str
    severity: ReleaseNameSeverity = ReleaseNameSeverity.BLOCK


@dataclass(frozen=True, slots=True)
class ReleaseNameCheckRequest:
    """Inputs supplied to a release-name check, once per rename.

    Runs in a run's rename stage. The names are final but nothing on disk
    has moved yet, so a `BLOCK` leaves the files as they were.
    """

    config: ConfigManager
    context: ProcessingContext
    names: tuple[str, ...]
    """Every name the release goes out under, without file extensions: a
    film's one name, or a pack's folder and each of its episodes. A name
    that the rename leaves alone is still listed."""


class ReleaseNameChecker(Protocol):
    def __call__(
        self, request: ReleaseNameCheckRequest, /
    ) -> Sequence[ReleaseNameIssue]: ...


@dataclass(frozen=True, slots=True)
class CustomEditionContribution:
    """A plugin-contributed entry recognized by the `{edition}`/`{cut}` tokens.

    Merged with the built-in `EDITION_INFO`/`CUT_EDITION_NAMES` tables
    (`nfotokens.utils.rename_normalizations`) that back those two tokens.
    `entry.normalized` is the display value the token resolves to when this
    entry matches; `entry.re_gex` are case-insensitive regexes checked
    against the filename and guessit's parsed edition field, the same way
    every built-in entry is. `is_cut` mirrors `CUT_EDITION_NAMES`: `True`
    keeps this entry in `{cut}` (so it survives on trackers whose title
    format switched to `{cut}`, e.g. Aither); `False` makes it Edition-only
    -- it appears in `{edition}` but is omitted from `{cut}`, matching how
    marketing-style built-in Editions (Criterion, Deluxe, Special, ...)
    already behave.
    """

    entry: RenameNormalization
    is_cut: bool = False


def read_media_info(path: Path) -> MediaInfo:
    """A file's `MediaInfo`, with `legacy_stream_display` as in every run.

    It is remembered as long as the file has the same size and modification
    time, also after it was moved, so a preparer that runs again does not wait
    for a slow share again. Raises what opening the file raises.
    """
    from nfoforge.backend.media_info_reader import MEDIA_INFO

    return MEDIA_INFO.read(path).parsed()


def read_media_info_ahead(
    paths: Sequence[Path], on_read: Callable[[int, int], None] | None = None
) -> None:
    """Read several files first, so `read_media_info` has them at hand.

    `on_read` is told how many are done, and of how many. A file that cannot be
    read is passed over: `read_media_info` says why when it is asked for.
    """
    from nfoforge.backend.media_info_reader import MEDIA_INFO

    MEDIA_INFO.read_all(paths, on_read)


class PluginInputError(Exception):
    """An input preparer cannot prepare this input; the message says why.

    The run fails with it. Raise it rather than returning half-filled input.
    """


@dataclass(frozen=True, slots=True)
class InputPrepareRequest:
    """Inputs supplied to a plugin's input preparer, once per run.

    The preparer reads the input in place of the built-in way: it fills
    `context.media_input` -- `input_path`, `file_list`, `working_dir`, and,
    where it has them, `comparison_pair`, `series_episode_map` and its own
    `context.shared_data.dynamic_data`.
    Files left out of `file_list_mediainfo` are read for it afterwards.

    Everything it needs from a person goes through `ask`, as a `Decision` of
    kind `PLUGIN` with a shape. `ask` returns the answer, held to that shape,
    or raises to stop the run there: let that through, never catch it. A
    stopped run is resumed by running the preparer again from the start, with
    the answers already given, so ask every question before moving or writing
    anything.
    """

    config: ConfigManager
    context: ProcessingContext
    release: ReleaseRequest
    """The whole request: `path`, `season`, `plugin_options` and the rest."""
    ask: Callable[[Decision], Any]
    log: Callable[[str], None]
    warn: Callable[[str], None]
    progress: Callable[[str, float | None], None]
    """A status line, and a percentage when there is one."""
    offer: Callable[[Decision], Any] = lambda _decision: None
    """The answer to a question the preparer gets by without, or None when it
    was not given. Never asks. Name the ids of questions the answer would make
    outdated in `context["reopens"]`, and they are asked again."""
    show_pairs: Callable[[Sequence[Mapping[str, Any]]], None] = lambda _pairs: None
    """Each encode with its source, for the web UI to draw beside the question,
    problem or release it belongs to. Call it again when something changes."""

    @property
    def path(self) -> Path:
        """The file or folder the run was given."""
        return self.release.path.expanduser()

    @property
    def plugin_options(self) -> Mapping[str, str]:
        """`--plugin-opt KEY=VALUE` and the preset's `plugin_options`."""
        return self.release.plugin_options


class PluginOptionKind(Enum):
    """What an input option holds, and so how a form asks for it."""

    TEXT = "text"
    FILE = "file"
    FOLDER = "folder"
    FLAG = "flag"
    """On or off: given as `yes`, left out when off."""


@dataclass(frozen=True, slots=True)
class PluginOption:
    """One of an input preparer's `plugin_options`, described for a form.

    The web UI's Upload page draws one input per option. Every option is
    optional and reaches the preparer as text, exactly as `--plugin-opt
    NAME=VALUE` does; anything it cannot do without is asked for with `ask`.
    """

    name: str
    label: str
    kind: PluginOptionKind = PluginOptionKind.TEXT
    help: str = ""


@dataclass(frozen=True, slots=True)
class PluginAction:
    """A button of the plugin's, on its row in Settings > Plugins.

    For what belongs to no release, such as signing out. `run` gets the
    profile's `ConfigManager` and says what it did in a sentence, which is
    shown. What it raises is shown as the reason it failed.
    """

    name: str
    label: str
    run: Callable[[ConfigManager], str]
    confirm: str = ""
    """Asked before it runs, for what cannot be taken back."""


class InputPreparer(Protocol):
    def __call__(self, request: InputPrepareRequest, /) -> None: ...


@dataclass(frozen=True, slots=True)
class PluginDefinition:
    """The single typed object exported by an NfoForge plugin."""

    display_name: str
    version: str
    api_version: int = PLUGIN_API_VERSION
    description: str = ""
    input_preparer: InputPreparer | str | None = None
    """What makes this an input plugin: the function, or where to find it as
    `"package.module:function"`, imported only when a run needs it."""
    input_options: Sequence[PluginOption] = field(default_factory=tuple)
    """The `plugin_options` the input preparer reads, for a form to offer."""
    actions: Sequence[PluginAction] = field(default_factory=tuple)
    token_replacer: TokenReplacer | None = None
    pre_upload: PreUploadProcessor | None = None
    post_upload: PostUploadProcessor | None = None
    metadata_transformer: MetadataTransformer | None = None
    image_host_uploader: BaseImageHostUploader | None = None
    duplicate_checker: DuplicateChecker | None = None
    release_name_check: ReleaseNameChecker | None = None
    """Every enabled plugin's check runs; any one `BLOCK` stops the rename."""
    jinja2_filters: Mapping[str, Callable[..., Any]] = field(default_factory=dict)
    jinja2_functions: Mapping[str, Callable[..., Any]] = field(default_factory=dict)
    flat_filters: Mapping[str, FlatFilter] = field(default_factory=dict)
    custom_editions: Sequence[CustomEditionContribution] = field(default_factory=tuple)


@dataclass(frozen=True, slots=True)
class PluginRecord:
    """A validated plugin and its stable application identity."""

    plugin_id: str
    definition: PluginDefinition
    source: str
