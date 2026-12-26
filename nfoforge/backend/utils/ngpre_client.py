"""Whether a release is a scene one, from NGP.re's public exact-name lookup."""

from __future__ import annotations

from urllib.parse import quote

import niquests

from nfoforge.backend.utils.http_client import new_http_session
from nfoforge.backend.utils.srrdb_client import SCENE_NAME, SceneRelease
from nfoforge.logger.nfo_forge_logger import LOG

NGPRE_API = "https://ngp.re/api/public/release"
NGPRE_RELEASE = "https://ngp.re/release/"


class NgpreError(RuntimeError):
    """NGP.re could not be asked."""


def find_ngpre_release(
    name: str, timeout: int = 10, session: niquests.Session | None = None
) -> SceneRelease | None:
    """The scene release called exactly `name` (case aside), or None.

    NGP.re lists P2P releases too: those are not scene releases. A name that
    could not be a scene release's is never sent. Raises `NgpreError` when
    there is no answer, which is not the same as a no.
    """
    if not SCENE_NAME.fullmatch(name):
        return None
    own = session is None
    session = session or new_http_session()
    try:
        with session.get(
            f"{NGPRE_API}?name={quote(name, safe='')}", timeout=timeout
        ) as response:
            response.raise_for_status()
            found = response.json()
    except (niquests.exceptions.RequestException, ValueError) as error:
        LOG.debug(LOG.LOG_SOURCE.BE, f"NGP.re could not be asked: {error}")
        raise NgpreError("NGP.re could not be asked") from error
    finally:
        if own:
            session.close()
    row = found.get("data") if isinstance(found, dict) else None
    if not isinstance(row, dict) or row.get("source") != "scene":
        return None
    release = str(row.get("name") or "")
    if release.casefold() != name.casefold():
        return None
    return SceneRelease(release, NGPRE_RELEASE + quote(release, safe=""))
