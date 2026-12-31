from base64 import b64encode
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

import flatbencode
from niquests import RequestException, Response
from tenacity import (
    Retrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from nfoforge.backend.trackers.utils import (
    API_TRACKER_HEADERS,
    credentials_rejected,
)
from nfoforge.backend.upload_retry import RETRY_ATTEMPTS, classify_upload_post_error
from nfoforge.backend.utils import cancellation
from nfoforge.backend.utils.http_client import new_http_session
from nfoforge.enums.media_type import MediaType
from nfoforge.enums.tracker_selection import TrackerSelection
from nfoforge.exceptions import ProcessCancelled, TrackerError
from nfoforge.logger.nfo_forge_logger import LOG
from nfoforge.payloads.media_search import MediaSearchPayload
from nfoforge.payloads.tracker_search_result import TrackerSearchResult
from nfoforge.utils.secret_redaction import scrub_secrets

_ROOT = TrackerSelection.SPEEDAPP.get_root_url().rstrip("/")
_SESSION = new_http_session()
_CLEAR_STATUSES = frozenset({"free", "yours", "no_slot"})
_CONFLICT_STATUSES = frozenset(
    {"held", "full", "pack", "refused_group", "limit", "cooldown"}
)
_REQUIRED_SCOPES = frozenset({"torrent.upload", "torrent.download"})


class SpeedApp:
    def __init__(self, api_token: str | None, timeout: int) -> None:
        self.api_token = api_token
        self.timeout = timeout
        self.published_id: int | None = None
        self.uncertain_publish: TrackerError | None = None

    def _request(
        self, method: str, path: str, *, accept: str = "application/json", **kwargs: Any
    ) -> Response:
        if not self.api_token:
            raise TrackerError("SpeedApp requires a personal API token")
        return _SESSION.request(
            method,
            f"{_ROOT}{path}",
            headers={
                **API_TRACKER_HEADERS,
                "Accept": accept,
                "Authorization": f"Bearer {self.api_token}",
            },
            timeout=self.timeout,
            allow_redirects=False,
            **kwargs,
        )

    def _json(self, response: Response) -> dict[str, Any]:
        try:
            body = response.json()
        except ValueError:
            body = None
        if not isinstance(body, dict):
            raise TrackerError(
                f"SpeedApp returned an invalid response (HTTP {response.status_code})"
            )
        return body

    def _detail(self, body: dict[str, Any]) -> str:
        violations = body.get("violations")
        if isinstance(violations, list) and violations:
            detail = "; ".join(
                f"{item.get('propertyPath', '')}: {item.get('message', '')}".strip(": ")
                for item in violations
                if isinstance(item, dict)
            )
            if detail:
                return self._safe_text(detail)
        holder = body.get("holder")
        username = holder.get("username") if isinstance(holder, dict) else None
        held_by = (
            f"Held by {username}" if isinstance(username, str) and username else None
        )
        parts = (body.get("status"), body.get("reason"), body.get("detail"), held_by)
        return self._safe_text(
            " — ".join(
                dict.fromkeys(part for part in parts if isinstance(part, str) and part)
            )
        )

    def _safe_text(self, text: str) -> str:
        if self.api_token:
            text = text.replace(self.api_token, "[redacted]")
        return scrub_secrets(text)

    def _expect(self, response: Response, *statuses: int) -> dict[str, Any]:
        status_code = response.status_code
        if status_code == 401:
            raise TrackerError(
                credentials_rejected(
                    TrackerSelection.SPEEDAPP, "personal API token", status_code
                ),
                status_code=status_code,
                retryable=False,
            )
        if status_code not in statuses:
            try:
                detail = self._detail(self._json(response))
            except TrackerError:
                detail = ""
            suffix = f": {detail}" if detail else ""
            raise TrackerError(
                f"SpeedApp rejected the request (HTTP {response.status_code}){suffix}",
                status_code=response.status_code,
                retryable=status_code == 429
                or (status_code is not None and status_code >= 500),
            )
        return self._json(response)

    def _log_no_slot(self, body: dict[str, Any]) -> None:
        LOG.info(LOG.LOG_SOURCE.BE, f"SpeedApp reservation: {self._detail(body)}")

    def check(self, name: str) -> list[TrackerSearchResult]:
        self._validate_name(name)
        body = self._expect(
            self._request("GET", "/api/reservations/check", params={"name": name}), 200
        )
        status = body.get("status")
        if isinstance(status, str) and status in _CLEAR_STATUSES:
            if status == "no_slot":
                self._log_no_slot(body)
            return []
        if not isinstance(status, str) or status not in _CONFLICT_STATUSES:
            raise TrackerError(
                f"SpeedApp returned an unknown reservation decision: {self._detail(body)}"
            )
        reference = body.get("filledBy") if status == "full" else body.get("pack")
        torrent = reference.get("torrent") if isinstance(reference, dict) else None
        match = torrent.get("name") if isinstance(torrent, dict) else None
        detail = self._detail(body)
        label = (
            f"{self._safe_text(match)} ({detail})"
            if isinstance(match, str) and match
            else detail
        )
        return [TrackerSearchResult(name=label)]

    @staticmethod
    def _validate_name(name: str) -> None:
        if not name or len(name) > 255:
            raise TrackerError("SpeedApp requires a release name of 1–255 characters")

    def _check_upload_scopes(self) -> None:
        body = self._expect(self._request("GET", "/api/test"), 200)
        scopes = body.get("scopes")
        if not isinstance(scopes, list) or not all(
            isinstance(scope, str) for scope in scopes
        ):
            raise TrackerError("SpeedApp did not return the personal token's scopes")
        missing = _REQUIRED_SCOPES.difference(scopes)
        if missing:
            raise TrackerError(
                f"SpeedApp token is missing scopes: {', '.join(sorted(missing))}"
            )

    def _title_values(self, media: MediaSearchPayload) -> dict[str, Any]:
        if media.imdb_id:
            return {"imdbUrl": f"https://www.imdb.com/title/{media.imdb_id}/"}
        if not media.tmdb_id or not media.tmdb_id.isdecimal():
            return {}
        kind = "tv" if media.media_type is MediaType.SERIES else "movie"
        url = f"https://www.themoviedb.org/{kind}/{media.tmdb_id}"
        body = self._expect(
            self._request("GET", "/api/torrent_uploads/artworks", params={"q": url}),
            200,
        )
        artworks = body.get("artworks")
        if not isinstance(artworks, list):
            raise TrackerError("SpeedApp returned an invalid title lookup")
        artwork = artworks[0] if len(artworks) == 1 else None
        if not artworks:
            response = self._request(
                "POST", "/api/torrent_uploads/title_links", json={"link": url}
            )
            if response.status_code != 422:
                artwork = self._expect(response, 200).get("artwork")
        if isinstance(artwork, dict):
            artwork_id = artwork.get("id")
            if type(artwork_id) is int and artwork_id > 0:
                return {"artworkId": artwork_id}
        return {}

    def _reserve(
        self,
        result: dict[str, Any],
        file_info: dict[str, Any],
        media: MediaSearchPayload,
    ) -> int | None:
        payload = {"name": result["name"], "category": result["categoryId"]}
        if type(file_info.get("size")) is int:
            payload["size"] = file_info["size"]
        if media.imdb_id:
            payload["imdb"] = media.imdb_id
        if media.tmdb_id and media.tmdb_id.isdecimal():
            payload["tmdb"] = int(media.tmdb_id)
        response = self._request("POST", "/api/reservations", json=payload)
        if response.status_code == 200:
            return None
        body = self._expect(response, 201, 422)
        if response.status_code == 201:
            reservation_id = body.get("reservationId")
            reservation = body.get("reservation")
            if reservation_id is None and isinstance(reservation, dict):
                reservation_id = reservation.get("id")
            return reservation_id if type(reservation_id) is int else None
        if body.get("status") == "no_slot":
            self._log_no_slot(body)
            return None
        raise TrackerError(
            f"SpeedApp did not reserve the slot: {self._detail(body)}",
            status_code=response.status_code,
        )

    def _release(self, reservation_id: int | None) -> None:
        if reservation_id is None:
            return
        try:
            cleanup = self._request("DELETE", f"/api/reservations/{reservation_id}")
            if cleanup.status_code not in {200, 204, 404, 409}:
                raise TrackerError(f"HTTP {cleanup.status_code}")
        except (RequestException, TrackerError):
            LOG.warning(LOG.LOG_SOURCE.BE, "Could not release SpeedApp reservation")

    def _publish(
        self, draft: dict[str, Any], reservation_id: int | None
    ) -> dict[str, Any]:
        try:
            response = self._request("POST", "/api/torrent_uploads", json=draft)
        except ProcessCancelled:  # it was held back
            self._release(reservation_id)
            raise
        except RequestException as error:
            retryable, accepted = classify_upload_post_error(error)
            failure = TrackerError(
                "SpeedApp publish request failed",
                retryable=retryable,
                server_accepted=accepted,
            )
            if accepted:
                self.uncertain_publish = failure
            raise failure from None
        if response.status_code in {400, 401, 403, 410, 422, 429}:
            self._release(reservation_id)
            return self._expect(response, 201)
        try:
            return self._expect(response, 201)
        except TrackerError as error:
            failure = TrackerError(str(error), retryable=False, server_accepted=True)
            self.uncertain_publish = failure
            raise failure from None

    def upload(
        self,
        torrent_path: Path,
        *,
        name: str,
        nfo: str,
        media_info: str,
        media: MediaSearchPayload,
        screenshots: list[str],
    ) -> Path:
        if self.published_id is not None:
            return self._download_with_retry(torrent_path)
        if self.uncertain_publish is not None:
            raise self.uncertain_publish
        self._validate_name(name)
        self._check_upload_scopes()
        values = {"name": name, "mediaInfo": media_info, **self._title_values(media)}
        if nfo:
            values["nfo"] = b64encode(nfo.encode("utf-8")).decode("ascii")
        if screenshots:
            values["screenshots"] = [{"url": url} for url in screenshots]
        draft = {"filename": torrent_path.name, "values": values}
        preview = self._expect(
            self._request(
                "POST",
                "/api/torrent_uploads/previews",
                json={
                    **draft,
                    "file": b64encode(torrent_path.read_bytes()).decode("ascii"),
                },
            ),
            200,
        )
        problems = preview.get("problems")
        if not isinstance(problems, list):
            raise TrackerError("SpeedApp preview did not return validation results")
        errors = [
            str(problem.get("code", "unknown problem"))
            for problem in problems
            if isinstance(problem, dict)
            and str(problem.get("severity", "")).lower()
            in {"error", "fatal", "blocking"}
        ]
        if errors:
            raise TrackerError(
                f"SpeedApp preview rejected the release: {self._safe_text(', '.join(errors))}"
            )
        result, file_info, file_token = (
            preview.get("result"),
            preview.get("file"),
            preview.get("fileToken"),
        )
        if (
            not isinstance(result, dict)
            or not isinstance(result.get("name"), str)
            or not result["name"]
            or type(result.get("categoryId")) is not int
            or result["categoryId"] <= 0
            or not isinstance(file_info, dict)
            or not isinstance(file_token, str)
            or not file_token
        ):
            raise TrackerError(
                "SpeedApp preview did not resolve the release name, category and torrent"
            )
        values.update(name=result["name"], categoryId=result["categoryId"])
        reservation_id = self._reserve(result, file_info, media)
        published = self._publish({**draft, "fileToken": file_token}, reservation_id)
        torrent_id = published.get("id")
        if type(torrent_id) is not int or torrent_id <= 0:
            failure = TrackerError(
                "SpeedApp accepted the upload but returned no torrent ID",
                retryable=False,
                server_accepted=True,
            )
            self.uncertain_publish = failure
            raise failure
        cancellation.accepted()
        self.published_id = torrent_id
        if published.get("heldForReview"):
            LOG.info(
                LOG.LOG_SOURCE.BE, f"SpeedApp torrent {torrent_id} is held for review"
            )
        return self._download_with_retry(torrent_path)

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
            response = self._request(
                "GET",
                f"/api/torrents/{self.published_id}/download",
                accept="application/x-bittorrent",
            )
            if response.status_code != 200:
                raise ValueError(f"HTTP {response.status_code}")
            content = response.content
            if content is None:
                raise ValueError("response is missing torrent metadata")
            data = flatbencode.decode(content)
            if not isinstance(data, dict):
                raise ValueError("response is missing torrent metadata")
            info = data.get(b"info")
            if (
                not isinstance(info, dict)
                or not (data.get(b"announce") or data.get(b"announce-list"))
                or not info.get(b"name")
                or info.get(b"private") != 1
            ):
                raise ValueError("response is missing torrent metadata")
            with NamedTemporaryFile(
                dir=destination.parent, suffix=".part", delete=False
            ) as stream:
                temporary_path = Path(stream.name)
                stream.write(content)
            temporary_path.replace(destination)
        except (RequestException, ValueError, OSError) as error:
            raise TrackerError(
                f"SpeedApp torrent {self.published_id} was published but download failed: {self._safe_text(str(error))}",
                retryable=True,
                server_accepted=True,
                phase="download",
            ) from None
        finally:
            if temporary_path is not None:
                temporary_path.unlink(missing_ok=True)
        return destination
