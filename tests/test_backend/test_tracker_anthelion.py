from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import Mock

import flatbencode
from niquests import ConnectTimeout, ReadTimeout
from pymediainfo import MediaInfo
import pytest

from nfoforge.backend.process import ProcessBackEnd
from nfoforge.backend.trackers import anthelion
from nfoforge.backend.trackers.anthelion import (
    Anthelion,
    disc_country,
    media_source,
    release_flags,
)
from nfoforge.backend.upload_retry import TrumpOffer
from nfoforge.core.disc import DiscRelease
from nfoforge.enums.media_type import MediaType
from nfoforge.enums.tracker_selection import TrackerSelection
from nfoforge.exceptions import TrackerError
from nfoforge.payloads.media_search import MediaSearchPayload
from nfotokens.disc.model import DiscType
from nfotokens.disc.naming import DISC_REGIONS
from nfotokens.disc.size import DiscSize
from nfotokens.media import ImageUploadData

KEY = "my-secret-key"
NAME = "Movie.2020.1080p.BluRay.x264-GRP.mkv"
DOWNLOAD = "https://anthelion.me/api.php?action=download&id=5"


def track(**values: Any) -> SimpleNamespace:
    names = (
        "title",
        "language",
        "commercial_name",
        "format_additionalfeatures",
        "other_hdr_format",
        "transfer_characteristics",
        "width",
        "height",
    )
    return SimpleNamespace(**{**dict.fromkeys(names), **values})


def mediainfo(*audio: SimpleNamespace, **video: Any) -> MediaInfo:
    video = {"width": 1920, "height": 800, **video}
    return cast(
        MediaInfo,
        SimpleNamespace(video_tracks=[track(**video)], audio_tracks=list(audio)),
    )


def film(**tmdb: Any) -> MediaSearchPayload:
    return MediaSearchPayload(tmdb_id="603", tmdb_data=tmdb)


def response(status: int, body: Any = None, content: bytes = b"") -> Mock:
    json = Mock(side_effect=ValueError) if body is None else Mock(return_value=body)
    return Mock(status_code=status, content=content, json=json)


@pytest.fixture
def request_mock(monkeypatch: pytest.MonkeyPatch) -> Mock:
    request = Mock()
    monkeypatch.setattr(anthelion._SESSION, "request", request)
    monkeypatch.setattr(anthelion, "RETRY_ATTEMPTS", 1)
    return request


@pytest.fixture
def torrent_path(tmp_path: Path) -> Path:
    path = tmp_path / "upload.torrent"
    path.write_bytes(b"original torrent")
    return path


def upload(api: Anthelion, path: Path, **changes: Any) -> Path:
    values: dict[str, Any] = {
        "name": NAME,
        "nfo": "notes",
        "media_info_text": "General\nVideo",
        "media_info": mediainfo(track(language="en")),
        "media": film(runtime=120),
        "screenshots": [],
    }
    return api.upload(path, **{**values, **changes})


# --------------------------------------------------------------------------
# what a release is
# --------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("name", "expected"),
    [
        (NAME, "BluRay"),
        ("Movie.2020.2160p.UHD.BluRay.REMUX.HEVC-GRP.mkv", "BluRay"),
        ("Movie.2020.1080p.WEB-DL.H.264-GRP.mkv", "WEB"),
        ("Movie.1990.NTSC.DVDRip-GRP.mkv", "DVD"),
        ("Movie.2020-GRP.mkv", None),
        ("Movie.1990.VHS.LaserDisc-GRP.mkv", None),
    ],
)
def test_source(name: str, expected: str | None) -> None:
    assert media_source(name) == expected


@pytest.mark.parametrize(
    ("name", "edition", "expected"),
    [
        ("Uncut.Gems.2019.1080p.BluRay.x264-GRP.mkv", None, []),
        (
            "Movie.2020.Directors.Cut.1080p.BluRay.REMUX.AVC-GRP.mkv",
            None,
            ["Directors", "Remux"],
        ),
        (
            "Movie.2020.IMAX.Extended.Unrated.1080p.WEB-DL.H.264-GRP.mkv",
            None,
            ["Extended", "IMAX", "Unrated"],
        ),
        (NAME, "Criterion Remastered", ["Remastered", "Criterion"]),
        ("Movie.2020.Extended.1080p.BluRay.x264-GRP.mkv", "", []),
        ("Movie.2010.3D.1080p.BluRay.x264-GRP.mkv", None, ["3D"]),
    ],
)
def test_flags_of_a_name(name: str, edition: str | None, expected: list[str]) -> None:
    assert release_flags(name, mediainfo(), film(), edition) == expected


@pytest.mark.parametrize(
    ("hdr", "expected"),
    [
        ("Dolby Vision, Version 1.0, dvhe.08.06, HDR10 compatible", ["HDR10", "DV"]),
        ("Dolby Vision, Version 1.0, dvhe.05.06", ["DV"]),
        ("SMPTE ST 2094 App 4, HDR10+ Profile B compatible", ["HDR10"]),
    ],
)
def test_flags_of_a_dynamic_range(hdr: str, expected: list[str]) -> None:
    assert release_flags(NAME, mediainfo(other_hdr_format=[hdr]), film()) == expected


@pytest.mark.parametrize(
    ("original", "languages", "is_dub"),
    [
        ("ja", ["ja", "en"], True),
        ("ja", ["ja", "en-US"], True),
        ("ja", ["en", "ja"], False),
        ("ja", ["ja"], False),
        ("en", ["en", "en"], False),
        ("", ["ja", "en"], False),
    ],
)
def test_english_dub(original: str, languages: list[str], is_dub: bool) -> None:
    media_info = mediainfo(*(track(language=language) for language in languages))
    flags = release_flags(NAME, media_info, film(original_language=original))
    assert ("EnglishDub" in flags) is is_dub


def test_a_commentary_is_neither_a_dub_nor_atmos() -> None:
    media_info = mediainfo(
        track(language="ja"),
        track(
            language="en",
            title="Director's Commentary",
            commercial_name="Dolby Digital Plus with Dolby Atmos",
        ),
    )
    flags = release_flags(NAME, media_info, film(original_language="ja"))
    assert flags == ["Commentary"]


def test_atmos() -> None:
    media_info = mediainfo(track(commercial_name="Dolby TrueHD with Dolby Atmos"))
    assert release_flags(NAME, media_info, film()) == ["Atmos"]


# --------------------------------------------------------------------------
# search
# --------------------------------------------------------------------------
def test_search_keeps_the_same_resolution_and_no_key(request_mock: Mock) -> None:
    item = {
        "guid": "https://anthelion.me/torrents.php?torrentid=1",
        "link": f"https://anthelion.me/api.php?action=download&api_key={KEY}",
        "media": "BluRay",
        "flags": ["Remux"],
        "size": "123",
    }
    request_mock.return_value = response(
        200,
        {
            "item": [
                {**item, "fileName": "same", "resolution": "1080i"},
                {**item, "fileName": "other", "resolution": "2160p"},
                {**item, "fileName": "unknown"},
            ]
        },
    )
    results = Anthelion(KEY, 5).search(film(), mediainfo())

    assert [result.name for result in results] == ["same", "unknown"]
    assert results[0].release_type == "BluRay 1080i Remux"
    assert results[0].release_size == 123
    assert KEY not in repr(results)
    call = request_mock.call_args
    assert call.kwargs["params"]["tmdbid"] == "603"
    assert call.kwargs["headers"]["X-API-Key"] == KEY
    assert request_mock.call_count == 1


def test_search_reads_every_page(request_mock: Mock) -> None:
    request_mock.side_effect = [
        response(200, {"item": [{"fileName": "a"}] * 100}),
        response(200, {"item": {"fileName": "b"}}),
    ]
    assert len(Anthelion(KEY, 5).search(film())) == 101
    assert request_mock.call_args.kwargs["params"]["offset"] == 100


def test_search_failure_is_not_an_empty_result(request_mock: Mock) -> None:
    request_mock.return_value = response(
        403, {"status": "failure", "error": f"Unrecognized key {KEY}"}
    )
    with pytest.raises(TrackerError, match="Unrecognized key") as error:
        Anthelion(KEY, 5).search(film())
    assert KEY not in str(error.value)


# --------------------------------------------------------------------------
# upload
# --------------------------------------------------------------------------
def test_upload_sends_the_release(request_mock: Mock, torrent_path: Path) -> None:
    request_mock.return_value = response(201, {"status": "success"})
    shots = [f"https://img.example/{number}.png" for number in range(5)]
    result = upload(
        Anthelion(KEY, 5),
        torrent_path,
        screenshots=["https://img.example/no.jpg", *shots],
        release_group="GRP",
        anonymous=True,
        scene=True,
    )

    assert result == torrent_path
    assert torrent_path.read_bytes() == b"original torrent"
    call = request_mock.call_args
    assert call.args == ("POST", "https://anthelion.me/api.php")
    assert call.kwargs["data"] == {
        "action": "upload",
        "tmdbid": "603",
        "type": "0",
        "mediainfo": "General\nVideo",
        "media": "BluRay",
        "releasegroup": "GRP",
        "screenshots": "\n".join(shots[:4]),
        "release_desc": "notes",
        "anonymous": "1",
        "scene": "1",
    }
    assert call.kwargs["files"]["file_input"][1] == b"original torrent"


def disc_of(disc_type: DiscType, **values: Any) -> DiscRelease:
    return DiscRelease(disc_type, next(iter(DiscSize)), uhd=False, **values)


def test_only_a_region_that_is_a_country_is_sent() -> None:
    assert [region for region in DISC_REGIONS if disc_country(region) is None] == [
        "EUR"
    ]
    assert disc_country("gb") == "GB"
    assert disc_country("GER") == "DE"
    assert [disc_country(region) for region in ("", "FREE", "EU", "B")] == [None] * 4


@pytest.mark.parametrize(
    ("disc", "expected"),
    [
        (
            disc_of(DiscType.BDMV, bdinfo_summary="Disc Label: MOVIE", region="GBR"),
            {"bdinfo": "Disc Label: MOVIE", "media": "BluRay", "disc_country": "GB"},
        ),
        (
            disc_of(DiscType.DVD, ifo_mediainfo="IFO report", vob_mediainfo="VOB"),
            {"mediainfo": "IFO report", "media": "DVD"},
        ),
    ],
)
def test_a_full_disc(
    request_mock: Mock, torrent_path: Path, disc: DiscRelease, expected: dict[str, str]
) -> None:
    request_mock.return_value = response(201, {"status": "success"})
    upload(
        Anthelion(KEY, 5),
        torrent_path,
        name="Movie 2020",
        media_info_text="",
        media_info=mediainfo(track(language="ja"), track(language="en")),
        media=film(original_language="ja"),
        disc=disc,
    )
    assert request_mock.call_args.kwargs["data"] == {
        "action": "upload",
        "tmdbid": "603",
        "type": "0",
        "release_desc": "notes",
        **expected,
    }


@pytest.mark.parametrize("disc_type", [DiscType.BDMV, DiscType.DVD])
def test_a_disc_without_its_report_is_not_sent(
    request_mock: Mock, torrent_path: Path, disc_type: DiscType
) -> None:
    with pytest.raises(TrackerError, match="needs the disc's"):
        upload(Anthelion(KEY, 5), torrent_path, disc=disc_of(disc_type))
    assert not request_mock.called


@pytest.mark.parametrize(
    ("runtime", "expected"), [(39, "1"), (40, "0"), (0, "0"), (None, "0")]
)
def test_short_film(
    request_mock: Mock, torrent_path: Path, runtime: int | None, expected: str
) -> None:
    request_mock.return_value = response(201, {"status": "success"})
    upload(Anthelion(KEY, 5), torrent_path, media=film(runtime=runtime))
    assert request_mock.call_args.kwargs["data"]["type"] == expected


def test_nothing_is_sent_that_the_site_cannot_take(
    request_mock: Mock, torrent_path: Path
) -> None:
    with pytest.raises(TrackerError, match="TMDB ID"):
        upload(Anthelion(KEY, 5), torrent_path, media=MediaSearchPayload())
    torrent_path.write_bytes(b"x" * 257025)
    with pytest.raises(TrackerError, match="at most 251 KiB"):
        upload(Anthelion(KEY, 5), torrent_path)
    assert not request_mock.called


def test_a_changed_torrent_is_downloaded_and_never_uploaded_twice(
    request_mock: Mock, torrent_path: Path
) -> None:
    changed = flatbencode.encode({b"info": {b"name": b"Movie"}})
    request_mock.side_effect = [
        response(201, {"status": "success", "download": DOWNLOAD}),
        response(500),
        response(200, content=changed),
    ]
    api = Anthelion(KEY, 5)
    with pytest.raises(TrackerError, match="has the release") as error:
        upload(api, torrent_path)
    assert error.value.server_accepted
    assert error.value.phase == "download"
    assert torrent_path.read_bytes() == b"original torrent"

    assert upload(api, torrent_path) == torrent_path
    assert torrent_path.read_bytes() == changed
    assert [call.args[0] for call in request_mock.call_args_list] == [
        "POST",
        "GET",
        "GET",
    ]
    assert list(torrent_path.parent.iterdir()) == [torrent_path]


@pytest.mark.parametrize(
    "url",
    [
        "http://anthelion.me/api.php?id=5",
        "https://example.com/api.php?id=5",
        "https://anthelion.me.example.com/api.php?id=5",
    ],
)
def test_the_key_goes_to_no_other_site(
    request_mock: Mock, torrent_path: Path, url: str
) -> None:
    request_mock.return_value = response(201, {"status": "success", "download": url})
    with pytest.raises(TrackerError, match="not on the site"):
        upload(Anthelion(KEY, 5), torrent_path)
    assert request_mock.call_count == 1


@pytest.mark.parametrize(
    ("status", "body", "retryable", "accepted"),
    [
        (400, {"error": "no"}, False, False),
        (403, {"error": "no"}, False, False),
        (429, {"error": "rate limit exceeded"}, True, False),
        (503, {"error": "not saved"}, True, False),
        (200, {"error": "no"}, False, False),
        (500, {"error": "bug"}, False, True),
        (502, None, False, True),
        (200, None, False, True),
        (200, {}, False, True),
    ],
)
def test_whether_a_failed_upload_may_be_sent_again(
    request_mock: Mock,
    torrent_path: Path,
    status: int,
    body: Any,
    retryable: bool,
    accepted: bool,
) -> None:
    request_mock.return_value = response(status, body)
    with pytest.raises(TrackerError) as error:
        upload(Anthelion(KEY, 5), torrent_path)
    assert error.value.retryable is retryable
    assert error.value.server_accepted is accepted


@pytest.mark.parametrize(
    ("raised", "accepted"), [(ReadTimeout("late"), True), (ConnectTimeout("no"), False)]
)
def test_a_lost_connection(
    request_mock: Mock, torrent_path: Path, raised: Exception, accepted: bool
) -> None:
    request_mock.side_effect = raised
    with pytest.raises(TrackerError) as error:
        upload(Anthelion(KEY, 5), torrent_path)
    assert error.value.server_accepted is accepted


def test_a_filled_slot_is_explained_without_its_trump_key(
    request_mock: Mock, torrent_path: Path
) -> None:
    request_mock.return_value = response(
        409,
        {
            "error": "This film's 1080p Encode slot is already filled.",
            "dupe_url": "https://anthelion.me/torrents.php?torrentid=9",
            "trump_key": "a1B2c3D4e5F6g7H8",
        },
    )
    with pytest.raises(TrackerError) as error:
        upload(Anthelion(KEY, 5), torrent_path)
    message = str(error.value)
    assert "slot is already filled" in message
    assert "torrentid=9" in message
    assert "in an interactive run" in message
    assert "a1B2c3D4e5F6g7H8" not in message


TAKEN = {
    "error": "This film's 1080p Encode slot is already filled.",
    "slot": "1080p Encode",
    "dupe_url": "https://anthelion.me/torrents.php?torrentid=9",
    "trump_key": "a1B2c3D4e5F6g7H8",
}


@pytest.mark.parametrize("reason", ["better grain", ""])
def test_a_confirmed_trump_is_sent_with_its_key(
    request_mock: Mock, torrent_path: Path, reason: str
) -> None:
    request_mock.side_effect = [
        response(409, TAKEN),
        response(201, {"status": "success"}),
    ]
    confirm = Mock(return_value=reason)
    assert upload(Anthelion(KEY, 5, confirm), torrent_path) == torrent_path

    confirm.assert_called_once_with(
        TrumpOffer(
            TrackerSelection.ANTHELION,
            TAKEN["error"],
            slot="1080p Encode",
            url=TAKEN["dupe_url"],
        )
    )
    first, second = (call.kwargs for call in request_mock.call_args_list)
    assert "trump_key" not in first["data"]
    expected = {**first["data"], "trump_key": TAKEN["trump_key"]}
    assert second["data"] == expected | ({"trump_reason": reason} if reason else {})
    assert second["files"] == first["files"]


def test_a_trump_that_is_none_is_not_sent(
    request_mock: Mock, torrent_path: Path
) -> None:
    request_mock.return_value = response(409, TAKEN)
    with pytest.raises(TrackerError, match="Not uploaded") as error:
        upload(Anthelion(KEY, 5, Mock(return_value=None)), torrent_path)
    assert request_mock.call_count == 1
    assert not error.value.server_accepted
    assert TAKEN["trump_key"] not in str(error.value)


def test_a_key_that_lapsed_is_asked_about_again(
    request_mock: Mock, torrent_path: Path
) -> None:
    renewed = {**TAKEN, "trump_key": "NEW", "key_error": "That key has expired."}
    request_mock.side_effect = [
        response(409, TAKEN),
        response(409, renewed),
        response(201, {"status": "success"}),
    ]
    confirm = Mock(return_value="")
    upload(Anthelion(KEY, 5, confirm), torrent_path)
    assert confirm.call_count == 2
    assert "expired" in confirm.call_args.args[0].message
    assert request_mock.call_args.kwargs["data"]["trump_key"] == "NEW"


@pytest.mark.parametrize(
    ("status", "body"),
    [(403, TAKEN), (409, {"error": "filled"}), (409, None)],
)
def test_no_trump_is_offered_that_the_site_does_not(
    request_mock: Mock, torrent_path: Path, status: int, body: Any
) -> None:
    request_mock.return_value = response(status, body)
    confirm = Mock()
    with pytest.raises(TrackerError):
        upload(Anthelion(KEY, 5, confirm), torrent_path)
    confirm.assert_not_called()


# --------------------------------------------------------------------------
# the run
# --------------------------------------------------------------------------
def test_the_client_is_kept_for_the_whole_upload() -> None:
    backend = cast(Any, ProcessBackEnd.__new__(ProcessBackEnd))
    backend.config = Mock()
    backend.config.settings.trackers.anthelion.api_key = KEY
    assert isinstance(backend._upload_client(TrackerSelection.ANTHELION), Anthelion)
    assert backend._upload_client(TrackerSelection.AITHER) is None


def test_the_run_hands_over_the_release(
    request_mock: Mock, torrent_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    request_mock.return_value = response(201, {"status": "success"})
    report = Mock()
    report.return_value.get_full_mi_str.return_value = "the report"
    monkeypatch.setattr("nfoforge.backend.process.MinimalMediaInfo", report)
    backend = cast(Any, ProcessBackEnd.__new__(ProcessBackEnd))
    backend.config = Mock()
    backend.tracker_options = {}
    settings = backend.config.settings.trackers.anthelion
    settings.api_key, settings.announce_url, settings.anonymous = KEY, "", False
    movie = Path(NAME)
    context = Mock()
    context.media_input.discs = []
    context.media_input.file_list = [movie]
    context.media_input.require_first_file.return_value = movie
    context.media_input.require_input_path.return_value = movie
    context.media_input.require_media_type.return_value = MediaType.MOVIE
    context.media_input.require_mediainfo.return_value = mediainfo()
    context.media_search = film(runtime=120)
    context.media_input.is_disc.return_value = False
    context.shared_data.dynamic_data = {"scene_release": movie.stem.upper()}
    context.shared_data.uploaded_images = {
        TrackerSelection.ANTHELION: {
            1: ImageUploadData("https://img.example/b.png", None),
            0: ImageUploadData("https://img.example/a.png", None),
            2: ImageUploadData(None, None),
        }
    }

    def run() -> Any:
        return backend.upload(
            TrackerSelection.ANTHELION, torrent_path, "notes", "", context, Mock()
        )

    with pytest.raises(TrackerError, match="announce URL"):
        run()
    settings.announce_url = "https://tracker.anthelion.me/key/announce"
    assert run() == torrent_path
    data = request_mock.call_args.kwargs["data"]
    assert data["mediainfo"] == "the report"
    assert data["releasegroup"] == "GRP"
    assert data["scene"] == "1"
    assert data["screenshots"].split() == [
        "https://img.example/a.png",
        "https://img.example/b.png",
    ]


@pytest.mark.parametrize(
    ("answer", "notice"),
    [
        ({"requestId": 12, "filled": True}, "Request 12 was filled"),
        (
            {"requestId": 12, "filled": False, "error": "No such request"},
            "Request 12 was not filled: No such request",
        ),
        (None, "Request 12 was not filled: the site did not say why"),
    ],
)
def test_a_request_and_genres_are_sent_and_the_outcome_is_told(
    request_mock: Mock, torrent_path: Path, answer: Any, notice: str
) -> None:
    request_mock.return_value = response(
        201, {"status": "success", "requestFill": answer}
    )
    api = Anthelion(KEY, 5)
    upload(api, torrent_path, genres=["sci.fi", "drama"], request_id="12")
    data = request_mock.call_args.kwargs["data"]
    assert (data["tags"], data["requestid"]) == ("sci.fi,drama", "12")
    assert api.notice == notice


def test_no_request_or_genres_are_sent_unless_given(
    request_mock: Mock, torrent_path: Path
) -> None:
    request_mock.return_value = response(201, {"status": "success"})
    api = Anthelion(KEY, 5)
    upload(api, torrent_path)
    assert not {"tags", "requestid"} & set(request_mock.call_args.kwargs["data"])
    assert api.notice == ""
