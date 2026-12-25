"""What a draft can be told beyond its match and names: another title, its own
screenshots, a comparison's crop, encode logs, a save location, a playlist."""

from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest

from nfoforge.config.config import ConfigManager
from nfoforge.core.workflow.draft import Part, ReleaseDraft
from nfoforge.core.workflow.steps import (
    Run,
    ScreenshotChoice,
    WorkflowError,
    _crop,
    comparison_crop,
)
from nfoforge.enums.automation import JobState
from nfoforge.enums.cropping import Cropping
from nfoforge.enums.image_host import ImageSource
from nfoforge.enums.screen_shot_mode import ScreenShotMode
from nfoforge.enums.torrent_client import (
    QBittorrentSavePathMode,
    TorrentClientSelection,
)
from nfoforge.enums.tracker_selection import TrackerSelection
from nfoforge.packages.custom_types import ComparisonPair, CropValues
from tests.disc_helpers import make_bluray
from tests.test_backend.test_encode_log import write_record
from tests.test_core.test_draft import (
    NamedProcess,
    _part,
    _upload,
    _work,
    _workflow,
)
from tests.test_core.test_workflow_engine import _request, _row, config, movie

__all__ = ["config", "movie"]  # fixtures

AITHER = TrackerSelection.AITHER
QBIT = TorrentClientSelection.QBITTORRENT


def _titled(key: str) -> dict[str, Any]:
    row = _row(key)
    row["raw_data"]["alternative_titles"] = {
        "titles": [
            {"title": "Der Film", "iso_3166_1": "DE", "type": ""},
            {"title": "The Movie", "iso_3166_1": "GB", "type": ""},
        ]
    }
    return row


def _draft(
    config: ConfigManager,
    movie: Path,
    process: NamedProcess | None = None,
    results: dict[str, dict[str, Any]] | None = None,
    **request: Any,
) -> ReleaseDraft:
    draft = ReleaseDraft.create(
        _workflow(config, process or NamedProcess(), results),
        _request(movie, **request),
    )
    _work(draft)
    return draft


# --------------------------------------------------------------------------
# the title
# --------------------------------------------------------------------------
def test_another_title_is_used_until_the_match_changes(
    config: ConfigManager, movie: Path
) -> None:
    draft = _draft(config, movie, results={"1": _titled("1"), "2": _titled("2")})
    draft.change(answers={"search_result": "1"})
    _work(draft)
    details = _part(draft, "match")["details"]
    assert [item["title"] for item in details["alt_titles"]] == ["Der Film"]
    assert details["alt_titles"][0]["countries"] == ["DE"]

    draft.change({"alt_title": "Der Film"})
    _work(draft)  # and does not ask again which result it is
    details = _part(draft, "match")["details"]
    assert (details["title"], details["tmdb_title"]) == ("Der Film", "The Movie")
    assert draft.ready

    draft.change(answers={"search_result": "2"})
    _work(draft)
    assert draft.request.alt_title is None
    assert _part(draft, "match")["details"]["title"] == "The Movie"


def test_an_imdb_id_alone_picks_the_title_it_is_on(
    config: ConfigManager, movie: Path
) -> None:
    draft = _draft(config, movie, results={"1": _titled("1")})
    assert _part(draft, "match")["details"]["tmdb_id"] == "1"

    # with or without its "tt", or as its page
    for given in ("tt0000005", "5", "https://www.imdb.com/title/tt0000005/?ref_=x"):
        draft.change({"imdb_id": given})
        _work(draft)
        details = _part(draft, "match")["details"]
        assert (details["tmdb_id"], details["imdb_id"]) == ("5", "tt0000005")

    # on no title: it goes with the one found by name
    draft.change({"imdb_id": "tt0000006"})
    _work(draft)
    details = _part(draft, "match")["details"]
    assert (details["tmdb_id"], details["imdb_id"]) == ("1", "tt0000006")

    # and with a TMDB ID both are as given
    draft.change({"tmdb_id": "7", "imdb_id": "tt0000005"})
    _work(draft)
    details = _part(draft, "match")["details"]
    assert (details["tmdb_id"], details["imdb_id"]) == ("7", "tt0000005")

    draft.change({"tmdb_id": None, "imdb_id": "nonsense"})
    _work(draft)
    assert "Not an IMDb ID" in str(_part(draft, "match"))


def test_another_year_is_used_until_the_match_changes(
    config: ConfigManager, movie: Path
) -> None:
    config.settings.movie.filename_token = "{title_clean} {release_year}"  # noqa: S105
    draft = _draft(config, movie, results={"1": _titled("1")})
    draft.change({"year": 2023, "rename": True})
    _work(draft)
    details = _part(draft, "match")["details"]
    assert (details["year"], details["tmdb_year"]) == (2023, 2024)
    names = _part(draft, "names")
    assert "2023" in str(names["details"]), names

    draft.change({"tmdb_id": "7"})
    _work(draft)
    assert draft.request.year is None
    assert _part(draft, "match")["details"]["year"] == 2024


# --------------------------------------------------------------------------
# screenshots
# --------------------------------------------------------------------------
def test_pasted_links_are_used_as_they_are(config: ConfigManager, movie: Path) -> None:
    pasted = (
        "[url=https://img.example/1][img]https://img.example/1.png[/img][/url] "
        "[url=https://img.example/2][img]https://img.example/2.png[/img][/url]"
    )
    draft = _draft(config, movie, no_screenshots=False, screenshot_urls=pasted)
    details = _part(draft, "screenshots")["details"]
    assert [link["shown"] for link in details["links"]] == [
        "https://img.example/1.png",
        "https://img.example/2.png",
    ]
    assert not details["comparison"]
    assert draft.ready
    context = draft._context
    assert context is not None
    hosts = context.shared_data.tracker_image_hosts
    assert hosts[AITHER].img_to is ImageSource.URLS

    # they can be sent on to another host, or nowhere
    draft.change({"tracker_hosts": {"AITHER": "Disabled"}})
    _work(draft)
    hosts = context.shared_data.tracker_image_hosts
    assert hosts[AITHER].img_from is ImageSource.URLS
    assert hosts[AITHER].img_to is not ImageSource.URLS

    draft.change({"own_comparison": True, "tracker_hosts": None})
    _work(draft)
    assert _part(draft, "screenshots")["details"]["comparison"]

    draft.change({"screenshot_urls": None, "no_screenshots": True})
    _work(draft)
    assert _part(draft, "screenshots")["details"]["links"] == []
    assert not context.shared_data.url_data


@pytest.mark.parametrize(
    ("given", "problem"),
    [
        ({"screenshot_urls": "no links here"}, "No image links"),
        (
            {"screenshot_urls": "https://a.example/1.png", "own_comparison": True},
            "source and an encode",
        ),
    ],
)
def test_links_that_cannot_be_used_are_a_problem_there(
    config: ConfigManager, movie: Path, given: dict[str, Any], problem: str
) -> None:
    draft = _draft(config, movie, no_screenshots=False, **given)
    part = _part(draft, "screenshots")
    assert part["state"] == "error"
    assert problem in part["problem"]


def test_a_folder_can_hold_comparisons(
    config: ConfigManager, movie: Path, tmp_path: Path
) -> None:
    folder = tmp_path / "own"
    folder.mkdir()
    for name in ("1a.png", "1b.png"):
        (folder / name).write_bytes(b"png")
    draft = _draft(
        config, movie, no_screenshots=False, screenshot_dir=folder, own_comparison=True
    )
    assert _part(draft, "screenshots")["details"]["comparison"]
    assert _part(draft, "review")["details"]["comparison"]


def _comparing(
    config: ConfigManager, *, draft: bool = True, encode: int = 800, **request: Any
) -> Run:
    """A run whose source is 1920x1080, and its encode `encode` high."""

    def video(height: int) -> Any:
        track = SimpleNamespace(width=1920, height=height)
        return SimpleNamespace(video_tracks=[track])

    source, media = Path("source.mkv"), Path("encode.mkv")
    media_input = SimpleNamespace(
        comparison_pair=ComparisonPair(source=source, media=media, script=None),
        file_list_mediainfo={source: video(1080), media: video(encode)},
    )
    return cast(
        Run,
        SimpleNamespace(
            context=SimpleNamespace(media_input=media_input),
            settings=config.settings,
            request=_request(media, **request),
            draft=draft,
            log=lambda *_args: None,
        ),
    )


def test_a_crop_given_by_hand_wins(config: ConfigManager) -> None:
    shots = config.settings.screenshots
    shots.mode, shots.crop_mode = ScreenShotMode.SIMPLE_SS_COMP, Cropping.AUTO
    assert (comparison_crop(_comparing(config)) or {})["by"] == "auto"
    assert _crop(_comparing(config)) == (None, None)
    # nothing to crop when both are of a size
    assert comparison_crop(_comparing(config, encode=1080)) is None

    run = _comparing(config, crop=(140, 140, 0, 0))
    assert comparison_crop(run) == {
        "by": "given",
        "values": [140, 140, 0, 0],
        "source": [1920, 1080],
        "encode": [1920, 800],
    }
    values, mode = _crop(run)
    assert values is not None and values.crop_values == CropValues(140, 140, 0, 0)
    assert mode is Cropping.MANUAL
    # all 0 is a decision too: the profile's crop is not used instead
    assert _crop(_comparing(config, crop=(0, 0, 0, 0))) == (None, Cropping.DISABLED)


def test_a_profile_that_crops_by_hand_asks_a_draft_for_it(
    config: ConfigManager,
) -> None:
    shots = config.settings.screenshots
    shots.mode, shots.crop_mode = ScreenShotMode.SIMPLE_SS_COMP, Cropping.MANUAL
    with pytest.raises(WorkflowError, match="cut off the source"):
        _crop(_comparing(config))
    # a run with no page goes on without one
    assert _crop(_comparing(config, draft=False)) == (None, None)


@pytest.mark.parametrize("crop", [[1, 2], [0, 0, 0, -2], ["a", 0, 0, 0]])
def test_a_crop_that_is_not_one_is_refused(
    config: ConfigManager, movie: Path, crop: list[Any]
) -> None:
    draft = _draft(config, movie)
    with pytest.raises(ValueError):
        draft.change({"crop": crop})


def test_screenshots_are_made_again_for_a_new_crop_only(
    config: ConfigManager, movie: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config.settings.screenshots.enabled = True
    fresh: list[bool] = []
    fails = False

    def shoot(run: Run) -> None:
        fresh.append(run.fresh_screenshots)
        if fails:
            raise WorkflowError("No room")
        run.shots = ScreenshotChoice(tmp_path, [], [], [], False)

    monkeypatch.setattr("nfoforge.core.workflow.draft.screenshots", shoot)
    draft = _draft(config, movie, no_screenshots=False)
    fails = True
    draft.change({"crop": [2, 2, 0, 0]})
    # also when the server stopped before they were made
    draft = ReleaseDraft.open(_workflow(config, NamedProcess()), draft.path)
    _work(draft)
    fails = False
    draft.redo(Part.SCREENSHOTS)
    _work(draft)
    draft.change({"picks": [1]})
    _work(draft)
    assert fresh == [False, True, True, False]


# --------------------------------------------------------------------------
# notes and the torrent client
# --------------------------------------------------------------------------
def test_a_release_videoforge_made_has_its_encode_log(
    config: ConfigManager, movie: Path
) -> None:
    record = write_record(
        movie.parent / "Source.mkv_tmp" / "main", movie, ["frame I:1", "encoded 2"]
    )
    draft = _draft(config, movie)
    details = _part(draft, "notes")["details"]
    assert details["encode_logs"] == "frame I:1\nencoded 2"
    assert details["encode_log_from"] == str(record)

    draft._baseline["encode_logs"] = "the plugin's"  # which knows better
    for given, used in ((None, "the plugin's"), ("mine", "mine"), ("", "")):
        draft.change({"encode_logs": "x"})
        draft.change({"encode_logs": given})
        _work(draft)
        details = _part(draft, "notes")["details"]
        assert (details["encode_logs"], details["encode_log_from"]) == (used, None)


def test_encode_logs_go_with_the_release(config: ConfigManager, movie: Path) -> None:
    draft = _draft(config, movie, encode_logs="x264 [info]: done")
    assert _part(draft, "notes")["details"]["encode_logs"] == "x264 [info]: done"
    context = draft._context
    assert context is not None
    assert context.shared_data.encode_logs == "x264 [info]: done"

    # what a plugin gave comes back, unless none is asked for
    draft._baseline["encode_logs"] = "the plugin's"
    for given, used in ((None, "the plugin's"), ("", "")):
        draft.change({"encode_logs": given})
        _work(draft)
        assert _part(draft, "notes")["details"]["encode_logs"] == used


def test_a_save_location_for_one_release(config: ConfigManager, movie: Path) -> None:
    client = config.settings.torrent_clients.qbittorrent
    draft = _draft(config, movie)
    assert _part(draft, "review")["details"]["save_path"] is None

    client.enabled = True
    client.save_path_mode = QBittorrentSavePathMode.SOURCE
    draft.redo(Part.REVIEW)
    _work(draft)
    location = _part(draft, "review")["details"]["save_path"]
    assert location["path"] == location["configured"] == str(movie.parent)

    draft.change({"save_path": "/downloads/films"})
    _work(draft)
    location = _part(draft, "review")["details"]["save_path"]
    assert location["path"] == "/downloads/films"
    assert location["configured"] == str(movie.parent)

    process = NamedProcess()
    sent: list[str] = []
    process.process_trackers = lambda **kwargs: sent.append(  # type: ignore[method-assign]
        kwargs["context"].torrent_client_options.save_path_overrides[QBIT]
    )
    result = _upload(draft, config, process)
    assert result.state is JobState.COMPLETE, result.error
    assert sent == ["/downloads/films"]


def test_a_save_location_that_cannot_be_worked_out_holds_up_the_upload(
    config: ConfigManager, movie: Path
) -> None:
    client = config.settings.torrent_clients.qbittorrent
    client.enabled = True
    client.save_path_mode = QBittorrentSavePathMode.TEMPLATE
    client.save_path_template = "/films/{nonsense}"
    draft = _draft(config, movie)
    review = _part(draft, "review")
    assert review["state"] == "error"
    assert "nonsense" in review["details"]["save_path"]["problem"]

    draft.change({"no_inject": True})
    _work(draft)
    assert draft.ready
    draft.change({"no_inject": None, "save_path": "/films"})
    _work(draft)
    assert draft.ready


# --------------------------------------------------------------------------
# a disc's playlist
# --------------------------------------------------------------------------
def test_a_disc_can_go_out_as_another_playlist(
    config: ConfigManager, movie: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    del movie  # its fake MediaInfo reader
    disc = make_bluray(
        tmp_path / "The.Movie.2024.1080p.BluRay-GRP",
        {"00800": [("00001", 0, 7200)], "00801": [("00002", 0, 7500)]},
        {"00001": 4900, "00002": 5000},
    )
    monkeypatch.setattr(
        "nfoforge.core.workflow.steps._describe_disc", lambda *_args: None
    )
    draft = ReleaseDraft.create(_workflow(config, NamedProcess()), _request(disc))
    draft.work()
    assert _part(draft, "input")["question"].id == "playlist"
    draft.change({"playlist": "00800"})
    draft.work()
    details = _part(draft, "input")["details"]
    assert details["playlist"] == "00800"
    assert [item["value"] for item in details["playlists"]] == ["00800", "00801"]
    draft.change({"playlist": "00801"})
    draft.work()
    assert _part(draft, "input")["details"]["playlist"] == "00801"
