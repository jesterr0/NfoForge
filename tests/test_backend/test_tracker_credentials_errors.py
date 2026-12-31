"""A refused credential must be named, whichever way the tracker refuses it."""

from pathlib import Path
from unittest.mock import MagicMock, patch

import niquests
import pytest

from nfoforge.backend.trackers.beyondhd import BHDSearch, BHDUploader
from nfoforge.backend.trackers.blutopia import BlutopiaSearch
from nfoforge.backend.trackers.hdb import HDBSearch
from nfoforge.backend.trackers.huno import HunoUploader
from nfoforge.backend.trackers.passthepopcorn import PTPSearch
from nfoforge.backend.trackers.speedapp import SpeedApp
from nfoforge.backend.trackers.torrentleech import TLSearch
from nfoforge.enums.media_type import MediaType
from nfoforge.exceptions import TrackerError

NOT_JSON = niquests.exceptions.JSONDecodeError("Expecting value", "<html>", 0)
BHD_REFUSAL = {
    "status_code": 0,
    "status_message": "Invalid API key: You must be granted a valid key.",
    "success": False,
}


def _response(status_code: int, body: object = NOT_JSON, text: str = "") -> MagicMock:
    response = MagicMock(
        status_code=status_code, ok=status_code < 400, reason="reason", text=text
    )
    if isinstance(body, Exception):
        response.json.side_effect = body
    else:
        response.json.return_value = body
    response.__enter__.return_value = response
    response.__exit__.return_value = False
    return response


def _hdb_search() -> object:
    return HDBSearch("user", "passkey").search(
        input_path=Path("Example.2026.mkv"),
        media_type=MediaType.MOVIE,
        mediainfo_obj=None,
    )


# Blutopia answers with an HTML page, its siblings with JSON.
@pytest.mark.parametrize("body", [NOT_JSON, {"message": "Unauthenticated."}])
def test_unit3d_search(body: object) -> None:
    with patch("niquests.Session.get", return_value=_response(401, body)):
        with pytest.raises(TrackerError, match="Blutopia rejected your API key") as e:
            BlutopiaSearch("key").search("Example.mkv")
    assert "Settings -> Trackers -> Blutopia" in str(e.value)


@pytest.mark.parametrize("body", [NOT_JSON, {"message": "Unauthenticated."}])
def test_unit3d_upload(body: object, tmp_path: Path) -> None:
    torrent = tmp_path / "release.torrent"
    torrent.write_bytes(b"torrent")
    uploader = HunoUploader(
        media_type=MediaType.MOVIE,
        api_key="key",
        torrent_file=torrent,
        input_path=tmp_path / "Example",
        media_file=tmp_path / "Example",
        mediainfo_obj=MagicMock(),
    )
    with (
        patch.object(HunoUploader, "_build_upload_payload", return_value={}),
        patch("niquests.Session.post", return_value=_response(401, body)),
        pytest.raises(TrackerError, match="HUNO rejected your API key") as e,
    ):
        uploader.upload(tracker_title="Example")
    assert e.value.status_code == 401
    assert e.value.retryable is False
    assert e.value.server_accepted is False


def test_beyondhd_search() -> None:
    with patch("niquests.Session.post", return_value=_response(200, BHD_REFUSAL)):
        with pytest.raises(TrackerError, match="BeyondHD rejected your API key"):
            BHDSearch("key").search(Path("Example.mkv"))


def test_beyondhd_upload(tmp_path: Path) -> None:
    uploader = BHDUploader(
        api_key="key",
        torrent_file=tmp_path / "release.torrent",
        input_path=tmp_path / "Example",
        media_file=tmp_path / "Example",
        media_type=MediaType.MOVIE,
    )
    with (
        patch.object(BHDUploader, "_build_upload_payload", return_value={}),
        patch.object(BHDUploader, "_files", return_value={}),
        patch("niquests.Session.post", return_value=_response(200, BHD_REFUSAL)),
        pytest.raises(TrackerError, match="BeyondHD rejected your API key"),
    ):
        uploader.upload(tracker_title="Example")


def test_hdb_search_does_not_report_a_refusal_as_no_duplicates() -> None:
    body = {"status": 5, "message": "Invalid authentication credentials"}
    with patch("niquests.Session.post", return_value=_response(200, body)):
        with pytest.raises(TrackerError, match="rejected your username or passkey"):
            _hdb_search()


def test_hdb_search_reports_other_refusals() -> None:
    body = {"status": 9, "message": "Something else"}
    with patch("niquests.Session.post", return_value=_response(200, body)):
        with pytest.raises(TrackerError, match="Something else"):
            _hdb_search()


def test_hdb_search_accepts_a_success_status() -> None:
    body = {"status": 0, "data": []}
    with patch("niquests.Session.post", return_value=_response(200, body)):
        assert _hdb_search() == []


@pytest.mark.parametrize(
    ("status_code", "text"), [(400, "Malformed Api Credentials"), (401, "")]
)
def test_ptp_search_and_group_lookup(status_code: int, text: str) -> None:
    response = _response(status_code, text=text)
    with patch("niquests.Session.get", return_value=response):
        with pytest.raises(TrackerError, match="rejected your API user or API key"):
            PTPSearch("user", "key").search("Example", 2026, "Example.mkv")
        with pytest.raises(TrackerError, match="rejected your API user or API key"):
            PTPSearch("user", "key").get_group_id("tt0000001")


def test_torrentleech_search(tmp_path: Path) -> None:
    search = TLSearch("user", "password", tmp_path, None)
    with (
        patch.object(TLSearch, "_login", return_value=False),
        patch("niquests.Session.get", return_value=_response(200)),
        pytest.raises(TrackerError, match="TorrentLeech rejected your username"),
    ):
        search.search(Path("Example.mkv"))


def test_speedapp() -> None:
    with patch("niquests.Session.request", return_value=_response(401)):
        with pytest.raises(TrackerError, match="rejected your personal API token"):
            SpeedApp("token", 1).check("Example.2026.1080p.WEB-DL.H.264-GRP")


def test_non_json_search_reports_the_http_status() -> None:
    with patch("niquests.Session.post", return_value=_response(502)):
        with pytest.raises(TrackerError, match="HTTP 502 .* was not JSON"):
            BHDSearch("key").search(Path("Example.mkv"))
