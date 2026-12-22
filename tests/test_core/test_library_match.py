"""A run asks Radarr and Sonarr what the release is before it searches TMDB."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from nfoforge.backend.utils.arr_client import Library, LibraryError, LibraryMatch
from nfoforge.config.config import ConfigManager
from nfoforge.enums.automation import JobState
from nfoforge.enums.media_search_mode import MediaSearchMode
from nfoforge.enums.media_type import MediaType
from tests.test_core.test_workflow_engine import (  # noqa: F401 - fixtures
    FakeProcess,
    FakeSearch,
    _request,
    _row,
    _workflow,
    config,
    movie,
)

KNOWN = LibraryMatch("The Movie", 2024, MediaType.MOVIE, "77", "tt0000077")


class Process(FakeProcess):
    def process_trackers(self, **kwargs: Any) -> None:
        super().process_trackers(**kwargs)
        search = kwargs["context"].media_search
        self.ids = (search.tmdb_id, search.imdb_id)


def _run(
    config: ConfigManager,  # noqa: F811
    movie: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    answer: object,
    **request: Any,
) -> tuple[list[str], FakeSearch, tuple[str | None, str | None]]:
    """Run with a Radarr answering `answer`: the names it was asked for, the
    search, and the IDs the release was uploaded with."""
    radarr = config.settings.libraries.radarr
    radarr.url, radarr.api_key = "localhost", "key"
    asked: list[str] = []

    def match(_self: Library, release: str, _timeout: int) -> object:
        asked.append(release)
        if isinstance(answer, Exception):
            raise answer
        return answer

    monkeypatch.setattr(Library, "match", match)
    process, search = Process(), FakeSearch({"42": _row("42")})
    workflow, _sink = _workflow(config, search, process)
    result = workflow.start(_request(movie, **request))
    assert result.state is JobState.COMPLETE, result.error
    return asked, search, process.ids


def test_what_radarr_has_it_as_is_used(
    config: ConfigManager,  # noqa: F811
    movie: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked, search, ids = _run(config, movie, monkeypatch, KNOWN)
    assert asked == [movie.stem]
    assert search.searched == []
    assert ids == ("77", "tt0000077")


@pytest.mark.parametrize("answer", [None, LibraryError("Radarr could not be reached")])
def test_without_an_answer_tmdb_is_searched(
    config: ConfigManager,  # noqa: F811
    movie: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
    answer: object,
) -> None:
    asked, search, ids = _run(config, movie, monkeypatch, answer)
    assert asked and search.searched and ids[0] == "42"


def test_an_id_given_is_not_asked_about(
    config: ConfigManager,  # noqa: F811
    movie: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked, _search, ids = _run(config, movie, monkeypatch, KNOWN, tmdb_id="5")
    assert asked == [] and ids[0] == "5"


def test_radarr_is_not_asked_when_only_series_are_wanted(
    config: ConfigManager,  # noqa: F811
    movie: Path,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config.settings.general.media_search_mode = MediaSearchMode.TV
    asked, search, _ids = _run(config, movie, monkeypatch, KNOWN)
    assert asked == [] and search.searched
