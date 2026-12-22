"""How the engine is told what to do, grouped by what each option is about."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from nfotokens.enums import (
    ColonReplace,
    EpisodeFormat,
    MultiEpisodeStyle,
    UnfilledTokenRemoval,
)
from nfotokens.media import ImageUploadData, RenameNormalization
from nfotokens.settings import DynamicRangeSettings, FlatFilter
from nfotokens.tokens import TokenType
from nfotokens.version import __version__


@dataclass(frozen=True, slots=True, kw_only=True)
class Output:
    """What comes out: a filled-in Jinja template, or a single line."""

    line: bool = False
    """A single line, written in `{token}`s, instead of a Jinja template."""

    file_name: bool = True
    """The line is a file name: dots for spaces, nothing a file system refuses,
    at most 255 characters. Otherwise it is a title."""

    extension: bool = True
    """End a file name with the file's extension. Off for a folder's name."""

    colon: ColonReplace = ColonReplace.REPLACE_WITH_DASH
    unfilled: UnfilledTokenRemoval = UnfilledTokenRemoval.KEEP
    """What becomes of a `{token}` that does not exist."""

    literal: bool = False
    """Leave a title's spaces and punctuation as they are written, as in a path."""

    token_type: Iterable[TokenType] | type[TokenType] | None = None
    """Only fill in tokens of this kind."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Rules:
    """How values are written, usually the same for every release."""

    title_clean: Sequence[tuple[str, str]] | None = None
    """(pattern, replacement) for `{title_clean}`, in order. A replacement can be
    `[unidecode]`, `[remove]` or `[space]`."""

    final_title: Sequence[tuple[str, str]] | None = None
    """The same, for a finished title."""

    dynamic_range: DynamicRangeSettings | None = None
    editions: Sequence[RenameNormalization] = ()
    """Editions to know beside the built-in ones."""

    cut_names: frozenset[str] = frozenset()
    """Which of `editions` (by name) are a Cut, for `{cut}`."""

    filters: Mapping[str, FlatFilter] | None = None
    """Your own `{token|filter}`s, for a line. A template's are Jinja's."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Overrides:
    """Values that win over what would be worked out."""

    tokens: Mapping[str, str] | None = None
    """Token name -> its value. Blank says that there is none."""

    user_tokens: Mapping[str, str] | None = None
    """Tokens of your own: `usr_*` and `prompt_*`."""

    edition: str | None = None
    frame_size: str | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Credits:
    """Who made the release, and what they say about it."""

    group: str = ""
    """`{release_group}`, unless it is overridden. Never read from a file's name."""

    releaser: str | None = ""
    notes: str | None = ""
    encode_logs: str | None = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class Images:
    """Screenshots that are already on an image host."""

    text: str | None = None
    comparison: str | None = None
    """URLs only; the template adds the comparison tags."""

    even: Sequence[ImageUploadData] | None = None
    odd: Sequence[ImageUploadData] | None = None
    even_links: Sequence[str] | None = None
    odd_links: Sequence[str] | None = None
    audio_spectrum: str | None = None
    dv_graph: str | None = None
    hdr10plus_graph: str | None = None
    dummy: bool = False
    """Stand-ins instead, for a preview."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Episode:
    """Which part of a series is named."""

    season: int | None = None
    season_end: int | None = None
    """The last season of a pack of several: `{season_number}` is then "01-S05"."""

    number: int | None = None
    format: EpisodeFormat | None = None
    multi_style: MultiEpisodeStyle = MultiEpisodeStyle.RANGE
    """How a file of several episodes is numbered ("01-03", "01-E03", ...)."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Program:
    """What `{program_info}` and the `{shared_with*}` tokens name."""

    name: str = "nfotokens"
    version: str = __version__
    url: str = "https://github.com/jesterr0/NfoForge"
