"""What is pointed out about a release before it goes out."""

from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import niquests
import pytest

from nfoforge.backend.utils.ngpre_client import NgpreError, find_ngpre_release
from nfoforge.backend.utils.srrdb_client import (
    SceneRelease,
    SrrdbError,
    find_scene_release,
)
from nfoforge.config.config import ConfigManager
from nfoforge.core.release_checks import (
    film_length,
    is_scene_release,
    pack_notes,
    runtime_note,
)
from nfoforge.core.workflow.draft import ReleaseDraft
from nfoforge.enums.automation import JobState
from nfoforge.enums.tracker_selection import TrackerSelection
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

AITHER, HUNO = TrackerSelection.AITHER, TrackerSelection.HUNO


# --------------------------------------------------------------------------
# groups
# --------------------------------------------------------------------------
@pytest.mark.parametrize("banned", [["grp"], ["other", "G*"]])
def test_a_run_asks_about_a_group_a_tracker_does_not_take(
    config: ConfigManager, movie: Path, banned: list[str]
) -> None:
    config.settings.trackers.aither.banned_groups = banned
    process = FakeProcess()
    workflow, _sink = _workflow(config, FakeSearch({"42": _row("42")}), process)

    for skip in (False, True):  # it has nothing to do with duplicates
        refused = workflow.start(_request(movie, skip_dupe_check=skip))
        assert refused.state is JobState.FAILED
        assert refused.decision is not None
        assert refused.decision.id == "banned_group:AITHER"
        assert "GRP" in refused.decision.prompt
    assert process.uploaded == []

    done = workflow.start(_request(movie), {"banned_group:AITHER": True})
    assert done.state is JobState.COMPLETE, done.error
    assert process.uploaded == [str(AITHER)]


@pytest.mark.parametrize(
    ("dupes", "banned", "skip", "said"),
    [
        (True, ["huno"], False, "may already have this release or bans the release"),
        (False, ["aither", "huno"], True, "Every tracker bans the release's group"),
    ],
)
def test_a_draft_stops_when_no_tracker_is_left_to_take_it(
    config: ConfigManager,
    movie: Path,
    dupes: bool,
    banned: list[str],
    skip: bool,
    said: str,
) -> None:
    class OneDupe(NamedProcess):
        async def dupe_checks(self, *args: Any, **kwargs: Any) -> Any:
            found = await super().dupe_checks(*args, **kwargs)
            return found | {HUNO: (HUNO, True, [])}

    for name in banned:
        getattr(config.settings.trackers, name).banned_groups = ["GRP"]
    process = OneDupe(dupes=("Other.Release",) if dupes else ())
    draft = ReleaseDraft.create(
        _draft_workflow(config, process),
        _request(movie, trackers=("aither", "huno"), skip_dupe_check=skip),
    )
    assert "screenshots" not in _work(draft)
    question = _part(draft, "trackers")["question"]
    assert said in question.prompt
    assert any("banned groups for HUNO" in line for line in question.context["matches"])

    draft.change(answers={"dupes_found": False})
    assert _work(draft) == ["trackers"]
    draft.change(answers={"dupes_found": True})
    _work(draft)
    assert draft.ready


def test_a_draft_leaves_out_the_tracker_and_goes_by_the_name_it_gets(
    config: ConfigManager, movie: Path
) -> None:
    config.settings.trackers.huno.banned_groups = ["GRP"]
    config.settings.trackers.aither.banned_groups = ["NEW"]
    config.settings.movie.filename_token = "{title_clean}{:opt=-:release_group}"  # noqa: S105
    draft = ReleaseDraft.create(
        _draft_workflow(config, NamedProcess()),
        _request(movie, trackers=("aither", "huno")),
    )
    _work(draft)

    def problems() -> dict[str, bool]:
        rows = _part(draft, "trackers")["details"]["trackers"]
        reviewed = _part(draft, "review")["details"]["trackers"]
        assert [row["selected"] for row in reviewed] == [
            not row["problem"] for row in rows
        ]
        return {row["name"]: bool(row["problem"]) for row in rows}

    assert draft.ready
    assert problems() == {"AITHER": False, "HUNO": True}

    draft.change({"rename": True, "rename_choices": {"release_group": "NEW"}})
    _work(draft)
    assert draft.ready
    assert problems() == {"AITHER": True, "HUNO": False}


def test_the_lists_are_saved_with_the_profile(config: ConfigManager) -> None:
    config.settings.trackers.share_island.banned_groups = ["A", "B*"]
    config.save()
    config.load_profile("test")
    lists = config.settings.trackers.by_selection()
    assert lists[TrackerSelection.SHARE_ISLAND].banned_groups == ["A", "B*"]
    assert lists[HUNO].banned_groups == []


# --------------------------------------------------------------------------
# packs
# --------------------------------------------------------------------------
def _pack(*episodes: tuple[int, int]) -> list[str]:
    mapped = {
        Path(f"S{season:02d}E{episode:02d}.mkv"): {
            "season": season,
            "episode": episode,
            "episode_list": [episode],
        }
        for season, episode in episodes
    }
    return pack_notes(mapped, {path: path.name for path in mapped})


def _season(season: int, last: int) -> list[tuple[int, int]]:
    return [(season, episode) for episode in range(1, last + 1)]


def test_a_whole_pack_has_nothing_to_note() -> None:
    assert _pack(*_season(1, 10)) == []
    assert _pack(*_season(1, 10), *_season(2, 8), *_season(3, 6)) == []
    assert _pack((1, 1)) == []
    assert _pack((0, 1), (0, 2)) == []


def test_a_stray_file_and_a_gap_are_named() -> None:
    assert _pack(*_season(2, 8), (0, 3)) == [
        "S00E03.mkv is a special, in a pack of season 2"
    ]
    assert _pack(*_season(2, 8), (3, 1), (3, 2)) == [
        "2 files are season 3, in a pack of season 2: S03E01.mkv, S03E02.mkv"
    ]
    assert _pack((1, 1), (1, 2), (1, 5), (1, 6)) == ["Season 1 has no E03, E04"]


# --------------------------------------------------------------------------
# length
# --------------------------------------------------------------------------
def _film(minutes: float, listed: Any, fps: str = "23.976") -> Any:
    path = Path("film.mkv")
    info = SimpleNamespace(
        general_tracks=[SimpleNamespace(duration=str(minutes * 60_000))],
        video_tracks=[SimpleNamespace(frame_rate=fps)],
    )
    return SimpleNamespace(
        media_input=SimpleNamespace(
            file_list=[path], file_list_mediainfo={path: info}, is_disc=lambda: False
        ),
        media_search=SimpleNamespace(tmdb_data={"runtime": listed}),
    )


@pytest.mark.parametrize(
    ("minutes", "listed", "edition", "says"),
    [
        (120, 118, "", None),
        (208, 179, "", "longer cut"),
        (208, 179, "Extended Cut", None),
        (208, 179, "Theatrical Cut", "theatrical"),
        (179, 179, "Extended Cut", "may not be the Extended Cut"),
        (90, 118, "", "complete"),
        (120, 0, "", None),
        (120, None, "", None),
        (12, 7, "", None),
    ],
)
def test_a_length_that_does_not_fit(
    minutes: float, listed: Any, edition: str, says: str | None
) -> None:
    note = runtime_note(cast(Any, _film(minutes, listed)), edition)
    assert (note is None) if says is None else (note is not None and says in note)


def test_the_length_of_a_film_allows_for_pal() -> None:
    assert film_length(cast(Any, _film(91, 91))) == {"file": 91.0, "film": 91.0}
    sped_up = film_length(cast(Any, _film(96, 100, "25.000")))
    assert sped_up == {"file": 96.0, "film": 100.1}


def test_a_film_sped_up_for_pal_is_not_short() -> None:
    assert runtime_note(cast(Any, _film(165, 180)), "") is not None
    assert runtime_note(cast(Any, _film(172, 180, "25.000")), "") is None


# --------------------------------------------------------------------------
# the scene
# --------------------------------------------------------------------------
class _Srrdb:
    def __init__(self, answer: Any) -> None:
        self.answer = answer
        self.asked: list[str] = []

    def get(self, url: str, **_kwargs: object) -> Any:
        self.asked.append(url)
        if isinstance(self.answer, Exception):
            raise self.answer
        answer = self.answer

        class Response:
            def __enter__(self) -> Any:
                return self

            def __exit__(self, *_args: object) -> None:
                return None

            def raise_for_status(self) -> None:
                return None

            def json(self) -> Any:
                return answer

        return Response()


def test_only_the_same_name_is_a_scene_release() -> None:
    rows = {
        "results": [{"release": "A.Film.2020.x264-ABCD"}, {"release": "a.film-abc"}]
    }
    session = _Srrdb(rows)
    assert find_scene_release("A.Film-ABC", session=cast(Any, session)) == SceneRelease(
        "a.film-abc", "https://www.srrdb.com/release/details/a.film-abc"
    )
    assert find_scene_release("Other-ABC", session=cast(Any, session)) is None
    session.asked.clear()
    assert find_scene_release("A Film (2020)", session=cast(Any, session)) is None
    assert session.asked == []  # nothing the scene would call a release

    down = _Srrdb(niquests.exceptions.ConnectionError("down"))
    with pytest.raises(SrrdbError):
        find_scene_release("A.Film-ABC", session=cast(Any, down))


def test_ngpre_counts_only_the_same_name_from_the_scene() -> None:
    def answer(name: str, source: str = "scene") -> Any:
        return cast(Any, _Srrdb({"data": {"name": name, "source": source}}))

    assert find_ngpre_release(
        "A.Film-ABC", session=answer("a.film-abc")
    ) == SceneRelease("a.film-abc", "https://ngp.re/release/a.film-abc")
    assert find_ngpre_release("A.Film-ABC", session=answer("A.Film-ABC", "p2p")) is None
    assert find_ngpre_release("A.Film-ABC", session=answer("Other-ABC")) is None
    unknown = _Srrdb({"data": None})
    assert find_ngpre_release("A.Film-ABC", session=cast(Any, unknown)) is None
    unknown.asked.clear()
    assert find_ngpre_release("A Film (2020)", session=cast(Any, unknown)) is None
    assert unknown.asked == []

    down = _Srrdb(niquests.exceptions.ConnectionError("down"))
    with pytest.raises(NgpreError):
        find_ngpre_release("A.Film-ABC", session=cast(Any, down))


def test_srrdb_is_asked_only_when_turned_on(
    config: ConfigManager, movie: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[str] = []

    def find(name: str) -> SceneRelease:
        asked.append(name)
        return SceneRelease(name, "https://srrdb.example")

    monkeypatch.setattr("nfoforge.core.workflow.steps.find_scene_release", find)

    def notes() -> list[str]:
        draft = ReleaseDraft.create(
            _draft_workflow(config, NamedProcess()), _request(movie)
        )
        _work(draft)
        assert draft.ready
        return _part(draft, "names")["details"]["notes"]

    assert notes() == []
    assert asked == []
    config.settings.general.check_scene = True
    (note,) = notes()
    assert asked == [movie.stem]
    assert movie.stem in note and "keeps its name" in note


class SceneProcess(FakeProcess):
    """Keeps what a tracker would be told."""

    scene: bool | None = None

    def process_trackers(self, **kwargs: Any) -> None:
        self.scene = is_scene_release(kwargs["context"])
        super().process_trackers(**kwargs)


@pytest.mark.parametrize(
    ("tracker", "turned_on", "answer", "expected", "asks"),
    [
        ("anthelion", True, "same", True, 1),
        ("anthelion", True, "ngpre", True, 1),  # srrDB does not have it
        ("anthelion", True, "none", False, 1),
        ("anthelion", True, "down", False, 1),
        ("anthelion", False, "same", False, 0),
        ("aither", True, "same", False, 0),  # it is told nothing
    ],
)
def test_a_tracker_is_told_of_a_scene_release_that_was_found(
    config: ConfigManager,
    movie: Path,
    monkeypatch: pytest.MonkeyPatch,
    tracker: str,
    turned_on: bool,
    answer: str,
    expected: bool,
    asks: int,
) -> None:
    asked: list[str] = []

    def find(name: str) -> SceneRelease | None:
        asked.append(name)
        if answer == "down":
            raise SrrdbError("down")
        return SceneRelease(name.lower(), "") if answer == "same" else None

    def find_ngpre(_name: str) -> SceneRelease | None:
        if answer == "down":
            raise NgpreError("down")
        return SceneRelease(_name.lower(), "") if answer == "ngpre" else None

    monkeypatch.setattr("nfoforge.core.workflow.steps.find_scene_release", find)
    monkeypatch.setattr("nfoforge.core.workflow.steps.find_ngpre_release", find_ngpre)
    config.settings.general.check_scene = turned_on
    process = SceneProcess()
    workflow, _sink = _workflow(config, FakeSearch({"42": _row("42")}), process)
    result = workflow.start(_request(movie, trackers=(tracker,)), {"genres": ["drama"]})

    assert result.state is JobState.COMPLETE, result.error
    assert process.scene is expected
    assert len(asked) == asks


def test_a_renamed_scene_release_is_no_longer_one() -> None:
    def context(name: str) -> Any:
        return SimpleNamespace(
            media_input=SimpleNamespace(
                file_list=[Path(f"{name}.mkv")], is_disc=lambda: False
            ),
            shared_data=SimpleNamespace(dynamic_data={"scene_release": "a.film-abc"}),
        )

    assert is_scene_release(context("A.Film-ABC"))
    assert not is_scene_release(context("A.Film.2020-ABC"))
