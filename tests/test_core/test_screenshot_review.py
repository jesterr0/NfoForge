"""Choosing screenshots without the desktop viewer: the review page, the
answers it produces, and reusing images a stopped run already generated."""

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from nfoforge.core.screenshots.plan import (
    COMPARISON_DIR_NAME,
    SELECTED_DIR_NAME,
    already_generated,
    auto_picks,
    forget_generated,
    mark_generated,
    move_to_selected,
    restore_candidates,
    screenshot_groups,
)
from nfoforge.core.screenshots.review import (
    AUTO,
    REVIEW_PAGE_NAME,
    answer_for,
    parse_picks,
    pick_problem,
    write_review_page,
)
from nfoforge.enums.screen_shot_mode import ScreenShotMode


@pytest.mark.parametrize(
    ("value", "picks"),
    [
        ("auto", None),
        ("AUTO", None),
        ("", None),
        (None, None),
        (True, None),  # "yes" on the command line
        (3, [2]),
        ("3", [2]),
        ("1,4,7", [0, 3, 6]),
        ("1 4  7", [0, 3, 6]),
        ("7,1,1", [0, 6]),
        ("2-4", [1, 2, 3]),
        ("4-2, 8", [1, 2, 3, 7]),
        ([1, "3"], [0, 2]),
    ],
)
def test_parse_picks(value: Any, picks: list[int] | None) -> None:
    assert parse_picks(value, 8) == picks


@pytest.mark.parametrize("value", ["0", "9", "1,x", False, [None], ",", "1-9"])
def test_parse_picks_refuses(value: Any) -> None:
    with pytest.raises(ValueError):
        parse_picks(value, 8)


def test_pick_problem_counts_images_two_per_pair() -> None:
    assert pick_problem(3, comparison=True, minimum=4, maximum=12) is None
    assert "at least 2" in (
        pick_problem(1, comparison=True, minimum=4, maximum=12) or ""
    )
    assert "at most 6" in (
        pick_problem(7, comparison=True, minimum=4, maximum=12) or ""
    )
    assert pick_problem(50, comparison=False, minimum=0, maximum=0) is None


def test_answer_for() -> None:
    assert answer_for([3, 0], [0, 3]) == AUTO
    assert answer_for([4, 0], [0, 3]) == "1,5"


def _shots(folder: Path, pairs: int) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for number in range(1, pairs + 1):
        (folder / f"{number:02}a_source__{number}.png").write_bytes(b"png")
        (folder / f"{number:02}b_encode__{number}.png").write_bytes(b"png")


def test_groups_picks_and_moves(tmp_path: Path) -> None:
    _shots(tmp_path / COMPARISON_DIR_NAME, 5)
    groups = screenshot_groups(tmp_path, comparison=True)
    assert [len(group) for group in groups] == [2] * 5

    picks = auto_picks(len(groups), comparison=True, maximum=6)
    assert picks == [0, 2, 4]

    chosen = move_to_selected(tmp_path, [groups[i] for i in picks])
    assert len(chosen) == 6
    assert all(path.parent.name == SELECTED_DIR_NAME for path in chosen)

    restore_candidates(tmp_path)
    assert len(screenshot_groups(tmp_path, comparison=True)) == 5
    assert not any((tmp_path / SELECTED_DIR_NAME).iterdir())


def _plan(tmp_path: Path, **changes: Any) -> Any:
    values: dict[str, Any] = {
        "mode": ScreenShotMode.ADV_SS_COMP,
        "media_file": tmp_path / "encode.mkv",
        "source_file": tmp_path / "source.mkv",
        "output_directory": tmp_path,
        "total_images": 6,
        "trim": (10, 10),
        "re_sync": 0,
        "auto_accept": True,
    }
    return SimpleNamespace(**(values | changes))


def test_already_generated_needs_the_same_plan_and_the_images(tmp_path: Path) -> None:
    plan = _plan(tmp_path)
    assert not already_generated(plan)

    _shots(tmp_path / COMPARISON_DIR_NAME, 3)
    mark_generated(plan)
    assert already_generated(plan)
    assert not already_generated(_plan(tmp_path, total_images=8))

    forget_generated(plan)
    assert not already_generated(plan)


def test_already_generated_without_images_is_false(tmp_path: Path) -> None:
    plan = _plan(tmp_path)
    mark_generated(plan)
    assert not already_generated(plan)


def test_review_page_links_relatively_and_escapes(tmp_path: Path) -> None:
    _shots(tmp_path / COMPARISON_DIR_NAME, 3)
    (tmp_path / "img_sync").mkdir()
    sync = tmp_path / "img_sync" / "01a_source__5.png"
    sync.write_bytes(b"png")
    groups = screenshot_groups(tmp_path, comparison=True)

    page = write_review_page(
        tmp_path,
        groups,
        comparison=True,
        automatic=[0, 2],
        minimum=4,
        maximum=12,
        title="<Movie> & Co",
        sync_images=[sync],
    )

    assert page == tmp_path / REVIEW_PAGE_NAME
    text = page.read_text(encoding="utf-8")
    assert "&lt;Movie&gt; &amp; Co" in text
    assert "<Movie>" not in text
    assert "img_comparison/01a_source__1.png" in text
    assert str(tmp_path) not in text  # the folder can be copied elsewhere
    assert "could not confirm" in text
    assert '"automatic": [0, 2]' in text
