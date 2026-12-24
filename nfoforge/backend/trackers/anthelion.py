"""Anthelion, through its own API (one `api.php` for searching and uploading).

The site reads the title, poster, cast, codec, resolution and language from TMDB
and the MediaInfo itself, and refuses an upload that says otherwise. So only what
it cannot read for certain is sent beside them.
"""

from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from typing import Any
from urllib.parse import urlsplit

import flatbencode
from guessit import guessit
from niquests import RequestException, Response
from pymediainfo import MediaInfo
from tenacity import (
    Retrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from nfoforge.backend.trackers.utils import API_TRACKER_HEADERS
from nfoforge.backend.upload_retry import (
    RETRY_ATTEMPTS,
    TrumpOffer,
    TrumpPrompt,
    classify_upload_post_error,
)
from nfoforge.backend.utils import cancellation
from nfoforge.backend.utils.hdr_identity import resolve_hdr_identity
from nfoforge.backend.utils.http_client import new_http_session
from nfoforge.core.disc import DiscRelease
from nfoforge.enums.tracker_selection import TrackerSelection
from nfoforge.exceptions import TrackerError
from nfoforge.logger.nfo_forge_logger import LOG
from nfoforge.payloads.media_search import MediaSearchPayload
from nfoforge.payloads.tracker_search_result import TrackerSearchResult
from nfoforge.utils.secret_redaction import scrub_secrets

_API_URL = f"{TrackerSelection.ANTHELION.get_root_url()}api.php"
_HOST = urlsplit(_API_URL).hostname
_SESSION = new_http_session()

_MAX_TORRENT_SIZE = 257024
"""Bytes, as the site's upload page has it."""
_MAX_SCREENSHOTS = 4
_PNG_URL = re.compile(r"\S+\.png(\?\S*)?", re.IGNORECASE)
_FEATURE_MINUTES = 40
"""The upload page asks whether a film shorter than this is a short one."""

GENRES = (
    "action",
    "adventure",
    "animation",
    "comedy",
    "crime",
    "documentary",
    "drama",
    "family",
    "fantasy",
    "history",
    "horror",
    "music",
    "mystery",
    "romance",
    "sci.fi",
    "thriller",
    "war",
    "western",
)
"""What the upload page offers for a film that TMDB lists no genres for."""

_PAGE_SIZE = 100
_MAX_PAGES = 5

# guessit's names, and what the site calls the same thing
_SOURCES = {
    "Blu-ray": "BluRay",
    "Ultra HD Blu-ray": "BluRay",
    "Web": "WEB",
    "DVD": "DVD",
    "HD-DVD": "HDDVD",
    "Laserdisc": "LaserDisc",
    "HDTV": "HDTV",
    "Ultra HDTV": "HDTV",
    "TV": "TV",
    "Digital TV": "TV",
    "VHS": "VHS",
}
_EDITIONS = {
    "director": "Directors",
    "extended": "Extended",
    "uncut": "Uncut",
    "imax": "IMAX",
    "unrated": "Unrated",
    "remaster": "Remastered",
    "criterion": "Criterion",
}

# The regions NfoForge reads off a disc's name, as the site's own country codes.
# It refuses the upload for one that is no country, so any other is not sent.
_COUNTRIES = {
    "USA": "US",
    "CAN": "CA",
    "GBR": "GB",
    "UK": "GB",
    "IRL": "IE",
    "FRA": "FR",
    "GER": "DE",
    "DEU": "DE",
    "ITA": "IT",
    "ESP": "ES",
    "POR": "PT",
    "PRT": "PT",
    "NED": "NL",
    "NLD": "NL",
    "BEL": "BE",
    "AUT": "AT",
    "SUI": "CH",
    "CHE": "CH",
    "NOR": "NO",
    "SWE": "SE",
    "DEN": "DK",
    "DNK": "DK",
    "FIN": "FI",
    "POL": "PL",
    "CZE": "CZ",
    "HUN": "HU",
    "RUS": "RU",
    "TUR": "TR",
    "AUS": "AU",
    "NZL": "NZ",
    "JPN": "JP",
    "KOR": "KR",
    "CHN": "CN",
    "HKG": "HK",
    "TWN": "TW",
    "THA": "TH",
    "IND": "IN",
    "BRA": "BR",
    "MEX": "MX",
    "ARG": "AR",
}


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def _language(value: Any) -> str:
    """A language code without its region: "en" of "en-US"."""
    return str(value or "").split("-")[0].casefold()


def media_source(name: str) -> str | None:
    """The site's name for the source `name` states, or `None` for no one source."""
    found = {_SOURCES.get(str(item)) for item in _as_list(guessit(name).get("source"))}
    return found.pop() if len(found) == 1 else None


def release_flags(
    name: str,
    media_info: MediaInfo,
    media: MediaSearchPayload,
    edition: str | None = None,
    *,
    is_disc: bool = False,
) -> list[str]:
    """The site's flags for a release.

    `edition` is the user's own, and is taken over the one in `name`. An upload
    whose flags are not those the site finds is reported to its staff, so only
    what the name or the MediaInfo states is claimed.
    """
    guess = guessit(name)
    other = {str(item) for item in _as_list(guess.get("other"))}
    editions = (
        edition
        if edition is not None
        else " ".join(str(item) for item in _as_list(guess.get("edition")))
    ).casefold()
    flags = [flag for word, flag in _EDITIONS.items() if word in editions]

    dynamic_range = resolve_hdr_identity(media_info)
    if "HDR10" in dynamic_range:
        flags.append("HDR10")
    if dynamic_range.startswith("DV"):
        flags.append("DV")

    commentary, audio = [], []
    for track in media_info.audio_tracks:
        is_commentary = "commentary" in str(track.title or "").casefold()
        (commentary if is_commentary else audio).append(track)
    if any(
        "atmos" in str(track.commercial_name or "").casefold()
        or "JOC" in str(track.format_additionalfeatures or "")
        for track in audio
    ):
        flags.append("Atmos")
    original = _language((media.tmdb_data or {}).get("original_language"))
    languages = [_language(track.language) for track in audio]
    if (
        not is_disc  # the site never keeps it on a full disc
        and original not in {"", "en"}
        and languages
        and languages[0] == original
        and "en" in languages[1:]
    ):
        flags.append("EnglishDub")
    if commentary:
        flags.append("Commentary")

    if "Remux" in other:
        flags.append("Remux")
    if "3D" in other:
        flags.append("3D")
    return flags


def disc_country(region: str) -> str | None:
    """The site's code for a disc's region, or `None` for one it may refuse."""
    code = region.strip().upper()
    return code if code in _COUNTRIES.values() else _COUNTRIES.get(code)


def disc_report(disc: DiscRelease) -> dict[str, str]:
    """The field that describes a full disc: a Blu-ray's BDInfo Quick Summary,
    or the MediaInfo of a DVD's IFO."""
    field, text = (
        ("bdinfo", disc.bdinfo_summary)
        if disc.is_bluray
        else ("mediainfo", disc.ifo_mediainfo)
    )
    if not text:
        kind = "BDInfo" if disc.is_bluray else "IFO"
        raise TrackerError(f"Anthelion needs the disc's {kind} report")
    return {field: text}


def _resolution(media_info: MediaInfo) -> str | None:
    """The site's resolution tier, with interlaced counted as progressive."""
    if not media_info.video_tracks:
        return None
    video = media_info.video_tracks[0]
    try:
        width, height = int(video.width), int(video.height)
    except (TypeError, ValueError):
        return None
    if width > 1920 or height > 1088:
        return "2160p"
    if width > 1280 or height > 720:
        return "1080p"
    if width > 1024 or height > 576:
        return "720p"
    return "SD"


class Anthelion:
    """One upload, or a search. Keep it for every retry of the same upload: it
    knows when the site has the release and only its torrent is missing."""

    def __init__(
        self,
        api_key: str | None,
        timeout: int,
        confirm_trump: TrumpPrompt | None = None,
    ) -> None:
        self.api_key = api_key
        self.timeout = timeout
        # `None` when nobody can be asked: a trump is then never claimed
        self.confirm_trump = confirm_trump
        self._pending_download: str | None = None
        self.notice = ""
        """What the person should know about an upload that went through."""

    def _request(self, method: str, url: str = _API_URL, **kwargs: Any) -> Response:
        if not self.api_key:
            raise TrackerError("Missing API key for Anthelion")
        return _SESSION.request(
            method,
            url,
            headers={**API_TRACKER_HEADERS, "X-API-Key": self.api_key},
            timeout=self.timeout,
            allow_redirects=False,
            **kwargs,
        )

    def _safe_text(self, value: object) -> str:
        text = str(value)
        if self.api_key:
            text = text.replace(self.api_key, "[redacted]")
        return scrub_secrets(text)

    @staticmethod
    def _json(response: Response) -> dict[str, Any] | None:
        try:
            body = response.json()
        except ValueError:
            return None
        return body if isinstance(body, dict) else None

    # ----------------------------------------------------------------------
    # search
    # ----------------------------------------------------------------------
    def search(
        self, media: MediaSearchPayload, media_info: MediaInfo | None = None
    ) -> list[TrackerSearchResult]:
        """The film's torrents on the site, of the release's own resolution."""
        params: dict[str, Any] = {
            "action": "search",
            "t": "movie",
            "o": "json",
            "limit": _PAGE_SIZE,
        }
        if media.tmdb_id:
            params["tmdbid"] = media.tmdb_id
        elif media.imdb_id:
            params["imdbid"] = media.imdb_id
        else:
            raise TrackerError("Anthelion needs a TMDB or IMDb ID to search")

        items: list[dict[str, Any]] = []
        for page in range(_MAX_PAGES):
            found = self._search_page({**params, "offset": page * _PAGE_SIZE})
            items.extend(found)
            if len(found) < _PAGE_SIZE:
                break

        wanted = _resolution(media_info) if media_info else None
        return [
            self._result(item)
            for item in items
            if wanted is None or self._tier(item) in {None, wanted}
        ]

    def _search_page(self, params: dict[str, Any]) -> list[dict[str, Any]]:
        try:
            response = self._request("GET", params=params)
        except RequestException as error:
            raise TrackerError(
                f"Anthelion search failed: {self._safe_text(error)}"
            ) from None
        body = self._json(response)
        if response.status_code != 200 or body is None or body.get("error"):
            reason = (body or {}).get("error") or "unreadable answer"
            raise TrackerError(
                f"Anthelion search failed (HTTP {response.status_code}): "
                f"{self._safe_text(reason)}",
                status_code=response.status_code,
            )
        return [item for item in _as_list(body.get("item")) if isinstance(item, dict)]

    @staticmethod
    def _tier(item: dict[str, Any]) -> str | None:
        resolution = str(item.get("resolution") or "").casefold()
        if not resolution:
            return None
        if resolution in {"1080i", "1080p"}:
            return "1080p"
        return resolution if resolution in {"720p", "2160p"} else "SD"

    @staticmethod
    def _result(item: dict[str, Any]) -> TrackerSearchResult:
        def number(key: str) -> int | None:
            try:
                return int(item[key])
            except (KeyError, TypeError, ValueError):
                return None

        def text(key: str) -> str | None:
            return str(item[key]) if item.get(key) else None

        kind = " ".join(
            str(part)
            for part in (
                item.get("media"),
                item.get("resolution"),
                *_as_list(item.get("flags")),
            )
            if part
        )
        # `link` is left out: it is a download address with the user's key in it
        return TrackerSearchResult(
            name=text("fileName") or text("title"),
            url=text("guid"),
            release_type=kind or None,
            release_size=number("size"),
            seeders=number("seeders"),
            leechers=number("leechers"),
            grabs=number("grabs"),
            files=number("fileCount"),
            imdb_id=text("imdb"),
            tmdb_id=text("tmdb"),
            info_hash=text("infohash"),
        )

    # ----------------------------------------------------------------------
    # upload
    # ----------------------------------------------------------------------
    def upload(
        self,
        torrent_path: Path,
        *,
        name: str,
        nfo: str,
        media_info_text: str = "",
        media_info: MediaInfo,
        media: MediaSearchPayload,
        screenshots: list[str],
        release_group: str | None = None,
        edition: str | None = None,
        anonymous: bool = False,
        disc: DiscRelease | None = None,
        scene: bool = False,
        genres: list[str] | None = None,
        request_id: str | None = None,
    ) -> Path:
        """Upload, and return the torrent to seed. `name` is the file's or folder's.

        A full disc is described by its own report, not by `media_info_text`.
        `genres` are for a film that TMDB lists none for, and `request_id` is the
        request on the site that this fills.
        """
        if self._pending_download is not None:
            return self._download_with_retry(torrent_path)
        if not media.tmdb_id or not media.tmdb_id.isdecimal():
            raise TrackerError("Anthelion needs the film's TMDB ID")
        torrent = torrent_path.read_bytes()
        if len(torrent) > _MAX_TORRENT_SIZE:
            raise TrackerError(
                f"The .torrent file is {len(torrent) / 1024:.0f} KiB, and Anthelion "
                f"takes at most {_MAX_TORRENT_SIZE // 1024} KiB"
            )

        runtime = (media.tmdb_data or {}).get("runtime")
        is_short = isinstance(runtime, int) and 0 < runtime < _FEATURE_MINUTES
        data: dict[str, Any] = {
            "action": "upload",
            "tmdbid": media.tmdb_id,
            "type": "1" if is_short else "0",
            **(disc_report(disc) if disc else {"mediainfo": media_info_text}),
        }
        if disc is None:
            source = media_source(name)
        else:
            source = "BluRay" if disc.is_bluray else "DVD"
        optional = {
            "media": source,
            "disc_country": disc_country(disc.region) if disc else None,
            "flags[]": release_flags(
                name, media_info, media, edition, is_disc=disc is not None
            ),
            "releasegroup": release_group,
            "screenshots": "\n".join(self._usable_screenshots(screenshots)),
            "release_desc": nfo,
            "anonymous": "1" if anonymous else None,
            "scene": "1" if scene else None,
            "tags": ",".join(genres or ()),
            "requestid": request_id,
        }
        data.update({key: value for key, value in optional.items() if value})

        body = self._publish(data, torrent)
        cancellation.accepted()
        LOG.info(LOG.LOG_SOURCE.BE, "Anthelion accepted the upload")
        if notice := body.get("fillNotice"):
            LOG.info(LOG.LOG_SOURCE.BE, f"Anthelion: {self._safe_text(notice)}")
        if request_id:
            self.notice = self._fill_notice(request_id, body.get("requestFill"))
        # Only when the site had to change the torrent, which gives it another
        # hash: the one that was sent would not be seeded.
        if download := body.get("download"):
            self._pending_download = str(download)
            return self._download_with_retry(torrent_path)
        return torrent_path

    def _fill_notice(self, request_id: str, answer: Any) -> str:
        if isinstance(answer, dict) and answer.get("filled") is True:
            return f"Request {request_id} was filled"
        reason = answer.get("error") if isinstance(answer, dict) else None
        return (
            f"Request {request_id} was not filled: "
            f"{self._safe_text(reason or 'the site did not say why')}"
        )

    @staticmethod
    def _usable_screenshots(urls: list[str]) -> list[str]:
        usable = [url for url in urls if _PNG_URL.fullmatch(url)]
        if len(usable) < len(urls):
            LOG.warning(
                LOG.LOG_SOURCE.BE,
                f"Anthelion takes PNG screenshots only: {len(urls) - len(usable)} "
                "left out",
            )
        return usable[:_MAX_SCREENSHOTS]

    def _publish(self, data: dict[str, Any], torrent: bytes) -> dict[str, Any]:
        """Send the upload, and again as a trump for as long as the site offers
        that and the person says it is one."""
        status, body = self._post(data, torrent)
        while (
            self.confirm_trump is not None
            and status == 409
            and body is not None
            and (key := str(body.get("trump_key") or ""))
        ):
            reason = self.confirm_trump(
                TrumpOffer(
                    TrackerSelection.ANTHELION,
                    # the site explains here why a key it was sent did not do
                    " ".join(
                        self._safe_text(body[name])
                        for name in ("error", "key_error")
                        if isinstance(body.get(name), str) and body[name]
                    ).replace(key, "[redacted]"),
                    slot=self._safe_text(body.get("slot") or ""),
                    url=self._safe_text(body.get("dupe_url") or ""),
                )
            )
            if reason is None:
                raise TrackerError(
                    f"Not uploaded to Anthelion: {self._refusal(status, body)}",
                    status_code=status,
                    retryable=False,
                )
            trump = {"trump_key": key, "trump_reason": reason}
            status, body = self._post(
                {**data, **{name: value for name, value in trump.items() if value}},
                torrent,
            )
        return self._accepted(status, body)

    def _post(
        self, data: dict[str, Any], torrent: bytes
    ) -> tuple[int, dict[str, Any] | None]:
        try:
            response = self._request(
                "POST",
                data=data,
                files={
                    "file_input": (
                        "upload.torrent",
                        torrent,
                        "application/x-bittorrent",
                    )
                },
            )
        except RequestException as error:
            retryable, accepted = classify_upload_post_error(error)
            raise TrackerError(
                f"Upload to Anthelion failed: {self._safe_text(error)}",
                retryable=retryable,
                server_accepted=accepted,
            ) from None

        return response.status_code or 0, self._json(response)

    def _accepted(self, status: int, body: dict[str, Any] | None) -> dict[str, Any]:
        """The site's answer to an upload it took. Raises for any other."""
        if (
            200 <= status < 300
            and body is not None
            and not body.get("error")
            and str(body.get("status")).casefold() == "success"
        ):
            return body

        reason = self._refusal(status, body)
        # 503 is the site saying that nothing was saved. Any other 5xx, or an
        # answer that is neither a yes nor a no, leaves it open.
        refused = status in {429, 503} or 400 <= status < 500
        if 200 <= status < 300:
            refused = body is not None and bool(body.get("error"))
        raise TrackerError(
            f"Anthelion did not accept the upload (HTTP {status}): {reason}",
            status_code=status,
            retryable=status in {429, 503},
            server_accepted=not refused,
        )

    def _refusal(self, status: int, body: dict[str, Any] | None) -> str:
        if body is None:
            return "unreadable answer"
        # Picked by name. The rest of the body can hold a one-use trump key and a
        # download address with the user's key in it.
        reason = self._safe_text(body.get("error") or "no reason given")
        if page := body.get("dupe_url") or body.get("view"):
            reason = f"{reason} ({self._safe_text(page)})"
        if status == 409 and self.confirm_trump is None:
            reason = (
                f"{reason} If yours is a trump of it, upload it in an interactive run "
                "or on the site, which ask you to confirm that."
            )
        return reason

    def _download_with_retry(self, destination: Path) -> Path:
        return Retrying(
            retry=retry_if_exception_type(TrackerError),
            stop=stop_after_attempt(RETRY_ATTEMPTS),
            wait=wait_exponential(multiplier=0.5, min=0.5, max=4),
            reraise=True,
        )(self._download, destination)

    def _download(self, destination: Path) -> Path:
        temporary_path = None
        try:
            url = self._pending_download or ""
            parts = urlsplit(url)
            # the request carries the user's key
            if parts.scheme != "https" or parts.hostname != _HOST:
                raise ValueError("the download address is not on the site")
            response = self._request("GET", url)
            if response.status_code != 200:
                raise ValueError(f"HTTP {response.status_code}")
            content = response.content or b""
            torrent = flatbencode.decode(content)
            if not isinstance(torrent, dict) or b"info" not in torrent:
                raise ValueError("the answer is not a torrent")
            with NamedTemporaryFile(
                dir=destination.parent, suffix=".part", delete=False
            ) as stream:
                temporary_path = Path(stream.name)
                stream.write(content)
            temporary_path.replace(destination)
        except (RequestException, ValueError, OSError) as error:
            raise TrackerError(
                "Anthelion has the release, but its changed torrent could not be "
                f"downloaded: {self._safe_text(error)}",
                retryable=True,
                server_accepted=True,
                phase="download",
            ) from None
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
        return destination
