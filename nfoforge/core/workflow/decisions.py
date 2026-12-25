"""The questions a run can hit, and who answers them.

NfoForge deliberately leaves some calls to a person: which search result is
the release, whether to upload past a possible duplicate, what goes in a
template's prompt tokens. A run raises each one as a `Decision` and hands it to
a `DecisionPolicy`, which is where the interfaces differ:

- `InteractivePolicy` asks someone -- a page, a terminal prompt -- and waits.
- `SafePolicy` stops the run. The job is kept, waiting for input, and resumes
  where it stopped once the question is answered.
- `UnattendedPolicy` fails the run, naming how to answer it in advance.

All three take answers given beforehand (the request's IDs, answers supplied on
resume), keyed by `Decision.id`, and use them before doing anything else, except
for `LIVE_KINDS`, which only a person there at the time can answer. No
policy guesses: a run that nobody answered stops rather than picking for
itself.

Every decision has a `DecisionShape`: the form its answer takes, whatever the
question is. An interface renders each shape once, and `answers.check_answer`
holds every answer to its shape, so each way of answering rejects the same bad
input.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Final, Protocol

from nfoforge.enums.automation import AutomationMode


class DecisionKind(StrEnum):
    SEARCH_RESULT = "search_result"
    """Which search result is this release."""
    PLAYLIST = "playlist"
    """Which of a disc's main playlist candidates is the release."""
    MAL_ID = "mal_id"
    """AniList knows the release but not its MyAnimeList ID."""
    CONTINUE_WITHOUT_TVDB = "continue_without_tvdb"
    """TVDB failed; go on and map episodes by hand?"""
    EPISODE_MAPPING = "episode_mapping"
    """Files that could not be matched to an episode."""
    RENAME = "rename"
    """Confirm the files and folders a rename moves."""
    RELEASE_NAME = "release_name"
    """A plugin warns about the release's name; go on with it?"""
    MULTI_SEASON_PACK = "multi_season_pack"
    """A multi-season pack would be filed under one season on some trackers."""
    SCREENSHOTS = "screenshots"
    """Use a comparison whose sync was not confirmed (`screenshots:sync`), or
    go on with fewer screenshots than the profile needs (`screenshots:count`)."""
    SCREENSHOT_PICK = "screenshot_pick"
    """Which of the generated screenshots to use, from the review page."""
    PROMPT_TOKENS = "prompt_tokens"
    """Values for the `prompt_*` tokens an NFO template asks for."""
    GENRES = "genres"
    """TMDB lists no genres for the film, and a tracker needs some."""
    OVERVIEW = "overview"
    """Review what each tracker is sent, and edit its NFO, before upload."""
    BANNED_GROUP = "banned_group"
    """The release's group is on the profile's list of those a tracker does
    not take."""
    CLAIMED = "claimed"
    """Somebody else in the group has claimed this release."""
    DUPES_FOUND = "dupes_found"
    """A tracker may already have this release. Without a subject: every
    tracker may, or bans its group, asked before a reviewed run makes
    screenshots."""
    DUPE_CHECK_FAILED = "dupe_check_failed"
    """A tracker could not be asked whether it has this release."""
    TORRENT_OVERWRITE = "torrent_overwrite"
    UPLOAD_RETRY = "upload_retry"
    """An upload (or adding it to the torrent client) failed; what now?"""
    IMAGE_RETRY = "image_retry"
    """Screenshots did not reach their image host; what now?"""
    TWO_FACTOR = "two_factor"
    """A tracker's login wants a two-factor code."""
    TRUMP = "trump"
    """The release's slot on a tracker is taken; is this a trump of that one?"""
    PLUGIN = "plugin"
    """A plugin's own question. Its subject is `<plugin id>:<name>[:<item>]`
    and it always names its shape."""


class DecisionShape(StrEnum):
    """The form an answer takes. `answers.check_answer` holds answers to it."""

    CONFIRM = "confirm"
    """Yes or no: a bool."""
    CHOICE = "choice"
    """One of `options`."""
    MULTI = "multi"
    """A list of `options`; `context` may give a `minimum` and `maximum`."""
    TEXT = "text"
    """One value; `context` may make it `numeric` or `optional`."""
    FIELDS = "fields"
    """A value per field: a dict of name to text. `context["fields"]` lists the
    fields (see `answers.Field`)."""
    MAPPING = "mapping"
    """A value per row: a dict of row to one of `options`. `context["rows"]`
    lists the rows."""
    IMAGES = "images"
    """Screenshot numbers, 1-based, or `auto`."""
    REVIEW = "review"
    """The trackers to upload to and the NFOs that were changed: a dict of
    `trackers` and `nfos`. `context["trackers"]` holds what is reviewed (see
    `review.overview_decision`)."""


_DEFAULT_SHAPES: Final = {
    DecisionKind.SEARCH_RESULT: DecisionShape.CHOICE,
    DecisionKind.PLAYLIST: DecisionShape.CHOICE,
    DecisionKind.CONTINUE_WITHOUT_TVDB: DecisionShape.CONFIRM,
    DecisionKind.EPISODE_MAPPING: DecisionShape.MAPPING,
    DecisionKind.RENAME: DecisionShape.CONFIRM,
    DecisionKind.RELEASE_NAME: DecisionShape.CONFIRM,
    DecisionKind.MULTI_SEASON_PACK: DecisionShape.CONFIRM,
    DecisionKind.SCREENSHOTS: DecisionShape.CONFIRM,
    DecisionKind.SCREENSHOT_PICK: DecisionShape.IMAGES,
    DecisionKind.PROMPT_TOKENS: DecisionShape.FIELDS,
    DecisionKind.GENRES: DecisionShape.MULTI,
    DecisionKind.BANNED_GROUP: DecisionShape.CONFIRM,
    DecisionKind.CLAIMED: DecisionShape.CONFIRM,
    DecisionKind.DUPES_FOUND: DecisionShape.CONFIRM,
    DecisionKind.DUPE_CHECK_FAILED: DecisionShape.CONFIRM,
    DecisionKind.TORRENT_OVERWRITE: DecisionShape.CONFIRM,
    DecisionKind.OVERVIEW: DecisionShape.REVIEW,
    DecisionKind.UPLOAD_RETRY: DecisionShape.CHOICE,
    DecisionKind.IMAGE_RETRY: DecisionShape.CHOICE,
    DecisionKind.TWO_FACTOR: DecisionShape.FIELDS,
    DecisionKind.TRUMP: DecisionShape.CHOICE,
}
"""Each built-in kind's shape. Any other kind is free `TEXT`."""

LIVE_KINDS: Final = frozenset(
    {
        DecisionKind.UPLOAD_RETRY,
        DecisionKind.IMAGE_RETRY,
        DecisionKind.TWO_FACTOR,
        DecisionKind.TRUMP,
    }
)
"""Questions about something that just happened, raised only while a person
follows the run. An answer settles that one time: it is never taken from
answers given in advance, nor kept for a resumed run."""


def plugin_subject(plugin_id: str, name: str, item: str | None = None) -> str:
    """The subject of a plugin's question, e.g. `myplugin:log:S01E03`.

    The question's id is `plugin:` followed by it, which is what `--answer`
    and a resumed job find it by, so it must not change between runs.
    """
    parts = [plugin_id, name] + ([item] if item else [])
    if not all(part and part.strip() for part in parts):
        raise ValueError("A plugin question needs a plugin id and a name")
    return ":".join(parts)


@dataclass(frozen=True, slots=True)
class Decision:
    kind: DecisionKind
    prompt: str
    """The question, as a person would read it."""
    subject: str = ""
    """What it is about, when a run can ask the same kind twice (a tracker)."""
    options: tuple[str, ...] = ()
    """The acceptable answers, when they are a fixed set."""
    default: Any = None
    """What an interactive prompt pre-selects. Never taken on its own."""
    hint: str = ""
    """How to answer it in advance, e.g. "pass --tmdb-id"."""
    context: dict[str, Any] = field(default_factory=dict)
    """JSON-able details a person needs to answer it, and what its shape
    needs (`fields`, `rows`, limits)."""
    shape: DecisionShape | None = None
    """The form of its answer. None takes the kind's usual shape."""

    def __post_init__(self) -> None:
        if self.kind is DecisionKind.PLUGIN:
            if self.shape is None:
                raise ValueError("A plugin question must name its shape")
            if ":" not in self.subject:
                raise ValueError(
                    "A plugin question's subject is <plugin id>:<name>; "
                    "build it with plugin_subject"
                )

    @property
    def answer_shape(self) -> DecisionShape:
        """The shape its answer takes: its own, or its kind's usual one."""
        if self.shape is not None:
            return self.shape
        return _DEFAULT_SHAPES.get(self.kind, DecisionShape.TEXT)

    @property
    def id(self) -> str:
        """Stable across a stop and a resume, so an answer finds its question."""
        return f"{self.kind}:{self.subject}" if self.subject else str(self.kind)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": str(self.kind),
            "prompt": self.prompt,
            "subject": self.subject,
            "options": list(self.options),
            "default": self.default,
            "hint": self.hint,
            "context": dict(self.context),
            "shape": str(self.answer_shape),
        }

    @classmethod
    def from_dict(cls, document: Mapping[str, Any]) -> Decision:
        kind = DecisionKind(document["kind"])
        shape = DecisionShape(document["shape"]) if document.get("shape") else None
        if shape is not None and kind is not DecisionKind.PLUGIN:
            # written out for readers of the job; the kind's own is not stored
            shape = (
                None
                if shape == _DEFAULT_SHAPES.get(kind, DecisionShape.TEXT)
                else shape
            )
        return cls(
            kind=kind,
            prompt=str(document.get("prompt", "")),
            subject=str(document.get("subject", "")),
            options=tuple(str(option) for option in document.get("options", ())),
            default=document.get("default"),
            hint=str(document.get("hint", "")),
            context=dict(document.get("context") or {}),
            shape=shape,
        )


@dataclass(frozen=True, slots=True)
class Answered:
    value: Any


@dataclass(frozen=True, slots=True)
class Pending:
    """Nobody answered yet; keep the job and wait."""

    decision: Decision


@dataclass(frozen=True, slots=True)
class Refused:
    """Nobody can or will answer; the run cannot go on past this."""

    decision: Decision
    reason: str


type Resolution = Answered | Pending | Refused


class DecisionPolicy(Protocol):
    def resolve(self, decision: Decision, /) -> Resolution: ...

    def given(self, decision: Decision, /) -> Answered | None:
        """The answer given in advance, if any. Never asks for one."""
        ...


class _Declined:
    def __repr__(self) -> str:
        return "DECLINED"


DECLINED: Final = _Declined()
"""What an `ask` function returns when the person declined to answer."""


def _preset(answers: Mapping[str, Any], decision: Decision) -> Answered | None:
    if decision.kind not in LIVE_KINDS and decision.id in answers:
        return Answered(answers[decision.id])
    return None


def _unanswered(decision: Decision) -> str:
    """Why a run stopped, naming every way to answer it in advance.

    The id is always named: several questions have no option of their own, and
    without it a refused run could not be answered at all.
    """
    way_out = f"--answer {decision.id}=VALUE"
    if decision.hint:
        way_out = f"{decision.hint}, or {way_out}"
    return f"Nobody could answer: {decision.prompt} ({way_out})"


@dataclass(frozen=True, slots=True)
class InteractivePolicy:
    ask: Callable[[Decision], Any]
    """Puts the question to a person; returns the answer or `DECLINED`."""
    answers: Mapping[str, Any] = field(default_factory=dict)

    def resolve(self, decision: Decision, /) -> Resolution:
        preset = _preset(self.answers, decision)
        if preset is not None:
            return preset
        answer = self.ask(decision)
        if answer is DECLINED:
            return Refused(decision, "Declined")
        return Answered(answer)

    def given(self, decision: Decision, /) -> Answered | None:
        return _preset(self.answers, decision)


@dataclass(frozen=True, slots=True)
class SafePolicy:
    answers: Mapping[str, Any] = field(default_factory=dict)

    def resolve(self, decision: Decision, /) -> Resolution:
        return _preset(self.answers, decision) or Pending(decision)

    def given(self, decision: Decision, /) -> Answered | None:
        return _preset(self.answers, decision)


@dataclass(frozen=True, slots=True)
class UnattendedPolicy:
    answers: Mapping[str, Any] = field(default_factory=dict)

    def resolve(self, decision: Decision, /) -> Resolution:
        return _preset(self.answers, decision) or Refused(
            decision, _unanswered(decision)
        )

    def given(self, decision: Decision, /) -> Answered | None:
        return _preset(self.answers, decision)


def policy_for(
    mode: AutomationMode,
    *,
    ask: Callable[[Decision], Any] | None = None,
    answers: Mapping[str, Any] | None = None,
) -> DecisionPolicy:
    """The policy a run in `mode` uses. Interactive needs someone to `ask`."""
    answers = dict(answers or {})
    if mode is AutomationMode.INTERACTIVE:
        if ask is None:
            raise ValueError("An interactive run needs a way to ask questions")
        return InteractivePolicy(ask, answers)
    if mode is AutomationMode.SAFE:
        return SafePolicy(answers)
    return UnattendedPolicy(answers)


class DecisionStop(Exception):
    """A decision stopped the run, pending or refused."""

    def __init__(self, resolution: Pending | Refused) -> None:
        self.resolution = resolution
        message = (
            resolution.reason
            if isinstance(resolution, Refused)
            else f"Waiting for input: {resolution.decision.prompt}"
        )
        super().__init__(message)

    @property
    def decision(self) -> Decision:
        return self.resolution.decision


def require(policy: DecisionPolicy, decision: Decision) -> Any:
    """The answer to `decision`, or `DecisionStop` if there is none."""
    resolution = policy.resolve(decision)
    if isinstance(resolution, Answered):
        return resolution.value
    raise DecisionStop(resolution)
