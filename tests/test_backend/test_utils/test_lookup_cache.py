"""What TMDB, TVDB and AniList answered is reused, but not for long."""

import asyncio
from typing import Any

import pytest

from nfoforge.backend import media_search
from nfoforge.backend.media_search import MatchAnilistTitle, MediaSearchBackEnd
from nfoforge.backend.utils import lookup_cache
from nfoforge.backend.utils.lookup_cache import LOOKUPS, LookupCache
from nfoforge.backend.utils.tvdb_client import TVDBClient
from nfoforge.enums.media_type import MediaType


class _Response:
    def __init__(self, payload: Any) -> None:
        self.payload = payload

    def __enter__(self) -> "_Response":
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def raise_for_status(self) -> None:
        return None

    def json(self) -> Any:
        return self.payload


class _Site:
    """Answers every request with `payload`, and counts them."""

    def __init__(self, payload: Any) -> None:
        self.payload = payload
        self.asked = 0

    def __call__(self, *_args: object, **_kwargs: object) -> _Response:
        self.asked += 1
        return _Response(self.payload)


def test_each_reader_gets_a_copy_of_its_own() -> None:
    cache = LookupCache(5, 60)
    first = cache.fetch("a", lambda: {"names": ["one"]})
    first["names"].append("changed")
    second = cache.fetch("a", lambda: pytest.fail("asked again"))
    assert second == {"names": ["one"]}
    second["names"].append("changed")
    assert cache.fetch("a", lambda: None) == {"names": ["one"]}


def test_an_answer_expires(monkeypatch: pytest.MonkeyPatch) -> None:
    now = 100.0
    monkeypatch.setattr(lookup_cache.time, "monotonic", lambda: now)
    cache = LookupCache(5, 60)
    cache.fetch("a", lambda: [1])
    now = 159.0
    assert cache.fetch("a", lambda: [2]) == [1]
    now = 160.0
    assert cache.fetch("a", lambda: [2]) == [2]


def test_the_one_not_used_for_longest_goes_first() -> None:
    cache = LookupCache(2, 60)
    cache.fetch("a", lambda: [1])
    cache.fetch("b", lambda: [1])
    cache.fetch("a", lambda: [2])
    cache.fetch("c", lambda: [1])
    assert cache.fetch("a", lambda: [2]) == [1]
    assert cache.fetch("b", lambda: [2]) == [2]


def test_errors_and_empty_answers_are_not_kept() -> None:
    cache = LookupCache(5, 60)

    def fails() -> Any:
        raise RuntimeError("down")

    with pytest.raises(RuntimeError):
        cache.fetch("a", fails)
    assert cache.fetch("a", list) == []
    assert cache.fetch("a", lambda: [1]) == [1]


def test_an_answer_asked_for_before_a_refresh_is_not_kept() -> None:
    cache = LookupCache(5, 60)

    def slow() -> list[int]:
        cache.clear()
        return [1]

    assert cache.fetch("a", slow) == [1]
    assert cache.fetch("a", lambda: [2]) == [2]


def test_tmdb_is_asked_once_across_backends(monkeypatch: pytest.MonkeyPatch) -> None:
    site = _Site({"id": 603, "title": "The Movie"})

    def look(**options: Any) -> None:
        backend = MediaSearchBackEnd(**options)
        monkeypatch.setattr(backend.session, "get", site)
        backend.fetch_complete_tmdb_data_for_selection("603", MediaType.MOVIE)

    look()
    look()
    assert site.asked == 1
    look(language="de-DE")
    assert site.asked == 2
    look(api_key="another")
    assert site.asked == 3
    LOOKUPS.clear()
    look()
    assert site.asked == 4


def test_a_search_is_kept_only_with_results(monkeypatch: pytest.MonkeyPatch) -> None:
    site = _Site({"results": []})
    backend = MediaSearchBackEnd()
    monkeypatch.setattr(backend.session, "get", site)
    url = "https://example.invalid/search"
    backend._fetch_tmdb_results(url)
    site.payload = {"results": [{"id": 1}]}
    assert backend._fetch_tmdb_results(url) == [{"id": 1}]
    assert backend._fetch_tmdb_results(url) == [{"id": 1}]
    assert site.asked == 2


def test_tvdb_needs_no_login_for_what_is_kept(monkeypatch: pytest.MonkeyPatch) -> None:
    site = _Site({"data": {"id": 7, "token": "token"}})
    for _ in range(2):
        client = TVDBClient("key", 5)
        monkeypatch.setattr(client.session, "get", site)
        monkeypatch.setattr(client.session, "post", site)
        assert client.get_series_extended(7)["id"] == 7
    assert site.asked == 2  # the login and the series, once


def test_anilist_is_asked_once(monkeypatch: pytest.MonkeyPatch) -> None:
    anime = {"id": 1, "idMal": 2, "title": {"english": "Show"}, "seasonYear": 2020}
    site = _Site({"data": {"Page": {"media": [anime]}}})
    monkeypatch.setattr(media_search._ANILIST_SESSION, "post", site)
    for _ in range(2):
        assert asyncio.run(MatchAnilistTitle("Show", 2020).match()) == anime
    assert site.asked == 1
