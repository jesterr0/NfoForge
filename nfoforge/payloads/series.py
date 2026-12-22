from dataclasses import dataclass
from pathlib import Path
import re
from typing import Any

from guessit import guessit

from nfoforge.enums.media_type import MediaType
from nfoforge.enums.series import EpisodeFormat
from nfoforge.payloads.media_inputs import MediaInputPayload
from nfotokens.utils.episode_matching import expand_mapping_episodes
from nfotokens.utils.seasons import (
    filename_season,
    format_multi_season_range,
    guessed_episodes,
    int_or_none,
)


@dataclass(slots=True)
class SeriesReleaseInfo:
    media_type: MediaType | None
    input_path: Path | None
    primary_file: Path | None
    title_path: Path | None
    season: int | None = None
    season_end: int | None = None
    episode_start: int | None = None
    episode_end: int | None = None
    episode_numbers: tuple[int, ...] = ()
    """Every episode the release covers, not just the ends.

    `episode_start`/`episode_end` cannot answer whether a release is a
    complete season: a pack of E01-E05 and E07-E10 has ends of 1 and 10 and
    is still missing an episode. Asking that question needs the set.
    """

    episode_order_type_id: Any | None = None
    """Which TVDB ordering the mapping rows were built from, if they say.

    The same season is a different length in different orderings, so a
    completeness check has to count episodes in the ordering the user
    mapped against. ``None`` means the rows predate the field or none was
    recorded, and the flat official/aired list applies.
    """

    episode_count: int = 0
    episode_format: EpisodeFormat = EpisodeFormat.STANDARD
    input_is_directory: bool = False

    @property
    def is_series(self) -> bool:
        return self.media_type is MediaType.SERIES

    @property
    def is_pack(self) -> bool:
        return self.is_series and self.episode_count > 1

    @property
    def is_special(self) -> bool:
        # a pack is only "special" when EVERY season in it is season 0 (a
        # pure specials pack); a mixed pack containing season 0 alongside
        # real seasons (season == 0 via min()) must not be flagged special.
        return self.is_series and self.season == 0 and self.season_end in (0, None)

    @property
    def is_hd(self) -> bool:
        name = self.search_name.lower()
        return bool(re.search(r"\b(?:7[0-9]{2}p|1080[pi]|2160p|4320p)\b", name))

    @property
    def search_path(self) -> Path | None:
        if self.is_pack:
            return self.input_path or self.title_path or self.primary_file
        return self.title_path or self.primary_file or self.input_path

    @property
    def search_name(self) -> str:
        path = self.search_path
        if not path:
            return ""
        # a folder's dotted name has no extension to strip
        if self.input_is_directory and (self.is_pack or path == self.input_path):
            return path.name
        return path.stem if path.suffix else path.name

    @property
    def season_tag(self) -> str | None:
        if self.season is None:
            return None
        if self.season_end is not None and self.season_end != self.season:
            return f"S{format_multi_season_range(self.season, self.season_end)}"
        return f"S{self.season:02d}"

    @property
    def episode_tag(self) -> str | None:
        if self.episode_start is None:
            return None
        if self.episode_end is not None and self.episode_end != self.episode_start:
            return f"E{self.episode_start:02d}-E{self.episode_end:02d}"
        return f"E{self.episode_start:02d}"

    @property
    def display_tag(self) -> str:
        if self.season_tag and self.episode_tag and not self.is_pack:
            return f"{self.season_tag}{self.episode_tag}"
        if self.season_tag:
            return self.season_tag
        return ""

    def missing_upload_fields(self) -> tuple[str, ...]:
        """Season/episode values a series release needs but couldn't resolve.

        A pack needs only a season -- UNIT3D expresses a pack as episode 0 (see
        ``Unit3dBaseUploader._build_upload_payload``), so its episode number is
        never in question. A single episode needs both, and without them the
        release is broken well beyond the upload payload: ``season_tag`` and
        ``episode_tag`` return ``None``, ``display_tag`` collapses to ``""``,
        and the season-folder rename is skipped.
        """
        if not self.is_series:
            return ()
        missing: list[str] = []
        if self.season is None:
            missing.append("season")
        if not self.is_pack and self.episode_start is None:
            missing.append("episode")
        return tuple(missing)


def build_series_release_info(media_input: MediaInputPayload) -> SeriesReleaseInfo:
    file_list = list(media_input.file_list)
    primary_file = file_list[0] if file_list else media_input.input_path
    # a disc's clip names say nothing about the release; its folder does
    is_disc = media_input.is_disc() and media_input.input_path is not None
    name_paths = [media_input.input_path] if is_disc else file_list
    mappings = media_input.series_episode_map or {}

    seasons: list[int] = []
    episode_starts: list[int] = []
    # per-file episode end (defaults to that file's episode_start when the
    # file only covers a single episode) so a lone file spanning multiple
    # episodes (e.g. "S01E01E02") still contributes its true upper bound.
    episode_ends: list[int] = []
    # the union of every file's own range, which is what a completeness
    # check needs: the ends alone cannot see a hole in the middle.
    episode_numbers: set[int] = set()
    order_type_ids: list[Any] = []
    for file_path in file_list:
        mapping = _mapping_for_path(file_path, mappings)
        season = int_or_none(mapping.get("season")) if mapping else None
        episode = int_or_none(mapping.get("episode")) if mapping else None
        episode_end = int_or_none(mapping.get("episode_end")) if mapping else None
        if season is not None:
            seasons.append(season)
        if episode is not None:
            episode_starts.append(episode)
            upper = episode_end if episode_end is not None else episode
            episode_ends.append(upper)
            # Expand through the shared helper rather than as a raw range:
            # a non-contiguous file recorded as episode_list [1, 5] carries
            # episode_end 5, and a range reads that as five episodes.
            covered = expand_mapping_episodes(mapping) if mapping else []
            episode_numbers.update(covered or range(episode, upper + 1))
        if mapping and mapping.get("episode_order_type_id") is not None:
            order_type_ids.append(mapping["episode_order_type_id"])

    # backfill each dimension independently: a partially mapped set (say every
    # file has a season but none has an episode) must not have guessit's
    # seasons appended on top of the mapped ones, which would widen season_end
    # with values the user never chose.
    need_seasons = not seasons
    need_episodes = not episode_starts
    if need_seasons or need_episodes:
        for file_path in name_paths or ([primary_file] if primary_file else []):
            if file_path is None:
                continue
            parsed = guessit(file_path.name, options={"type": "episode"})
            if need_seasons:
                season = filename_season(file_path.name, parsed.get("season"))
                if season is not None:
                    seasons.append(season)
            if need_episodes:
                numbers = guessed_episodes(parsed.get("episode"))
                if numbers:
                    episode_start, episode_end = numbers[0], numbers[-1]
                    episode_starts.append(episode_start)
                    upper = episode_end if episode_end is not None else episode_start
                    episode_ends.append(upper)
                    episode_numbers.update(range(episode_start, upper + 1))

    season = min(seasons) if seasons else None
    season_end = max(seasons) if seasons else None
    episode_start = min(episode_starts) if episode_starts else None
    episode_end = max(episode_ends) if episode_ends else None
    episode_count = max(len(file_list), len(mappings), len(episode_starts))

    return SeriesReleaseInfo(
        media_type=media_input.media_type,
        input_path=media_input.input_path,
        primary_file=primary_file,
        title_path=(
            media_input.input_path if episode_count > 1 or is_disc else primary_file
        ),
        season=season,
        season_end=season_end,
        episode_start=episode_start,
        episode_end=episode_end,
        episode_numbers=tuple(sorted(episode_numbers)),
        episode_order_type_id=order_type_ids[0] if order_type_ids else None,
        episode_count=episode_count,
        episode_format=media_input.series_episode_format,
        input_is_directory=media_input.input_is_directory(),
    )


def describe_missing_upload_fields(release_info: SeriesReleaseInfo) -> str | None:
    """User-facing message for an unresolvable season/episode, or ``None``.

    Shared by the Series Match wizard page and the backend upload guard so the
    two can't drift on how the problem is explained.
    """
    missing = release_info.missing_upload_fields()
    if not missing:
        return None
    fields = " and ".join(f"{field} number" for field in missing)
    return (
        f"Could not determine the {fields} for this release, and trackers "
        "require it. Enter the missing value for each file on the Series "
        "Match page -- filenames using absolute episode numbering (e.g. "
        '"Anime Title - 087") or an air date instead of SxxExx can\'t be '
        "read automatically."
    )


def describe_multi_season_pack(release_info: SeriesReleaseInfo) -> str | None:
    """Warning for a pack spanning seasons on trackers that record only one.

    UNIT3D's StoreTorrentRequest makes ``season_number`` a required scalar, so
    a five-season pack is filed under whichever single season is sent -- the
    lowest, since ``build_series_release_info`` takes ``min()``. That is not
    wrong so much as lossy, and it is invisible unless someone says so: the
    release name the user sees still reads "S01-S05". Returns ``None`` for a
    single-season release, which is every release this does not apply to.

    Shared with the tracker wizard page so the wording lives beside
    ``describe_missing_upload_fields`` rather than being duplicated in the UI.
    """
    if not release_info.is_series:
        return None
    season = release_info.season
    season_end = release_info.season_end
    if season is None or season_end is None or season_end == season:
        return None
    return (
        f"This release covers seasons {season} to {season_end}, but the "
        "selected tracker(s) running UNIT3D record a single season per "
        f"upload. They will file it under season {season}."
        "\n\nThe release name and NFO still show the full range. "
        "Continue only if that tracker accepts multi-season packs filed "
        "this way."
    )


def _mapping_for_path(
    file_path: Path, mappings: dict[Any, dict[str, Any]]
) -> dict[str, Any]:
    if file_path in mappings:
        return mappings[file_path]
    file_path_str = str(file_path)
    if file_path_str in mappings:
        return mappings[file_path_str]
    for key, value in mappings.items():
        if str(key) == file_path_str or getattr(key, "name", None) == file_path.name:
            return value
    return {}
