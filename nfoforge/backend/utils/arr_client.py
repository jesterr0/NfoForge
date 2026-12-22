"""What Radarr, Sonarr and Scryer know a release as: they sorted it into a
library, so the title and IDs were settled there."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any
import unicodedata

from guessit import guessit
import niquests

from nfoforge.backend.utils.http_client import new_http_session
from nfoforge.enums.media_type import MediaType
from nfoforge.logger.nfo_forge_logger import LOG
from nfoforge.utils.secret_redaction import scrub_secrets

_EPISODIC = re.compile(
    r"(?i)\bS\d{1,4}(?:E\d+)?|\b\d{1,2}x\d{2,3}\b|\b\d{4}\.\d\d\.\d\d\b"
)


class LibraryError(RuntimeError):
    """One of them did not answer as expected; the message says how."""


@dataclass(frozen=True, slots=True)
class LibraryMatch:
    title: str
    year: int | None
    media_type: MediaType
    tmdb_id: str = ""
    imdb_id: str = ""
    tvdb_id: str = ""


@dataclass(frozen=True, slots=True)
class Library:
    """One Radarr or Sonarr."""

    name: str
    media_type: MediaType | None
    """What it has; None for both."""
    url: str
    api_key: str
    app: str = ""
    """What answers there, when it goes by a name of the user's."""

    def match(self, release: str, timeout: int) -> LibraryMatch | None:
        """What it has in its library that a release of this name is of."""
        found = self._ask("GET", "api/v3/parse", timeout, params={"title": release})
        kind = "movie" if self.media_type is MediaType.MOVIE else "series"
        item = found.get(kind)
        # only one in the library has an ID there
        if not isinstance(item, dict) or not item.get("id"):
            return None
        year = item.get("year")
        return LibraryMatch(
            str(item.get("title") or ""),
            year if isinstance(year, int) and year else None,
            MediaType.MOVIE if kind == "movie" else MediaType.SERIES,
            tmdb_id=_id(item.get("tmdbId")),
            imdb_id=str(item.get("imdbId") or ""),
            tvdb_id=_id(item.get("tvdbId")),
        )

    def test(self, timeout: int) -> str:
        """What answers there, e.g. `Radarr 5.26.2`."""
        found = self._ask("GET", "api/v3/system/status", timeout)
        app = str(found.get("appName") or "")
        wanted = self.app or self.name
        if app != wanted:
            raise LibraryError(f"That is {app or 'something else'}, not {wanted}")
        return f"{app} {found.get('version', '')}".strip()

    def _key(self) -> dict[str, str]:
        return {"X-Api-Key": self.api_key.strip()}

    def _ask(self, method: str, path: str, timeout: int, **more: Any) -> dict[str, Any]:
        address = self.url.strip().rstrip("/")
        if "://" not in address:
            address = f"http://{address}"
        session = new_http_session()
        try:
            with session.request(
                method,
                f"{address}/{path}",
                headers=self._key(),
                timeout=timeout,
                # the key is for this address alone; a login page is no answer
                allow_redirects=False,
                **more,
            ) as reply:
                if reply.status_code == 401:
                    raise LibraryError(f"{self.name} does not accept the API key")
                if reply.status_code != 200:
                    raise LibraryError(f"{self.name} answered {reply.status_code}")
                found = reply.json()
        except niquests.exceptions.JSONDecodeError:
            raise LibraryError(f"No {self.name} answers at that address") from None
        except niquests.exceptions.RequestException as error:
            LOG.debug(LOG.LOG_SOURCE.BE, f"{self.name}: {scrub_secrets(str(error))}")
            raise LibraryError(f"{self.name} could not be reached") from None
        finally:
            session.close()
        if not isinstance(found, dict):
            raise LibraryError(f"No {self.name} answers at that address")
        return found


_TITLES = """query ($query: String!) {
  titles(query: $query, limit: 50) {
    items { name aliases year facet imdbId externalIds { source kind value } }
  }
}"""


class Scryer(Library):
    """A Scryer, which has movies, series and anime. It does not read a
    release's name for others, so its titles are searched and compared here."""

    __slots__ = ()

    def match(self, release: str, timeout: int) -> LibraryMatch | None:
        read = guessit(release, {"excludes": ["language"]})
        title, year = read.get("title"), read.get("year")
        if not isinstance(title, str):
            return None
        series = read.get("type") == "episode" or bool(_EPISODIC.search(release))
        found = self._query(_TITLES, timeout, query=title)
        items = (found.get("titles") or {}).get("items") or []
        wanted = _plain(title)
        same = [
            item
            for item in items
            if (item.get("facet") != "MOVIE") == series
            and wanted
            in map(_plain, (item.get("name") or "", *(item.get("aliases") or ())))
        ]
        if isinstance(year, int):
            dated = [item for item in same if item.get("year") == year]
            # a movie's year differs by one between a festival and its release
            near = [
                item
                for item in same
                if not series and abs((item.get("year") or 0) - year) == 1
            ]
            same = dated or near
        if len(same) != 1:
            return None  # not there, or no telling which
        item = same[0]
        kinds = ("series", "tv") if series else ("movie",)
        ids = {
            external["source"].casefold(): str(external["value"])
            for external in item.get("externalIds") or ()
            if external.get("kind") in (None, "title", "anime", *kinds)
        }
        return LibraryMatch(
            str(item["name"]),
            item.get("year") or None,
            MediaType.SERIES if series else MediaType.MOVIE,
            tmdb_id=ids.get("tmdb", ""),
            imdb_id=str(item.get("imdbId") or ids.get("imdb", "")),
            tvdb_id=ids.get("tvdb", ""),
        )

    def test(self, timeout: int) -> str:
        found = self._query("{ me { username } }", timeout)
        if not found.get("me"):
            raise LibraryError(f"{self.name} does not accept the API key")
        return self.app or self.name

    def _key(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.api_key.strip()}"}

    def _query(self, asked: str, timeout: int, **variables: str) -> dict[str, Any]:
        reply = self._ask(
            "POST", "graphql", timeout, json={"query": asked, "variables": variables}
        )
        errors = reply.get("errors")
        data = reply.get("data")
        if errors:
            LOG.debug(LOG.LOG_SOURCE.BE, f"{self.name}: {scrub_secrets(str(errors))}")
            code = ""
            if isinstance(errors, list) and isinstance(errors[0], dict):
                code = str((errors[0].get("extensions") or {}).get("code") or "")
            if code == "AUTHENTICATION_REQUIRED":
                raise LibraryError(f"{self.name} does not accept the API key")
            if code == "UNAUTHORIZED":
                raise LibraryError(f"The API key may not see {self.name}'s library")
            raise LibraryError(f"{self.name} did not understand the question")
        if not isinstance(data, dict):
            raise LibraryError(f"No {self.name} answers at that address")
        return data


def _plain(title: str) -> str:
    """A title without what a release name leaves out or writes differently."""
    text = unicodedata.normalize("NFKD", title.casefold()).replace("&", "and")
    return "".join(char for char in text if char.isalnum())


def _id(value: object) -> str:
    return str(value) if isinstance(value, int) and value > 0 else ""


def likely_first(libraries: list[Library], release: str) -> list[Library]:
    """The one to ask first: Sonarr for a name with a season or episode."""
    wanted = MediaType.SERIES if _EPISODIC.search(release) else MediaType.MOVIE
    return sorted(
        libraries, key=lambda library: library.media_type not in (wanted, None)
    )


def library_at(which: str, url: str, api_key: str, name: str = "") -> Library:
    """A library of the app that the settings call `which`, by the name the
    user gave it."""
    app = which.capitalize()
    if which == "scryer":
        return Scryer(name or app, None, url, api_key, app)
    kind = MediaType.MOVIE if which == "radarr" else MediaType.SERIES
    return Library(name or app, kind, url, api_key, app)
