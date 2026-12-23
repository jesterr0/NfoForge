"""Whether the chosen trackers can take a release."""

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from nfoforge.backend.trackers.media_support import (
    UNIT3D_TRACKERS,
    UNSUPPORTED_SERIES_TRACKERS,
)
from nfoforge.context.processing_context import ProcessingContext
from nfoforge.core.trackers.validate import (
    known_tracker_names,
    missing_nfo_templates,
    multi_season_pack_warning,
    resolve_tracker_names,
    series_unsupported_trackers,
    tracker_profile_problems,
)
from nfoforge.enums.media_type import MediaType
from nfoforge.enums.tracker_selection import TrackerSelection
from tests.job_helpers import populate_context, write_sample_media

AITHER = TrackerSelection.AITHER
HUNO = TrackerSelection.HUNO


def _tracker(
    *, upload_enabled: bool = True, nfo_template: str = "", announce_url: str = ""
) -> Any:
    return SimpleNamespace(
        upload_enabled=upload_enabled,
        nfo_template=nfo_template,
        announce_url=announce_url,
    )


def _selector(templates: dict[str, str]) -> Any:
    return SimpleNamespace(
        load_templates=lambda: {name: Path(name) for name in templates},
        read_template=lambda name: templates.get(name),
    )


@pytest.fixture
def context(tmp_path: Path) -> ProcessingContext:
    context = ProcessingContext()
    populate_context(context, write_sample_media(tmp_path))
    return context


def test_a_healthy_profile_has_no_problems() -> None:
    problems = tracker_profile_problems(
        [AITHER], {AITHER: _tracker(nfo_template="default")}, _selector({"default": ""})
    )

    assert problems == []


def test_profile_problems_name_each_tracker_and_reason() -> None:
    problems = tracker_profile_problems(
        [AITHER, HUNO, TrackerSelection.LST],
        {
            AITHER: _tracker(upload_enabled=False),
            HUNO: _tracker(nfo_template="deleted"),
        },
        _selector({}),
    )

    assert problems == [
        f"{AITHER}: uploads are disabled in this config",
        f"{HUNO}: NFO template 'deleted' no longer exists",
        f"{TrackerSelection.LST}: not configured in this config",
    ]


def test_an_announce_url_that_is_none_is_a_problem() -> None:
    tracker_map = {
        AITHER: _tracker(announce_url="fix: not what was to be pasted"),
        HUNO: _tracker(announce_url="https://example.invalid/announce"),
    }

    (problem,) = tracker_profile_problems([AITHER, HUNO], tracker_map, _selector({}))
    assert problem.startswith(f"{AITHER}: the configured announce URL is not a valid")


def test_no_template_at_all_is_left_to_missing_nfo_templates() -> None:
    tracker_map = {AITHER: _tracker(nfo_template="")}

    assert tracker_profile_problems([AITHER], tracker_map, _selector({})) == []
    assert missing_nfo_templates([AITHER], tracker_map) == [AITHER]


def test_series_unsupported_trackers_only_applies_to_series() -> None:
    unsupported = next(iter(UNSUPPORTED_SERIES_TRACKERS))

    assert series_unsupported_trackers([unsupported, AITHER], MediaType.SERIES) == [
        unsupported
    ]
    assert series_unsupported_trackers([unsupported], MediaType.MOVIE) == []
    assert series_unsupported_trackers([unsupported], None) == []


def test_multi_season_warning_needs_a_unit3d_tracker(
    context: ProcessingContext,
) -> None:
    assert AITHER in UNIT3D_TRACKERS
    non_unit3d = [TrackerSelection.PASS_THE_POPCORN]
    assert non_unit3d[0] not in UNIT3D_TRACKERS

    assert multi_season_pack_warning(non_unit3d, context) is None
    # a single-file movie is never a multi-season pack
    assert multi_season_pack_warning([AITHER], context) is None


# --------------------------------------------------------------------------
# naming trackers
# --------------------------------------------------------------------------
def test_every_tracker_has_a_short_code_that_names_no_other() -> None:
    owners: dict[str, TrackerSelection] = {}
    for tracker in TrackerSelection:
        names = (*tracker.short_names, str(tracker), tracker.name)
        for name in {name.casefold() for name in names}:
            assert owners.setdefault(name, tracker) is tracker, name


@pytest.mark.parametrize(
    ("name", "tracker"),
    [
        ("tl", TrackerSelection.TORRENT_LEECH),
        ("RFX", TrackerSelection.REELFLIX),
        ("rf", TrackerSelection.REELFLIX),
        (" lst ", TrackerSelection.LST),
        ("TorrentLeech", TrackerSelection.TORRENT_LEECH),
        ("torrent_leech", TrackerSelection.TORRENT_LEECH),
    ],
)
def test_a_tracker_is_named_by_code_label_or_enum_name(
    name: str, tracker: TrackerSelection
) -> None:
    tracker_map = {member: object() for member in TrackerSelection}
    assert resolve_tracker_names([name], tracker_map) == ([tracker], [])


def test_a_short_code_for_a_tracker_not_in_the_profile_is_unknown() -> None:
    assert resolve_tracker_names(["tl", "ath"], {AITHER: object()}) == (
        [AITHER],
        ["tl"],
    )


def test_known_tracker_names_lists_code_then_label() -> None:
    assert known_tracker_names([HUNO, AITHER]) == "ATH (Aither), HUNO (HUNO)"
