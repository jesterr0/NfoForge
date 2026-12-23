from email.message import Message
import io
import json
from typing import Any
import urllib.error
import urllib.request

import pytest

from nfotokens import tmdb
from nfotokens.enums import MediaType


@pytest.fixture
def asked(monkeypatch: pytest.MonkeyPatch) -> list[urllib.request.Request]:
    requests: list[urllib.request.Request] = []
    show = {
        "name": "The Show",
        "original_name": "Die Show",
        "first_air_date": "2020-05-01",
        "genres": [],
        "external_ids": {"imdb_id": "tt1", "tvdb_id": 7},
    }
    season = {
        "episodes": [
            {"season_number": 1, "episode_number": 2, "name": "B", "air_date": None}
        ]
    }

    def urlopen(request: urllib.request.Request, timeout: float) -> Any:
        requests.append(request)
        reply = season if "/season/" in request.full_url else show
        return io.BytesIO(json.dumps(reply).encode())

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    return requests


def test_a_series_and_its_episodes(asked: list[urllib.request.Request]) -> None:
    search = tmdb.fetch("1396", MediaType.SERIES, "short", seasons=[1, 1])
    assert (search.title, search.year) == ("The Show", 2020)
    assert (search.imdb_id, search.tvdb_id) == ("tt1", "7")
    assert search.tvdb_data == {
        "firstAired": "2020-05-01",
        "episodes": [{"seasonNumber": 1, "number": 2, "name": "B", "aired": ""}],
    }
    assert len(asked) == 2
    assert "api_key=short" in asked[0].full_url


def test_an_access_token_is_a_header(asked: list[urllib.request.Request]) -> None:
    tmdb.fetch("1", MediaType.MOVIE, "x" * 80)
    assert asked[0].get_header("Authorization") == "Bearer " + "x" * 80
    assert "xxx" not in asked[0].full_url


@pytest.mark.parametrize("code", [401, 404, 429, 500])
def test_a_failure_never_shows_the_key(
    code: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    def urlopen(request: urllib.request.Request, timeout: float) -> Any:
        raise urllib.error.HTTPError(request.full_url, code, "", Message(), None)

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    with pytest.raises(tmdb.TmdbError) as error:
        tmdb.fetch("1", MediaType.MOVIE, "secret")
    assert "secret" not in str(error.value)
    assert error.value.__cause__ is None
