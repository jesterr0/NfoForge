"""What about a release is worth a second look before it goes out.

Nothing here stops a release. Each check says in a sentence what looks odd, for
the log and the release page, or returns nothing. The one a person has to
settle is a group a tracker does not take, which is asked per tracker.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from fnmatch import fnmatchcase
from pathlib import Path
from typing import Any

from nfoforge.config.models import AppConfig
from nfoforge.context.processing_context import ProcessingContext
from nfoforge.enums.tracker_selection import TrackerSelection
from nfotokens.settings import ClaimSwitches
from nfotokens.utils.filename_claims import detect_file_claims

_MOST_NAMED = 5

SCENE_RELEASE = "scene_release"
"""Where `shared_data.dynamic_data` has the scene release the files were found
to be, or "" for none. Without it, nobody has looked."""


TRACKER_GENRES = "tracker_genres"
"""Where `shared_data.dynamic_data` has the genres a person gave a film that
TMDB lists none for."""

TRACKER_REQUESTS = "tracker_requests"
"""Where `shared_data.dynamic_data` has the request each tracker's upload fills,
by `TrackerSelection` name."""


def _named(items: Sequence[str]) -> str:
    """The first few of `items`, and how many more there are."""
    more = len(items) - _MOST_NAMED
    text = ", ".join(items[:_MOST_NAMED])
    return f"{text} and {more} more" if more > 0 else text


# --------------------------------------------------------------------------
# scene releases
# --------------------------------------------------------------------------
def release_name(context: ProcessingContext) -> str:
    """The name a release goes by: a pack's folder or a movie's file."""
    media_input = context.media_input
    if len(media_input.file_list) == 1 and not media_input.is_disc():
        return media_input.file_list[0].stem
    path = media_input.require_input_path()
    return path.name if media_input.input_is_directory() else path.stem


def is_scene_release(context: ProcessingContext) -> bool:
    """Whether the release was found to be a scene one and still has its name."""
    found = str(context.shared_data.dynamic_data.get(SCENE_RELEASE) or "")
    return bool(found) and found.casefold() == release_name(context).casefold()


# --------------------------------------------------------------------------
# groups a tracker does not take
# --------------------------------------------------------------------------
def release_groups(context: ProcessingContext) -> list[str]:
    """The groups the release says it is from: the one it is named with, or
    those of its files when it keeps its name."""
    overrides = context.shared_data.dynamic_data.get("override_tokens") or {}
    if group := str(overrides.get("release_group") or "").strip():
        return [group]
    # read whatever the profile's switches say: they are about naming
    found = (
        detect_file_claims(path.stem, ClaimSwitches()).release_group
        for path in context.media_input.file_list
    )
    return list(dict.fromkeys(group for group in found if group))


def banned_groups(
    trackers: Iterable[TrackerSelection],
    settings: AppConfig,
    context: ProcessingContext,
) -> dict[str, str]:
    """Why each tracker that does not take this release's group is left out,
    by the tracker's name. The lists are the profile's own."""
    lists = settings.trackers.by_selection()
    asked = {
        tracker: lists[tracker].banned_groups
        for tracker in trackers
        if tracker in lists and lists[tracker].banned_groups
    }
    if not asked:
        return {}
    groups = release_groups(context)
    refused = {}
    for tracker, banned in asked.items():
        patterns = [pattern.casefold() for pattern in banned]
        hits = [
            group
            for group in groups
            if any(fnmatchcase(group.casefold(), pattern) for pattern in patterns)
        ]
        if hits:
            refused[str(tracker)] = (
                f"{_named(hits)} is on your list of banned groups for {tracker}"
                if len(hits) == 1
                else f"On your list of banned groups for {tracker}: {_named(hits)}"
            )
    return refused


# --------------------------------------------------------------------------
# a pack's files
# --------------------------------------------------------------------------
def _span(numbers: Sequence[int]) -> str:
    return ", ".join(f"E{number:02d}" for number in numbers)


def pack_notes(
    episodes: Mapping[Path, Mapping[str, Any]], labels: Mapping[Path, str]
) -> list[str]:
    """Files that look like they strayed into a pack, and episodes missing from
    the middle of a season."""
    if len(episodes) < 2:
        return []
    seasons = Counter(int(item["season"]) for item in episodes.values())
    regular = {season: count for season, count in seasons.items() if season > 0}
    if not regular:
        return []
    main = max(regular, key=lambda season: regular[season])
    notes = []
    for season, count in sorted(seasons.items()):
        # a pack of several whole seasons is meant to be one
        if season == main or (season > 0 and count * 3 > regular[main]):
            continue
        files = [
            labels.get(path, path.name)
            for path, item in episodes.items()
            if int(item["season"]) == season
        ]
        what = "a special" if season == 0 else f"season {season}"
        if count > 1:
            what = "specials" if season == 0 else what
            notes.append(
                f"{count} files are {what}, in a pack of season {main}: {_named(files)}"
            )
        else:
            notes.append(f"{files[0]} is {what}, in a pack of season {main}")

    for season, count in sorted(regular.items()):
        if count < 3:
            continue
        numbers = {
            int(number)
            for item in episodes.values()
            if int(item["season"]) == season
            for number in item.get("episode_list") or (item["episode"],)
        }
        missing = sorted(set(range(min(numbers), max(numbers))) - numbers)
        if missing and len(missing) <= len(numbers):
            shown = _span(missing[:_MOST_NAMED])
            more = len(missing) - _MOST_NAMED
            notes.append(
                f"Season {season} has no {shown}"
                + (f" and {more} more" if more > 0 else "")
            )
    return notes


# --------------------------------------------------------------------------
# a movie's length
# --------------------------------------------------------------------------
_THEATRICAL = "theatrical"
_LONGER_CUTS = ("extended",)


def _minutes(context: ProcessingContext) -> float | None:
    media_input = context.media_input
    if media_input.is_disc() or len(media_input.file_list) != 1:
        return None
    media_info = media_input.file_list_mediainfo.get(media_input.file_list[0])
    general = media_info.general_tracks if media_info else []
    try:
        return float(general[0].duration) / 60_000
    except (IndexError, TypeError, ValueError):
        return None


def film_length(context: ProcessingContext) -> dict[str, float] | None:
    """How many minutes a single file runs, and how many the film in it does,
    which is longer when it is sped up for PAL."""
    minutes = _minutes(context)
    if not minutes:
        return None
    film = minutes * 25 / 23.976 if _is_pal(context) else minutes
    return {"file": round(minutes, 1), "film": round(film, 1)}


def _is_pal(context: ProcessingContext) -> bool:
    """Whether it runs at 25 frames a second, as a film sped up for PAL does."""
    media_info = context.media_input.file_list_mediainfo.get(
        context.media_input.file_list[0]
    )
    video = media_info.video_tracks if media_info else []
    try:
        return abs(float(video[0].frame_rate) - 25) < 0.01
    except (IndexError, TypeError, ValueError):
        return False


def runtime_note(context: ProcessingContext, edition: str) -> str | None:
    """Why the file's length does not fit `edition`, or None when it does.

    TMDB gives one length for a film, nearly always the theatrical one. So this
    finds a longer cut that is not named as one, and an "Extended" that is no
    longer than the film; it cannot tell two longer cuts apart.
    """
    try:
        listed = float((context.media_search.tmdb_data or {}).get("runtime") or 0)
    except (TypeError, ValueError):
        return None
    actual = _minutes(context)
    if actual is None or listed < 40:  # shorts vary too much, and 0 is unknown
        return None
    if _is_pal(context):
        actual *= 25 / 23.976
    off = actual - listed
    lengths = f"It runs {round(actual)} minutes and TMDB lists {round(listed)}"
    named = edition.casefold()
    # credits and rounding account for a few minutes
    if off > max(5.0, listed * 0.04):
        if not named:
            return f"{lengths}. If this is a longer cut, set its edition"
        if _THEATRICAL in named:
            return f"{lengths}, which is long for a theatrical cut"
    elif off < -max(10.0, listed * 0.08):
        return f"{lengths}. Check that it is complete, and the right film"
    elif abs(off) < 2 and any(cut in named for cut in _LONGER_CUTS):
        return f"{lengths}, so it may not be the {edition}"
    return None
