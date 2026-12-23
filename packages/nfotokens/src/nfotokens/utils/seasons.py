"""Season and episode numbers as a file's name gives them."""

import re
from typing import Any


def format_multi_season_range(season: int, season_end: int) -> str:
    """Render a multi-season numeric range as "01-S05" (no leading "S" on
    the start season).

    A name's template supplies the leading "S" itself, e.g.
    ``S{season_number|zfill(2)}``. Shared, so that whatever else writes a range
    of seasons cannot drift apart on how it is padded and joined.
    """
    return f"{season:02d}-S{season_end:02d}"


_SPECIALS_MARKER_RE = re.compile(
    r"(?i)(?:\bs00\b|\bs00e\d|season[ ._-]*0(?!\d)|\bspecials?\b)"
)


def filename_season(file_name: str, value: Any) -> int | None:
    """Season recovered from a filename, rejecting guessit's phantom season 0.

    guessit reads the leading digit of an absolute episode number as a season,
    so "Anime.Title.-.087.1080p..." parses as season 0 / episode 87. Season 0
    means specials, so taking guessit at its word would silently mis-categorize
    absolute-numbered anime instead of failing loudly. Only trust a 0 when the
    filename actually names a specials season -- a real "Show.S00E03" or
    "Show.Season.0" release still resolves to 0.
    """
    season = int_or_none(value)
    if season == 0 and not _SPECIALS_MARKER_RE.search(file_name):
        return None
    return season


def guessed_episodes(value: Any) -> list[int]:
    """guessit's episode value as numbers, lowest first.

    It gives a list for a file that spans several ("S01E01E02" -> [1, 2]), and
    a plain int otherwise.
    """
    values = value if isinstance(value, list | tuple) else [value]
    return sorted(n for n in map(int_or_none, values) if n is not None)


def int_or_none(value: Any) -> int | None:
    try:
        if value is None or value == "":
            return None
        return int(value)
    except (TypeError, ValueError):
        return None
