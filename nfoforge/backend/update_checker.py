from dataclasses import dataclass, field
import platform
from typing import Any

import niquests
import semver

from nfoforge.backend.utils.http_client import new_http_session
from nfoforge.logger.nfo_forge_logger import LOG
from nfoforge.version import __version__, program_name

GITHUB_LATEST_RELEASE_URL = (
    "https://api.github.com/repos/jesterr0/NfoForge/releases/latest"
)
REQUEST_TIMEOUT_SECONDS = 10

_HEADERS = {
    "User-Agent": f"{program_name} v{__version__} ({platform.system()} {platform.release()})",
    "Accept": "application/vnd.github+json",
}


_DOWNLOADS = "https://github.com/jesterr0/NfoForge/releases/download/"


@dataclass(frozen=True, slots=True)
class Asset:
    """A file of a release. `sha256` is blank when GitHub names none."""

    name: str
    url: str
    size: int
    sha256: str


@dataclass(frozen=True, slots=True)
class Release:
    version: str
    url: str
    notes: str = ""
    assets: tuple[Asset, ...] = field(default=())


def _strip_v_prefix(value: str) -> str:
    value = value.strip()
    return value[1:] if value[:1] in ("v", "V") else value


def _parse_version(value: str) -> semver.VersionInfo | None:
    try:
        return semver.VersionInfo.parse(_strip_v_prefix(value))
    except ValueError:
        return None


def is_newer(version: str) -> bool:
    """Whether `version` is a later one than this."""
    current = _parse_version(str(__version__))
    latest = _parse_version(version)
    return current is not None and latest is not None and latest > current


def _assets(payload: dict[str, Any]) -> tuple[Asset, ...]:
    assets = []
    for item in payload.get("assets") or []:
        name, url = item.get("name"), item.get("browser_download_url")
        digest = str(item.get("digest") or "")
        if (
            isinstance(name, str)
            and isinstance(url, str)
            and url.startswith(_DOWNLOADS)
            and isinstance(item.get("size"), int)
        ):
            sha256 = digest.removeprefix("sha256:") if ":" in digest else ""
            assets.append(Asset(name, url, item["size"], sha256))
    return tuple(assets)


def fetch_release() -> Release | None:
    """Fetch the latest published NfoForge release from GitHub.

    Never raises. Returns it on success, else ``None`` -- any network failure, non-ok response, or unparseable payload
    is logged and swallowed, since this is a best-effort background check
    that must never disrupt startup.
    """
    session = new_http_session()
    try:
        with session.get(
            GITHUB_LATEST_RELEASE_URL,
            headers=_HEADERS,
            timeout=REQUEST_TIMEOUT_SECONDS,
        ) as response:
            if not response.ok:
                LOG.warning(
                    LOG.LOG_SOURCE.BE,
                    f"Update check failed: GitHub returned {response.status_code}",
                )
                return None
            payload: Any = response.json()
    except niquests.exceptions.RequestException as error:
        LOG.warning(LOG.LOG_SOURCE.BE, f"Update check request failed: {error}")
        return None
    finally:
        session.close()

    tag_name = payload.get("tag_name") if isinstance(payload, dict) else None
    html_url = payload.get("html_url") if isinstance(payload, dict) else None
    if not isinstance(tag_name, str) or not tag_name.strip():
        LOG.warning(LOG.LOG_SOURCE.BE, "Update check failed: missing tag_name")
        return None
    if not isinstance(html_url, str) or not html_url.strip():
        LOG.warning(LOG.LOG_SOURCE.BE, "Update check failed: missing html_url")
        return None
    return Release(
        _strip_v_prefix(tag_name),
        html_url.strip(),
        str(payload.get("body") or "").replace("\r\n", "\n")[:20_000],
        _assets(payload),
    )
