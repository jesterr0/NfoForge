"""A release opened from disk, and everything that can be written about it.

The engine (`nfotokens.replacer`) is told what a release is. This is the short
way: point it at a file or folder and ask for names, titles, tokens or an NFO.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from pathlib import Path
import re
from typing import Any

from jinja2 import StrictUndefined
from pymediainfo import MediaInfo

from nfotokens.enums import EpisodeFormat, MediaType, UnfilledTokenRemoval
from nfotokens.errors import InputError
from nfotokens.media import MediaInput
from nfotokens.nf_jinja2 import Jinja2TemplateEngine
from nfotokens.options import Credits, Episode, Output, Overrides, Rules
from nfotokens.rename_files import RenamePlan
from nfotokens.replacer import TokenReplacer
from nfotokens.search import MediaSearch
from nfotokens.settings import ClaimSwitches, DynamicRangeSettings
from nfotokens.tokens import TITLE_CLEAN_REPLACE_DEF, FileToken, Tokens
from nfotokens.utils.filename_claims import (
    detect_file_claims,
    detect_filename_claims,
)
from nfotokens.utils.guessit_helpers import get_guessit_title, guessit
from nfotokens.utils.media_files import filter_media_files, find_sidecars_for
from nfotokens.utils.seasons import filename_season, guessed_episodes

_TECH = (
    "{re_release} {resolution} {streaming_service} {source} "
    "{audio_codec} {audio_channel_s}"
)
_RANGE = "{video_dynamic_range_type_inc_sdr_over_1080}"
_END = "{video_codec}{:opt=-:release_group}"

MOVIE_NAME = f"{{title_clean}} {{release_year}} {{edition}} {_TECH} {_RANGE} {_END}"
EPISODE_NAME = (
    "{title_clean} S{season_number|zfill(2)}E{episode_number|zfill(2)} "
    f"{{episode_title_clean}} {_TECH} {_RANGE} {_END}"
)
SEASON_NAME = f"{{title_clean}} S{{season_number|zfill(2)}} {_TECH} {_RANGE} {_END}"


def default_rules() -> Rules:
    """How NfoForge writes things unless it is told otherwise."""
    return Rules(
        title_clean=TITLE_CLEAN_REPLACE_DEF,
        dynamic_range=DynamicRangeSettings(
            resolutions={"720p": False, "1080p": False, "2160p": True},
            hdr_types={
                "SDR": True,
                "PQ": False,
                "HLG": False,
                "HDR10": True,
                "HDR10+": True,
                "DV": True,
                "DV HDR10": True,
                "DV HDR10+": True,
            },
            custom_strings={
                "SDR": "SDR",
                "PQ": "",
                "HLG": "",
                "HDR10": "HDR",
                "HDR10+": "HDR10Plus",
                "DV": "DV",
                "DV HDR10": "DV HDR",
                "DV HDR10+": "DV HDR10Plus",
            },
        ),
    )


@dataclass(slots=True)
class Release:
    """Files and metadata, with the options that hold for all of them."""

    media: MediaInput
    search: MediaSearch = field(default_factory=MediaSearch)
    rules: Rules = field(default_factory=default_rules)
    overrides: Overrides = field(default_factory=Overrides)
    credits: Credits = field(default_factory=Credits)
    claims: ClaimSwitches = field(default_factory=ClaimSwitches)
    """What a file's name is believed about: its edition, REPACK, group, ..."""

    @property
    def is_series(self) -> bool:
        return self.media.media_type is MediaType.SERIES

    def episode(self, file: Path) -> Episode:
        """The episode `file` holds, or nothing for a movie."""
        row = (self.media.series_episode_map or {}).get(file)
        if row is None:
            return Episode()
        return Episode(
            season=row.get("season"),
            number=row.get("episode"),
            format=self.media.series_episode_format,
        )

    def line(
        self, template: str, file: Path | None = None, *, output: Output | None = None
    ) -> str | None:
        """`template`, written in `{token}`s, filled in from one of the files.
        None when nothing is left of it that can name a file."""
        file = file or self._first_file()
        found = detect_file_claims(file.stem, self.claims, self.rules.editions)
        return self._replacer(
            template,
            found.as_override_tokens(),
            output=output or Output(),
            episode=self.episode(file),
            file=file,
        ).get_output()

    def file_name(self, template: str, file: Path | None = None) -> str | None:
        """A file's new name, with its extension."""
        return self.line(template, file, output=Output(file_name=True))

    def title(self, template: str, file: Path | None = None) -> str | None:
        """The same as a title: with spaces, and no extension."""
        return self.line(template, file, output=Output(file_name=False))

    def folder_name(self, template: str) -> str | None:
        """The whole release's folder, from what its files agree on."""
        rows = (self.media.series_episode_map or {}).values()
        seasons = [row["season"] for row in rows if row.get("season") is not None]
        return self._replacer(
            template,
            self._shared_claims(),
            output=Output(extension=False),
            episode=Episode(
                season=min(seasons, default=None), season_end=max(seasons, default=None)
            ),
        ).get_output()

    def render(
        self, template: str, *, engine: Jinja2TemplateEngine | None = None
    ) -> str:
        """A Jinja template (an NFO), filled in. Its tokens are plain variables:
        `{{ title }}`, `{% if hybrid %}`."""
        file = self._first_file()
        return (
            self._replacer(
                template,
                self._shared_claims(),
                engine=engine or template_engine(),
                episode=self.episode(file),
            ).get_output()
            or ""
        )

    def tokens(self, file: Path | None = None) -> dict[str, str]:
        """Every token's value for one of the files, blank ones too."""
        file = file or self._first_file()
        found = detect_file_claims(file.stem, self.claims, self.rules.editions)
        names = sorted(Tokens.get_tokens() | set(self.overrides.user_tokens or {}))
        # a template of all of them, so that each file is only looked at once
        mark = "\x1f"
        replacer = self._replacer(
            mark.join(f"{{{{ {name} }}}}" for name in names),
            found.as_override_tokens(),
            engine=template_engine(),
            episode=self.episode(file),
            file=file,
        )
        values = (replacer.get_output() or "").split(mark)
        return dict(zip(names, values, strict=True))

    def rename_plan(
        self,
        template: str | None = None,
        *,
        folder: str | None = None,
        sidecars: bool = True,
    ) -> RenamePlan:
        """What renaming the release would do; nothing is touched.

        Args:
            template: The files' name. By default `EPISODE_NAME` or `MOVIE_NAME`.
            folder: The picked folder's name. By default it keeps the one it has.
            sidecars: Subtitles and the like follow the file they are named after.
        """
        template = template or (EPISODE_NAME if self.is_series else MOVIE_NAME)
        files = self.media.file_list
        if self.is_series and "episode_number" in line_tokens(template):
            unknown = [file.name for file in files if self.episode(file).number is None]
            if unknown:
                raise InputError(
                    "No season and episode in the name of: " + ", ".join(unknown)
                )
        root = self.media.input_path
        new_root = root
        if folder is not None and root is not None and self.media.input_is_directory():
            name = self.folder_name(folder)
            if not name:
                raise InputError("The folder's template leaves no name")
            new_root = root.parent / name

        def moved(path: Path) -> Path:
            if root is None or new_root is None or new_root == root:
                return path
            return new_root / path.relative_to(root)

        followers = find_sidecars_for(files) if sidecars else {}
        targets: dict[Path, Path] = {}
        for file in files:
            name = self.file_name(template, file)
            if not name:
                raise InputError(f"The template leaves no name for {file.name}")
            target = moved(file.parent) / name
            targets[file] = target
            stem = name.removesuffix(file.suffix)
            for sidecar, rest in followers.get(file, {}).items():
                targets[sidecar] = target.parent / f"{stem}{rest}"
        directories = {root: new_root} if root and new_root and root != new_root else {}
        return RenamePlan.build(targets, root, directories)

    def _first_file(self) -> Path:
        if not self.media.file_list:
            raise InputError("The release has no files")
        return self.media.file_list[0]

    def _shared_claims(self) -> dict[str, str]:
        stems = [file.stem for file in self.media.file_list]
        return detect_filename_claims(
            stems, self.claims, self.rules.editions
        ).as_override_tokens()

    def _replacer(
        self,
        template: str,
        claims: Mapping[str, str],
        *,
        output: Output | None = None,
        engine: Jinja2TemplateEngine | None = None,
        episode: Episode,
        file: Path | None = None,
    ) -> TokenReplacer:
        given = dict(self.overrides.tokens or {})
        # the group in a file's name is whoever made that file; one given here
        # is whoever makes this release
        if self.credits.group:
            claims = {k: v for k, v in claims.items() if k != "release_group"}
        if output is not None:
            output = replace(
                output,
                line=True,
                token_type=FileToken,
                unfilled=UnfilledTokenRemoval.TOKEN_ONLY,
            )
        return TokenReplacer(
            self.media,
            template,
            search=self.search,
            engine=engine,
            output=output or Output(),
            rules=self.rules,
            overrides=replace(self.overrides, tokens={**claims, **given}),
            credits=self.credits,
            episode=episode,
            active_file=file,
        )


def line_tokens(template: str) -> list[str]:
    """The names of the `{token}`s in a name's template, `{:opt=-:group}` too."""
    pattern = r"{(?::opt=[^:}]*:)?([^}|:]+)[^}]*}"
    return [match[1].strip() for match in re.finditer(pattern, template)]


def template_engine(*, strict: bool = False) -> Jinja2TemplateEngine:
    """The Jinja settings NfoForge starts with. `strict`: an unknown name is an
    error instead of blank."""
    options: dict[str, Any] = {"undefined": StrictUndefined} if strict else {}
    return Jinja2TemplateEngine(trim_blocks=True, lstrip_blocks=True, **options)


def open_release(
    path: Path | str,
    *,
    media_type: MediaType | None = None,
    search: MediaSearch | None = None,
    media_info: bool = True,
) -> Release:
    """Read a video file, or a folder of them.

    Args:
        path: The file or folder. Samples and files that are no video are left out.
        media_type: Movie or series. By default told from the files' names.
        search: What is known about the title. By default its title and year are
            read from the names; `nfotokens.tmdb` looks one up.
        media_info: Read the files' MediaInfo. Off is quick, and leaves what only
            it can tell (codecs, languages, ...) to the files' names.
    """
    path = Path(path)
    files = _video_files(path)
    if media_type is None:
        guesses = [guessit(file.name).get("type") for file in files]
        media_type = MediaType.SERIES if "episode" in guesses else MediaType.MOVIE
    media = MediaInput(
        input_path=path,
        media_type=media_type,
        file_list=files,
        input_kind="directory" if path.is_dir() else "file",
    )
    if media_info:
        media.file_list_mediainfo = _read_media_info(files)
    search = search or MediaSearch()
    search.media_type = media_type
    _fill_from_names(media, search)
    return Release(media, search)


def _video_files(path: Path) -> list[Path]:
    if path.is_file():
        return [path]
    if not path.is_dir():
        raise InputError(f"There is no such file or folder: {path}")
    files = filter_media_files(sorted(p for p in path.rglob("*") if p.is_file()))
    if not files:
        raise InputError(f"There is no video in {path}")
    # clips called 00001.m2ts say nothing, and a disc must keep their names
    if any(
        part.upper() in {"BDMV", "VIDEO_TS"}
        for file in files
        for part in file.relative_to(path).parts[:-1]
    ):
        raise InputError(f"{path} is a full disc, which only NfoForge itself reads")
    return files


def _read_media_info(files: Sequence[Path]) -> dict[Path, MediaInfo]:
    def read(file: Path) -> MediaInfo:
        parsed = MediaInfo.parse(file, legacy_stream_display=True)
        if not isinstance(parsed, MediaInfo) or not parsed.video_tracks:
            raise InputError(f"MediaInfo finds no video in {file}")
        return parsed

    # a few at once: more only makes a disk seek
    with ThreadPoolExecutor(max_workers=4) as pool:
        return dict(zip(files, pool.map(read, files), strict=True))


def _fill_from_names(media: MediaInput, search: MediaSearch) -> None:
    """What the files' names say, wherever nothing better is known."""
    names = [guessit(file.name) for file in media.file_list]
    if not search.title:
        search.title = get_guessit_title(names[0]) or media.file_list[0].stem
    if not search.year and isinstance(year := names[0].get("year"), int):
        search.year = year
    if media.media_type is not MediaType.SERIES:
        return

    rows: list[dict[str, Any]] = []
    media.series_episode_map = {}
    for file, guess in zip(media.file_list, names, strict=True):
        season = filename_season(file.name, guess.get("season"))
        numbers = guessed_episodes(guess.get("episode"))
        if season is None or not numbers:
            continue
        media.series_episode_map[file] = {
            "season": season,
            "episode": numbers[0],
            "episode_end": numbers[-1],
            "episode_list": numbers,
        }
        rows.append(
            {
                "seasonNumber": season,
                "number": numbers[0],
                "name": str(guess.get("episode_title") or ""),
                "aired": str(guess.get("date") or ""),
            }
        )
    media.series_episode_format = EpisodeFormat.STANDARD
    if not search.tvdb_data:
        # the engine looks an episode's title and date up in these
        search.tvdb_data = {"episodes": rows}


__all__ = (
    "EPISODE_NAME",
    "MOVIE_NAME",
    "SEASON_NAME",
    "Release",
    "default_rules",
    "line_tokens",
    "open_release",
    "template_engine",
)
