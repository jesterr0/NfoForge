from pathlib import Path
from unittest.mock import Mock, call

import flatbencode
from niquests import ReadTimeout
import pytest

from nfoforge.backend.trackers import speedapp
from nfoforge.exceptions import TrackerError
from nfoforge.payloads.media_search import MediaSearchPayload


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> tuple[speedapp.SpeedApp, Mock]:
    api = speedapp.SpeedApp("test-token", 5)
    request = Mock()
    monkeypatch.setattr(api, "_request", request)
    monkeypatch.setattr(speedapp, "RETRY_ATTEMPTS", 1)
    return api, request


def response(status: int, body: dict | None = None, content: bytes = b"") -> Mock:
    return Mock(status_code=status, content=content, json=Mock(return_value=body))


def upload(api: speedapp.SpeedApp, path: Path) -> Path:
    return api.upload(
        path,
        name="Movie.2026.1080p.WEB-DL-GRP",
        nfo="release notes",
        media_info="MediaInfo report",
        media=MediaSearchPayload(imdb_id="tt1234567"),
        screenshots=["https://images.example/screenshot.png"],
    )


@pytest.fixture
def torrent_path(tmp_path: Path) -> Path:
    path = tmp_path / "upload.torrent"
    path.write_bytes(b"original torrent")
    return path


def preview() -> Mock:
    return response(
        200,
        {
            "fileToken": "preview-token",
            "file": {"size": 123},
            "result": {"name": "Movie (2026) 1080p WEB-DL-GRP", "categoryId": 5},
            "problems": [],
        },
    )


def scopes(*values: str) -> Mock:
    return response(200, {"scopes": list(values)})


def test_read_only_check_allows_no_slot_and_shows_match(
    client: tuple[speedapp.SpeedApp, Mock],
) -> None:
    api, request = client
    request.side_effect = [
        response(200, {"status": "no_slot", "reason": "no_title"}),
        response(
            200,
            {
                "status": "full",
                "filledBy": {"torrent": {"id": 12, "name": "Existing release"}},
            },
        ),
    ]
    assert api.check("Movie.2026") == []
    assert api.check("Movie.2026")[0].name == "Existing release (full)"
    assert (
        request.call_args_list
        == [call("GET", "/api/reservations/check", params={"name": "Movie.2026"})] * 2
    )


def test_no_slot_publish_and_retry_only_the_personalized_download(
    client: tuple[speedapp.SpeedApp, Mock], torrent_path: Path
) -> None:
    api, request = client
    personalized = flatbencode.encode(
        {
            b"announce": b"https://tracker.example/announce",
            b"info": {b"name": b"Movie", b"private": 1},
        }
    )
    request.side_effect = [
        scopes("torrent.upload", "torrent.download"),
        preview(),
        response(422, {"status": "no_slot", "reason": "no_title"}),
        response(201, {"id": 42}),
        response(503),
        response(200, content=personalized),
    ]
    with pytest.raises(TrackerError, match="was published") as failure:
        upload(api, torrent_path)
    assert failure.value.phase == "download"
    assert failure.value.server_accepted
    assert torrent_path.read_bytes() == b"original torrent"
    assert upload(api, torrent_path) == torrent_path
    assert torrent_path.read_bytes() == personalized
    reserve, publish, download, retry = request.call_args_list[-4:]
    assert reserve.kwargs["json"] == {
        "name": "Movie (2026) 1080p WEB-DL-GRP",
        "category": 5,
        "size": 123,
        "imdb": "tt1234567",
    }
    assert publish.args == ("POST", "/api/torrent_uploads")
    assert publish.kwargs["json"]["fileToken"] == "preview-token"
    assert publish.kwargs["json"]["values"]["imdbUrl"].endswith("/tt1234567/")
    assert publish.kwargs["json"]["values"]["categoryId"] == 5
    assert "file" not in publish.kwargs["json"]
    assert (
        download
        == retry
        == call("GET", "/api/torrents/42/download", accept="application/x-bittorrent")
    )


@pytest.mark.parametrize(
    ("last_response", "message"),
    [
        (
            response(409, {"status": "held", "detail": "Reserved by another member"}),
            "held",
        ),
        (response(422, {"detail": "Invalid category"}), "Invalid category"),
    ],
)
def test_reservation_refusal_stops_before_publish(
    client: tuple[speedapp.SpeedApp, Mock],
    torrent_path: Path,
    last_response: Mock,
    message: str,
) -> None:
    api, request = client
    request.side_effect = [
        scopes("torrent.upload", "torrent.download"),
        preview(),
        last_response,
    ]
    with pytest.raises(TrackerError, match=message):
        upload(api, torrent_path)
    assert request.call_args.args == ("POST", "/api/reservations")


def test_timed_out_publish_cannot_be_submitted_again(
    client: tuple[speedapp.SpeedApp, Mock], torrent_path: Path
) -> None:
    api, request = client
    request.side_effect = [
        scopes("torrent.upload", "torrent.download"),
        preview(),
        response(201, {"status": "reserved", "reservationId": 9}),
        ReadTimeout(),
    ]
    for _ in range(2):
        with pytest.raises(TrackerError) as failure:
            upload(api, torrent_path)
        assert failure.value.server_accepted
    assert request.call_count == 4


def test_missing_download_scope_stops_before_publish(
    client: tuple[speedapp.SpeedApp, Mock], torrent_path: Path
) -> None:
    api, request = client
    request.return_value = scopes("torrent.upload")
    with pytest.raises(TrackerError, match="torrent.download"):
        upload(api, torrent_path)
    request.assert_called_once_with("GET", "/api/test")
