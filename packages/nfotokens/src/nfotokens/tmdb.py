"""A title's metadata from TMDB, with a key of your own."""

from __future__ import annotations

from collections.abc import Iterable
import json
import re
from typing import Any
import urllib.error
import urllib.parse
import urllib.request

from nfotokens.enums import MediaType
from nfotokens.errors import NfoTokensError
from nfotokens.search import MediaSearch
from nfotokens.version import __version__

API = "https://api.themoviedb.org/3"
_REFERENCE = re.compile(r"(?:https?://\S*?/)?(?:(movie|tv)[:/])?(\d+)(?:-[^/]*)?/?$")


class TmdbError(NfoTokensError):
    """TMDB cannot be reached, or does not have what was asked for."""


def parse_reference(text: str) -> tuple[MediaType | None, str]:
    """`603`, `movie:603`, `tv/1396` or a page's address, as (type, id)."""
    match = _REFERENCE.match(text.strip().partition("?")[0])
    if match is None:
        raise TmdbError(f"{text!r} is no TMDB id; write 603, movie:603 or tv:1396")
    kind = {"movie": MediaType.MOVIE, "tv": MediaType.SERIES}.get(match[1] or "")
    return kind, match[2]


def fetch(
    tmdb_id: str,
    media_type: MediaType,
    key: str,
    *,
    language: str = "en-US",
    seasons: Iterable[int] = (),
    timeout: float = 20,
) -> MediaSearch:
    """Look a title up.

    Args:
        key: Your TMDB API key, or its longer read access token.
        seasons: For a series, the seasons whose episodes' titles and dates are
            wanted.
    """
    kind = "tv" if media_type is MediaType.SERIES else "movie"

    def get(path: str, **more: str) -> dict[str, Any]:
        return _get(f"/{kind}/{tmdb_id}{path}", key, {"language": language, **more}, timeout)  # fmt: skip

    data = get("", append_to_response="external_ids")
    external = data.get("external_ids") or {}
    search = MediaSearch(
        media_type=media_type,
        tmdb_id=str(tmdb_id),
        tmdb_data=data,
        imdb_id=data.get("imdb_id") or external.get("imdb_id"),
        tvdb_id=str(external["tvdb_id"]) if external.get("tvdb_id") else None,
    )
    search.fill_from_tmdb()
    if media_type is MediaType.SERIES:
        search.tvdb_data = {
            "firstAired": data.get("first_air_date") or "",
            "episodes": [
                {
                    "seasonNumber": episode.get("season_number"),
                    "number": episode.get("episode_number"),
                    "name": episode.get("name"),
                    "aired": episode.get("air_date") or "",
                }
                for season in sorted(set(seasons))
                for episode in get(f"/season/{season}").get("episodes") or []
            ],
        }
    return search


def _get(path: str, key: str, query: dict[str, str], timeout: float) -> dict[str, Any]:
    headers = {"Accept": "application/json", "User-Agent": f"nfotokens/{__version__}"}
    # the key goes nowhere but the request: no message below repeats the address
    if len(key) > 64:
        headers["Authorization"] = f"Bearer {key}"
    else:
        query = {**query, "api_key": key}
    request = urllib.request.Request(  # noqa: S310 - always https, above
        f"{API}{path}?{urllib.parse.urlencode(query)}", headers=headers
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as reply:  # noqa: S310
            data = json.load(reply)
    except urllib.error.HTTPError as error:
        reason = {
            401: "TMDB refused the API key",
            404: f"TMDB has nothing at {path}",
            429: "TMDB asks to slow down; try again in a minute",
        }.get(error.code, f"TMDB answered {error.code}")
        raise TmdbError(reason) from None
    except (OSError, ValueError) as error:
        raise TmdbError(f"TMDB could not be read ({type(error).__name__})") from None
    if not isinstance(data, dict):
        raise TmdbError("TMDB answered with something unexpected")
    return data
