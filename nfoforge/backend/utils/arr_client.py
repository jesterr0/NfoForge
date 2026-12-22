"""What Radarr and Sonarr know a release as: they sorted it into a library, so
the title and IDs were settled there."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Any

import niquests

from nfoforge.backend.utils.http_client import new_http_session
from nfoforge.enums.media_type import MediaType
from nfoforge.logger.nfo_forge_logger import LOG
from nfoforge.utils.secret_redaction import scrub_secrets

_EPISODIC = re.compile(
    r"(?i)\bS\d{1,4}(?:E\d+)?|\b\d{1,2}x\d{2,3}\b|\b\d{4}\.\d\d\.\d\d\b"
)


class LibraryError(RuntimeError):
    """Radarr or Sonarr did not answer as expected; the message says how."""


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
    media_type: MediaType
    url: str
    api_key: str

    def match(self, release: str, timeout: int) -> LibraryMatch | None:
        """What it has in its library that a release of this name is of."""
        found = self._get("parse", timeout, title=release)
        kind = "movie" if self.media_type is MediaType.MOVIE else "series"
        item = found.get(kind)
        # only one in the library has an ID there
        if not isinstance(item, dict) or not item.get("id"):
            return None
        year = item.get("year")
        return LibraryMatch(
            str(item.get("title") or ""),
            year if isinstance(year, int) and year else None,
            self.media_type,
            tmdb_id=_id(item.get("tmdbId")),
            imdb_id=str(item.get("imdbId") or ""),
            tvdb_id=_id(item.get("tvdbId")),
        )

    def test(self, timeout: int) -> str:
        """What answers there, e.g. `Radarr 5.26.2`."""
        found = self._get("system/status", timeout)
        app = str(found.get("appName") or "")
        if app != self.name:
            raise LibraryError(f"That is {app or 'something else'}, not {self.name}")
        return f"{app} {found.get('version', '')}".strip()

    def _get(self, path: str, timeout: int, **params: str) -> dict[str, Any]:
        address = self.url.strip().rstrip("/")
        if "://" not in address:
            address = f"http://{address}"
        session = new_http_session()
        try:
            with session.get(
                f"{address}/api/v3/{path}",
                params=params,
                headers={"X-Api-Key": self.api_key.strip()},
                timeout=timeout,
                # the key is for this address alone; a login page is no answer
                allow_redirects=False,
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


def _id(value: object) -> str:
    return str(value) if isinstance(value, int) and value > 0 else ""


def likely_first(libraries: list[Library], release: str) -> list[Library]:
    """The one to ask first: Sonarr for a name with a season or episode."""
    wanted = MediaType.SERIES if _EPISODIC.search(release) else MediaType.MOVIE
    return sorted(libraries, key=lambda library: library.media_type is not wanted)
