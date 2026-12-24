"""What a tracker is told that only a person knows: genres, and a request."""

from pathlib import Path
from typing import Any

import pytest

from nfoforge.config.config import ConfigManager
from nfoforge.core.workflow.draft import ReleaseDraft
from nfoforge.enums.automation import JobState
from nfoforge.enums.tmdb_genres import TMDBGenreIDsMovies
from tests.test_core.test_draft import (
    NamedProcess,
    _part,
    _work,
    _workflow as _draft_workflow,
)
from tests.test_core.test_workflow_engine import (
    FakeProcess,
    FakeSearch,
    _request,
    _row,
    _workflow,
    config,
    movie,
)

__all__ = ["config", "movie"]  # fixtures

DRAMA = TMDBGenreIDsMovies.DRAMA


class Told(FakeProcess):
    """Keeps what the trackers would be told."""

    told: dict[str, Any] | None = None

    def process_trackers(self, **kwargs: Any) -> None:
        self.told = dict(kwargs["context"].shared_data.dynamic_data)
        super().process_trackers(**kwargs)


def _run(config: ConfigManager, row: dict[str, Any] | None = None) -> tuple[Any, Told]:
    process = Told()
    search = FakeSearch({"42": row or _row("42")})
    return _workflow(config, search, process)[0], process


def test_genres_are_asked_for_when_tmdb_has_none(
    config: ConfigManager, movie: Path
) -> None:
    workflow, process = _run(config)
    request = _request(movie, trackers=("anthelion",))
    refused = workflow.start(request)
    assert refused.state is JobState.FAILED
    assert refused.decision is not None and refused.decision.id == "genres"
    assert workflow.start(request, {"genres": "nonsense"}).state is JobState.FAILED
    assert process.told is None

    done = workflow.start(request, {"genres": "sci.fi,drama"})
    assert done.state is JobState.COMPLETE, done.error
    assert process.told is not None
    assert process.told["tracker_genres"] == ["sci.fi", "drama"]


@pytest.mark.parametrize(
    ("tracker", "genres"), [("anthelion", [DRAMA]), ("aither", [])]
)
def test_genres_are_not_asked_for_otherwise(
    config: ConfigManager, movie: Path, tracker: str, genres: list[TMDBGenreIDsMovies]
) -> None:
    workflow, process = _run(config, {**_row("42"), "genre_ids": genres})
    done = workflow.start(_request(movie, trackers=(tracker,)))
    assert done.state is JobState.COMPLETE, done.error
    assert process.told is not None and "tracker_genres" not in process.told


@pytest.mark.parametrize("name", ["ANTHELION", "ant", "Anthelion"])
@pytest.mark.parametrize(
    "given",
    ["12", " 012 ", "https://anthelion.me/requests.php?action=view&id=12#comments"],
)
def test_a_request_is_named_by_number_or_address(
    movie: Path, name: str, given: str
) -> None:
    found = _request(movie, tracker_requests={name: given}).requests()
    assert {tracker.name: number for tracker, number in found.items()} == {
        "ANTHELION": "12"
    }


@pytest.mark.parametrize(
    "given",
    [
        {"ANTHELION": "0"},
        {"ANTHELION": "-3"},
        {"ANTHELION": "the one about 12"},
        {"AITHER": "12"},
    ],
)
def test_what_is_no_request_stops_a_run_before_it_starts(
    config: ConfigManager, movie: Path, given: dict[str, str]
) -> None:
    workflow, process = _run(config)
    result = workflow.start(_request(movie, tracker_requests=given))
    assert result.state is JobState.FAILED
    assert "equest" in str(result.error)
    assert process.told is None


def test_a_request_reaches_the_upload(config: ConfigManager, movie: Path) -> None:
    workflow, process = _run(config)
    for tracker in ("anthelion", "aither"):  # left out: it stops nothing
        done = workflow.start(
            _request(movie, trackers=(tracker,), tracker_requests={"ANT": "12"}),
            {"genres": ["drama"]},
        )
        assert done.state is JobState.COMPLETE, done.error
        assert process.told is not None
        assert process.told["tracker_requests"] == {"ANTHELION": "12"}


def test_a_draft_asks_under_notes_and_takes_a_request(
    config: ConfigManager, movie: Path
) -> None:
    draft = ReleaseDraft.create(
        _draft_workflow(config, NamedProcess()),
        _request(movie, trackers=("anthelion",)),
    )
    _work(draft)
    assert _part(draft, "notes")["question"].id == "genres"
    draft.change({}, {"genres": ["drama"]})
    _work(draft)
    assert _part(draft, "review")["state"] == "ready"

    draft.change({"tracker_requests": {"ANTHELION": "12"}})
    assert _work(draft) == []  # nothing is made again for it
    with pytest.raises(ValueError, match="Not a request"):
        draft.change({"tracker_requests": {"ANTHELION": "nope"}})
