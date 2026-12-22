"""What Radarr, Sonarr and Scryer know a release as."""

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
    Scryer,
    library_at,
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

            def do_POST(self) -> None:
                body = self.rfile.read(int(self.headers["Content-Length"]))
                arr.asked.append(json.loads(body)["variables"].get("query", ""))
                allowed = self.headers.get("Authorization") == f"Bearer {KEY}"
                there = self.path == "/base/graphql"
                self.send_response((200 if there else 404) if allowed else 401)
                self.end_headers()
                self.wfile.write(json.dumps(arr.answers.get("graphql", {})).encode())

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


# --- Scryer --------------------------------------------------------------------


def _title(name: str, facet: str = "MOVIE", **more: Any) -> dict[str, Any]:
    ids = [
        {"source": "tmdb", "kind": "series", "value": "7"},
        {"source": "tmdb", "kind": "movie", "value": "8"},
        {"source": "tvdb", "kind": None, "value": "9"},
    ]
    return {"name": name, "aliases": [], "year": 2024, "facet": facet,
            "imdbId": "tt1", "externalIds": ids} | more  # fmt: skip


def _scryer(arr: Arr, *titles: dict[str, Any]) -> Library:
    arr.answers["graphql"] = {"data": {"titles": {"items": list(titles)}}}
    return library_at("scryer", arr.url, KEY)


def test_scryer_knows_movies_and_series(arr: Arr) -> None:
    both = (_title("Amélie & Co."), _title("Amelie and Co", "SERIES"))
    scryer = _scryer(arr, *both)
    movie = scryer.match("Amelie.and.Co.2024.1080p.BluRay.x264-GRP", 5)
    assert movie == LibraryMatch("Amélie & Co.", 2024, MediaType.MOVIE, "8", "tt1", "9")
    show = scryer.match("Amelie.and.Co.S01E02.1080p.WEB.h264-GRP", 5)
    assert show == LibraryMatch(
        "Amelie and Co", 2024, MediaType.SERIES, "7", "tt1", "9"
    )
    assert arr.asked == ["Amelie and Co"] * 2


def test_scryer_takes_an_alias_and_the_year_beside_it(arr: Arr) -> None:
    scryer = _scryer(arr, _title("Le Film", aliases=["The Movie"], year=2023))
    found = scryer.match("The.Movie.2024.1080p-GRP", 5)
    assert found and found.title == "Le Film"


@pytest.mark.parametrize(
    ("release", "titles"),
    [
        ("The.Movie.2024.1080p-GRP", []),
        ("The.Movie.2024.1080p-GRP", [_title("The Movie Two")]),
        ("The.Movie.2024.1080p-GRP", [_title("The Movie", year=1990)]),
        ("The.Movie.2024.1080p-GRP", [_title("The Movie", "SERIES")]),
        ("The.Movie.1080p-GRP", [_title("The Movie"), _title("The Movie", year=1990)]),
        ("Show.2023.S01.1080p-GRP", [_title("Show", "SERIES")]),
    ],
)
def test_scryer_is_not_guessed_from(arr: Arr, release: str, titles: list[Any]) -> None:
    assert _scryer(arr, *titles).match(release, 5) is None


def test_what_is_wrong_with_scryer_is_said(arr: Arr) -> None:
    scryer = _scryer(arr)
    arr.answers["graphql"] = {"data": {"me": {"username": "me"}}}
    assert scryer.test(5) == "Scryer"
    with pytest.raises(LibraryError, match="does not accept the API key"):
        library_at("scryer", arr.url, "wrong").test(5)
    arr.answers["graphql"] = {"data": {"me": None}}
    with pytest.raises(LibraryError, match="does not accept the API key"):
        scryer.test(5)
    refused = {"message": "x", "extensions": {"code": "UNAUTHORIZED"}}
    arr.answers["graphql"] = {"data": None, "errors": [refused]}
    with pytest.raises(LibraryError, match="may not see Scryer's library"):
        scryer.match("The.Movie.2024.1080p-GRP", 5)
    arr.answers["graphql"] = {"errors": [{"message": "x"}]}
    with pytest.raises(LibraryError, match="did not understand"):
        scryer.test(5)
    with pytest.raises(LibraryError, match="404"):
        library_at("scryer", arr.url.replace("base", "else"), KEY).test(5)


def test_scryer_can_be_asked_first_for_either() -> None:
    scryer = Scryer("Scryer", None, "a", "b")
    sonarr = Library("Sonarr", MediaType.SERIES, "a", "b")
    assert likely_first([sonarr, scryer], "The.Movie.2024")[0] is scryer
    assert likely_first([sonarr, scryer], "Show.S01E01")[0] is sonarr
