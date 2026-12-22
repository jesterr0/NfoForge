"""Whether a release is a scene one, from srrDB's public search."""

from __future__ import annotations

from dataclasses import dataclass
import re
from urllib.parse import quote

import niquests

from nfoforge.backend.utils.http_client import new_http_session
from nfoforge.logger.nfo_forge_logger import LOG

SRRDB_API = "https://api.srrdb.com/v1"
SRRDB_RELEASE = "https://www.srrdb.com/release/details/"

# a scene name is one word of these, ending in its group
_SCENE_NAME = re.compile(r"[A-Za-z0-9._()\-]+-[A-Za-z0-9_]+")


@dataclass(frozen=True, slots=True)
class SceneRelease:
    name: str
    url: str


class SrrdbError(RuntimeError):
    """srrDB could not be asked."""


def find_scene_release(
    name: str, timeout: int = 10, session: niquests.Session | None = None
) -> SceneRelease | None:
    """The scene release called exactly `name` (case aside), or None.

    A name that could not be a scene release's is never sent. Raises
    `SrrdbError` when there is no answer, which is not the same as a no.
    """
    if not _SCENE_NAME.fullmatch(name):
        return None
    own = session is None
    session = session or new_http_session()
    try:
        with session.get(
            f"{SRRDB_API}/search/r:{quote(name, safe='')}", timeout=timeout
        ) as response:
            response.raise_for_status()
            found = response.json()
    except (niquests.exceptions.RequestException, ValueError) as error:
        LOG.debug(LOG.LOG_SOURCE.BE, f"srrDB could not be asked: {error}")
        raise SrrdbError("srrDB could not be asked") from error
    finally:
        if own:
            session.close()
    results = found.get("results") if isinstance(found, dict) else None
    for row in results if isinstance(results, list) else ():
        release = str(row.get("release") or "") if isinstance(row, dict) else ""
        if release.casefold() == name.casefold():
            return SceneRelease(release, SRRDB_RELEASE + quote(release, safe=""))
    return None
