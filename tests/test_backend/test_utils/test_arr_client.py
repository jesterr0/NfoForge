"""What Radarr and Sonarr know a release as."""

from __future__ import annotations

from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import threading
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest

from nfoforge.backend.utils.arr_client import (
    Library,
    LibraryError,
    LibraryMatch,
    likely_first,
)
from nfoforge.enums.media_type import MediaType

KEY = "the-key"
MOVIE = {
    "id": 5,
    "title": "The Movie",
    "year": 2024,
    "tmdbId": 77,
    "imdbId": "tt0000077",
}


class Arr:
    """Answers as Radarr's API v3 does, by what `answers` holds."""

    def __init__(self) -> None:
        self.answers: dict[str, Any] = {}
        self.asked: list[str] = []
        self.status = 200
        arr = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                url = urlsplit(self.path)
                arr.asked.append(parse_qs(url.query).get("title", [""])[0])
                allowed = self.headers.get("X-Api-Key") == KEY
                self.send_response(arr.status if allowed else 401)
                if arr.status == 302:
                    self.send_header("Location", "/login")
                self.end_headers()
                answer = arr.answers.get(url.path.removeprefix("/base/api/v3/"))
                if isinstance(answer, str):
                    self.wfile.write(answer.encode())
                else:
                    self.wfile.write(json.dumps(answer or {}).encode())

            def log_message(self, *_args: Any) -> None:
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    @property
    def url(self) -> str:
        return f"127.0.0.1:{self.server.server_port}/base/"


@pytest.fixture
def arr() -> Iterator[Arr]:
    arr = Arr()
    yield arr
    arr.server.shutdown()
    arr.server.server_close()


def _radarr(arr: Arr, key: str = KEY) -> Library:
    return Library("Radarr", MediaType.MOVIE, arr.url, key)


def test_a_release_in_the_library_is_known(arr: Arr) -> None:
    arr.answers["parse"] = {"title": "x", "movie": MOVIE}
    found = _radarr(arr).match("The.Movie.2024.1080p-GRP", 5)
    assert found == LibraryMatch(
        "The Movie", 2024, MediaType.MOVIE, "77", "tt0000077", ""
    )
    assert arr.asked == ["The.Movie.2024.1080p-GRP"]


@pytest.mark.parametrize("movie", [None, MOVIE | {"id": 0}])
def test_one_that_is_not_in_it_is_not(arr: Arr, movie: Any) -> None:
    arr.answers["parse"] = {"movie": movie}
    assert _radarr(arr).match("Other", 5) is None


def test_sonarr_gives_a_series(arr: Arr) -> None:
    show = {"id": 1, "title": "Show", "year": 0, "tvdbId": 9, "tmdbId": 0}
    arr.answers["parse"] = {"series": show}
    found = Library("Sonarr", MediaType.SERIES, arr.url, KEY).match("Show.S01E01", 5)
    assert found == LibraryMatch("Show", None, MediaType.SERIES, "", "", "9")


def test_what_is_wrong_is_said_without_the_key(arr: Arr) -> None:
    arr.answers["system/status"] = {"appName": "Radarr", "version": "5.1"}
    assert _radarr(arr).test(5) == "Radarr 5.1"
    with pytest.raises(LibraryError, match="API key"):
        _radarr(arr, "wrong").test(5)
    with pytest.raises(LibraryError, match="That is Radarr, not Sonarr"):
        Library("Sonarr", MediaType.SERIES, arr.url, KEY).test(5)
    arr.answers["system/status"] = "<html>"
    with pytest.raises(LibraryError, match="No Radarr"):
        _radarr(arr).test(5)
    arr.status = 302
    with pytest.raises(LibraryError, match="302"):
        _radarr(arr).test(5)
    arr.server.shutdown()
    arr.server.server_close()
    with pytest.raises(LibraryError, match="could not be reached") as caught:
        _radarr(arr).test(1)
    assert KEY not in str(caught.value)


@pytest.mark.parametrize(
    ("name", "first"),
    [
        ("Show.S01E02.1080p-GRP", "Sonarr"),
        ("Show.S01.1080p-GRP", "Sonarr"),
        ("Talk.2024.05.06.1080p-GRP", "Sonarr"),
        ("The.Movie.2024.1080p-GRP", "Radarr"),
    ],
)
def test_the_likelier_one_is_asked_first(name: str, first: str) -> None:
    both = [
        Library("Radarr", MediaType.MOVIE, "a", "b"),
        Library("Sonarr", MediaType.SERIES, "a", "b"),
    ]
    assert likely_first(both, name)[0].name == first
