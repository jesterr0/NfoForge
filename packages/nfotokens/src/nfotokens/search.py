"""What a name or template is filled in from: what is known about the title."""

from dataclasses import dataclass
from typing import Any

from nfotokens.enums import MediaType
from nfotokens.utils.super_sub import normalize_super_sub


@dataclass(slots=True)
class MediaSearch:
    """A title's metadata. The `*_data` are the services' replies as they are:
    TMDB's movie or TV details, TVDB's extended series with its `episodes`."""

    media_type: MediaType | None = None
    imdb_id: str | None = None
    tmdb_id: str | None = None
    tmdb_data: dict[str, Any] | None = None
    tvdb_id: str | None = None
    tvdb_data: dict[str, Any] | None = None
    anilist_id: str | None = None
    anilist_data: dict[str, Any] | None = None
    mal_id: str | None = None
    title: str | None = None
    year: int | None = None
    original_title: str | None = None
    plot: str | None = None

    def fill_from_tmdb(self, title: str | None = None) -> None:
        """Set the titles, year and plot from `tmdb_data`. `title` wins over TMDB's."""
        tmdb_data = self.tmdb_data or {}
        self.title = self._normalized_title(
            self._first_string(
                title,
                tmdb_data.get("title"),
                tmdb_data.get("name"),
                self.title,
            )
        )
        self.original_title = self._normalized_title(
            self._first_string(
                tmdb_data.get("original_title"),
                tmdb_data.get("original_name"),
                self.original_title,
            )
        )
        self.year = self._tmdb_year(tmdb_data) or self.year
        self.plot = self._first_string(tmdb_data.get("overview"))

    @staticmethod
    def _normalized_title(value: str | None) -> str | None:
        """Fold TMDB's superscript/subscript digits down to plain digits.

        Callers normalize the title they hand in, but this method rebuilds
        both title fields from `tmdb_data`, so it has to normalize as well
        or the raw API string silently wins and reaches filenames and NFO
        output.
        """

        return normalize_super_sub(value) if value else value

    @staticmethod
    def _first_string(*values: object) -> str | None:
        for value in values:
            if isinstance(value, str) and value.strip():
                return value.strip()
        return None

    @staticmethod
    def _tmdb_year(tmdb_data: dict[str, Any]) -> int | None:
        date = tmdb_data.get("release_date") or tmdb_data.get("first_air_date")
        if isinstance(date, str):
            year = date.split("-", maxsplit=1)[0]
            return int(year) if year.isdigit() else None
        return None
