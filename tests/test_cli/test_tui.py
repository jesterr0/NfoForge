"""The command line's full-screen interface, driven with Textual's Pilot."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path
import threading
from typing import Any, ClassVar

from PIL import Image as PILImage
import pytest
from textual.app import App
from textual.binding import Binding
from textual.pilot import Pilot
from textual.widgets import Input, Select, Static

from nfoforge.cli import tui
from nfoforge.cli.tui.app import RunApp
from nfoforge.cli.tui.images import Candidate
from nfoforge.cli.tui.questions import QuestionScreen
from nfoforge.core.workflow.answers import Field, FieldKind
from nfoforge.core.workflow.decisions import (
    DECLINED,
    Decision,
    DecisionKind,
    DecisionShape,
    plugin_subject,
)
from nfoforge.core.workflow.events import (
    EventSink,
    LogLevel,
    LogLine,
    ProgressEvent,
    StageStarted,
)

_UNSET = object()


class _Host(App[None]):
    """Puts one question up and keeps its answer."""

    BINDINGS: ClassVar = [Binding("ctrl+q", "stop", priority=True)]

    def __init__(self, decision: Decision) -> None:
        super().__init__()
        self.decision = decision
        self.answer: Any = _UNSET

    def on_mount(self) -> None:
        self.push_screen(QuestionScreen(self.decision), self._answered)

    def _answered(self, value: Any) -> None:
        self.answer = value

    def action_stop(self) -> None:
        # the run's app routes Ctrl+Q to the question; so does this host
        screen = self.screen
        if isinstance(screen, QuestionScreen):
            screen.action_stop()


def _answer(
    decision: Decision,
    steps: Callable[[Pilot[None]], Awaitable[None]],
    size: tuple[int, int] = (80, 24),
) -> Any:
    async def scenario() -> Any:
        app = _Host(decision)
        async with app.run_test(size=size) as pilot:
            await pilot.pause()
            await steps(pilot)
            await pilot.pause()
        return app.answer

    return asyncio.run(scenario())


def _problem(pilot: Pilot[None]) -> str:
    return str(pilot.app.screen.query_one("#problem", Static).render())


def _plugin(name: str, shape: DecisionShape, **kwargs: Any) -> Decision:
    return Decision(
        DecisionKind.PLUGIN,
        f"Question {name}?",
        subject=plugin_subject("someplugin", name),
        shape=shape,
        **kwargs,
    )


def test_available() -> None:
    assert tui.available()


# --------------------------------------------------------------------------
# forms
# --------------------------------------------------------------------------
@pytest.mark.parametrize(("key", "expected"), [("y", True), ("n", False)])
def test_confirm_by_key(key: str, expected: bool) -> None:
    decision = Decision(
        DecisionKind.RENAME,
        "Rename these?",
        default=True,
        context={"files": ["a.mkv", "b.mkv"]},
    )

    async def steps(pilot: Pilot[None]) -> None:
        await pilot.press(key)

    assert _answer(decision, steps) is expected


def test_confirm_enter_takes_the_default_button() -> None:
    decision = Decision(DecisionKind.DUPES_FOUND, "Upload anyway?", default=False)

    async def steps(pilot: Pilot[None]) -> None:
        await pilot.press("enter")

    assert _answer(decision, steps) is False


def test_choice_starts_on_the_default() -> None:
    decision = _plugin(
        "season",
        DecisionShape.CHOICE,
        options=("1", "2", "3"),
        default="2",
        context={"labels": {"1": "Season 1", "2": "Season 2", "3": "Season 3"}},
    )

    async def steps(pilot: Pilot[None]) -> None:
        await pilot.press("down", "enter")

    assert _answer(decision, steps) == "3"


def test_multi_holds_its_limits() -> None:
    decision = _plugin(
        "match_source",
        DecisionShape.MULTI,
        options=("a", "b", "c"),
        context={"minimum": 2},
    )
    seen: list[str] = []

    async def steps(pilot: Pilot[None]) -> None:
        await pilot.press("space", "enter")
        await pilot.pause()
        seen.append(_problem(pilot))
        await pilot.press("down", "down", "space", "enter")

    assert _answer(decision, steps) == ["a", "c"]
    assert "at least 2" in seen[0]


def test_text_numeric() -> None:
    decision = Decision(DecisionKind.MAL_ID, "MyAnimeList ID?")

    async def steps(pilot: Pilot[None]) -> None:
        await pilot.press("4", "2", "enter")

    assert _answer(decision, steps) == 42


def test_text_needs_an_answer_unless_optional() -> None:
    decision = _plugin("processing_root", DecisionShape.TEXT)
    seen: list[str] = []

    async def steps(pilot: Pilot[None]) -> None:
        await pilot.press("enter")
        await pilot.pause()
        seen.append(_problem(pilot))
        await pilot.press(*"/data", "enter")

    assert _answer(decision, steps) == "/data"
    assert "needed" in seen[0]


def test_fields_move_on_with_enter_and_hide_secrets() -> None:
    decision = _plugin(
        "api_token",
        DecisionShape.FIELDS,
        context={
            "fields": [
                Field("user", "User").to_dict(),
                Field("token", "API token", FieldKind.SECRET).to_dict(),
                Field("note", required=False).to_dict(),
            ]
        },
    )
    masked: list[bool] = []

    async def steps(pilot: Pilot[None]) -> None:
        await pilot.press(*"me", "enter", *"s3cret", "enter")
        boxes = {box.name: box for box in pilot.app.screen.query(Input)}
        masked.extend(box.password for box in boxes.values())
        await pilot.press("enter")

    assert _answer(decision, steps) == {"user": "me", "token": "s3cret"}
    assert masked == [False, True, False]


def test_prompt_tokens_may_be_empty() -> None:
    decision = Decision(
        DecisionKind.PROMPT_TOKENS, "Tokens?", context={"tokens": ["prompt_a"]}
    )

    async def steps(pilot: Pilot[None]) -> None:
        await pilot.press("enter")

    assert _answer(decision, steps) == {"prompt_a": ""}


def test_mapping_one_picker_per_row() -> None:
    decision = _plugin(
        "audio_map",
        DecisionShape.MAPPING,
        options=("1.1:DeeZy", "1.2:DeeZy", "1.2:qaac"),
        default={"track 1": "1.1:DeeZy"},
        context={
            "rows": ["track 1", "track 2"],
            "row_labels": {"track 1": "#1 English", "track 2": "#2 Commentary"},
        },
    )
    seen: list[str] = []

    async def steps(pilot: Pilot[None]) -> None:
        await pilot.press("ctrl+s")
        await pilot.pause()
        seen.append(_problem(pilot))
        pickers = list(pilot.app.screen.query(Select))
        pickers[1].value = "1.2:qaac"
        await pilot.press("ctrl+s")

    assert _answer(decision, steps) == {"track 1": "1.1:DeeZy", "track 2": "1.2:qaac"}
    assert "track 2" in seen[0]


def test_episode_mapping() -> None:
    decision = Decision(
        DecisionKind.EPISODE_MAPPING,
        "Which episodes?",
        context={"files": ["a.mkv", "b.mkv"]},
    )

    async def steps(pilot: Pilot[None]) -> None:
        await pilot.press(*"S01E01", "enter", *"1 2", "enter")

    assert _answer(decision, steps) == {
        "a.mkv": {"season": 1, "episode": 1},
        "b.mkv": {"season": 1, "episode": 2},
    }


def test_ctrl_q_declines() -> None:
    decision = _plugin("season", DecisionShape.CHOICE, options=("1", "2"))

    async def steps(pilot: Pilot[None]) -> None:
        await pilot.press("ctrl+q")

    assert _answer(decision, steps) is DECLINED


# --------------------------------------------------------------------------
# images
# --------------------------------------------------------------------------
def _pick_decision(tmp_path: Path, *, comparison: bool = False) -> Decision:
    groups = []
    for number in range(1, 5):
        group = []
        for side in ("src", "enc") if comparison else ("shot",):
            path = tmp_path / f"{number:02}_{side}.png"
            PILImage.new("RGB", (64, 36), (number * 40, 0, 0)).save(path)
            group.append(str(path))
        groups.append(group)
    return Decision(
        DecisionKind.SCREENSHOT_PICK,
        "Pick the screenshots",
        default="auto",
        context={
            "review_page": str(tmp_path / "review.html"),
            "candidates": len(groups),
            "images": groups,
            "automatic": [1, 2],
            "comparison": comparison,
            "minimum": 0,
            "maximum": 0,
        },
    )


def test_images_automatic_picks_answer_auto(tmp_path: Path) -> None:
    async def steps(pilot: Pilot[None]) -> None:
        await pilot.press("enter")

    assert _answer(_pick_decision(tmp_path), steps) == "auto"


def test_images_picked_by_number(tmp_path: Path) -> None:
    async def steps(pilot: Pilot[None]) -> None:
        # off the first, onto the fourth (down a row, right one)
        await pilot.press("space", "down", "right", "space", "enter")

    assert _answer(_pick_decision(tmp_path), steps) == "2,4"


def test_images_back_to_automatic(tmp_path: Path) -> None:
    async def steps(pilot: Pilot[None]) -> None:
        await pilot.press("space", "right", "right", "space", "a", "enter")

    assert _answer(_pick_decision(tmp_path), steps) == "auto"


def test_images_show_both_sides_of_a_pair(tmp_path: Path) -> None:
    cells: list[int] = []

    async def steps(pilot: Pilot[None]) -> None:
        await pilot.pause(0.2)
        cells.extend(len(cell.paths) for cell in pilot.app.screen.query(Candidate))
        await pilot.press("enter")

    assert _answer(_pick_decision(tmp_path, comparison=True), steps) == "auto"
    assert cells == [2, 2, 2, 2]


def test_images_wide_terminal_has_more_columns(tmp_path: Path) -> None:
    async def steps(pilot: Pilot[None]) -> None:
        # four columns: right three times reaches the fourth
        await pilot.press("space", "space", "right", "right", "right", "space")
        await pilot.press("enter")

    assert _answer(_pick_decision(tmp_path), steps, size=(160, 40)) == "1,2,4"


def test_images_a_bad_file_does_not_stop_the_grid(tmp_path: Path) -> None:
    decision = _pick_decision(tmp_path)
    Path(decision.context["images"][0][0]).write_bytes(b"not an image")

    async def steps(pilot: Pilot[None]) -> None:
        await pilot.pause(0.2)
        await pilot.press("enter")

    assert _answer(decision, steps) == "auto"


def test_images_without_paths_take_numbers(tmp_path: Path) -> None:
    decision = _pick_decision(tmp_path)
    context = {**decision.context}
    del context["images"]
    decision = Decision(decision.kind, decision.prompt, context=context)

    async def steps(pilot: Pilot[None]) -> None:
        # the suggested "auto" is selected, so typing replaces it
        await pilot.press(*"1,3", "enter")

    assert _answer(decision, steps) == "1,3"


# --------------------------------------------------------------------------
# the run
# --------------------------------------------------------------------------
def _run_app(job: Callable[[Any, EventSink], Any], steps: Any) -> RunApp[Any]:
    async def scenario() -> RunApp[Any]:
        app = RunApp("release", job)
        async with app.run_test() as pilot:
            await steps(pilot)
        return app

    return asyncio.run(scenario())


async def _until(pilot: Pilot[None], condition: Callable[[], bool]) -> None:
    for _ in range(200):
        if condition():
            return
        await pilot.pause(0.02)
    raise AssertionError("never happened")


def test_run_shows_events_asks_and_ends() -> None:
    question = _plugin("season", DecisionShape.CHOICE, options=("1", "2"))

    def job(ask: Any, sink: EventSink) -> str:
        sink.emit(StageStarted("input"))
        sink.emit(ProgressEvent("input", "Reading", current=1, total=2))
        sink.emit(LogLine("careful", LogLevel.WARNING))
        answer = ask(question)
        sink.emit(LogLine(f"got {answer}"))
        return f"done {answer}"

    async def steps(pilot: Pilot[None]) -> None:
        await _until(pilot, lambda: isinstance(pilot.app.screen, QuestionScreen))
        await pilot.press("down", "enter")
        app = pilot.app
        assert isinstance(app, RunApp)
        await _until(pilot, lambda: app.outcome.ended)
        await pilot.pause()
        await pilot.press("enter")

    app = _run_app(job, steps)
    assert app.outcome.result == "done 2"
    assert not app.outcome.interrupted
    assert [line.message for line in app.outcome.notices] == ["careful"]


def test_run_stops_at_the_next_question_after_ctrl_q() -> None:
    release = threading.Event()
    asked: list[Any] = []

    def job(ask: Any, _sink: EventSink) -> str:
        release.wait(5)
        asked.append(ask(_plugin("season", DecisionShape.CHOICE, options=("1",))))
        return "ended"

    async def steps(pilot: Pilot[None]) -> None:
        await pilot.pause()
        await pilot.press("ctrl+q")
        release.set()
        app = pilot.app
        assert isinstance(app, RunApp)
        await _until(pilot, lambda: app.outcome.ended)
        await pilot.press("enter")

    app = _run_app(job, steps)
    assert asked == [DECLINED]
    assert app.outcome.result == "ended"


def test_run_errors_are_kept_for_the_caller() -> None:
    def job(_ask: Any, _sink: EventSink) -> str:
        raise ValueError("broken")

    async def steps(pilot: Pilot[None]) -> None:
        app = pilot.app
        assert isinstance(app, RunApp)
        await _until(pilot, lambda: app.outcome.ended)
        await pilot.press("enter")

    app = _run_app(job, steps)
    assert isinstance(app.outcome.error, ValueError)


def test_leaving_mid_run_is_an_interruption() -> None:
    release = threading.Event()

    def job(_ask: Any, _sink: EventSink) -> str:
        release.wait(5)
        return "late"

    async def steps(pilot: Pilot[None]) -> None:
        await pilot.pause()
        await pilot.press("ctrl+q", "ctrl+q")

    app = _run_app(job, steps)
    release.set()
    assert app.outcome.interrupted
    assert not app.outcome.ended


def test_a_pair_is_padded_to_one_frame_size() -> None:
    from nfoforge.cli.tui.images import _framed

    source = PILImage.new("RGB", (640, 360), (255, 255, 255))
    encode = PILImage.new("RGB", (640, 266), (255, 255, 255))

    framed = _framed([source, encode, None])

    assert [image.size for image in framed if image is not None] == [(640, 360)] * 2
    assert framed[2] is None
    padded = framed[1]
    assert padded is not None
    # centred on black, not stretched
    assert padded.getpixel((0, 0)) == (0, 0, 0)
    assert padded.getpixel((320, 180)) == (255, 255, 255)


def test_a_cell_is_titled_by_its_frame_number(tmp_path: Path) -> None:
    decision = _pick_decision(tmp_path)
    groups = []
    for number, group in enumerate(decision.context["images"], start=1):
        renamed = Path(group[0]).with_name(f"{number:02}a_source__{number * 1000}.png")
        Path(group[0]).rename(renamed)
        groups.append([str(renamed)])
    decision = Decision(
        decision.kind, decision.prompt, context={**decision.context, "images": groups}
    )
    titles: list[str] = []

    async def steps(pilot: Pilot[None]) -> None:
        titles.extend(
            str(cell.query_one(".title", Static).render())
            for cell in pilot.app.screen.query(Candidate)
        )
        await pilot.press("enter")

    assert _answer(decision, steps) == "auto"
    assert titles[0] == "[x] 1  frame 1000"


def test_o_serves_the_review_page_over_ssh(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SSH_CONNECTION", "10.0.0.2 51000 10.0.0.9 22")
    decision = _pick_decision(tmp_path)
    (tmp_path / "review.html").write_text("page", encoding="utf-8")
    shown: list[str] = []

    async def steps(pilot: Pilot[None]) -> None:
        await pilot.press("o")
        await pilot.pause()
        shown.append(str(pilot.app.screen.query_one("#served", Static).render()))
        await pilot.press("enter")

    assert _answer(decision, steps) == "auto"
    assert "/review.html" in shown[0]
    assert "ssh -L" in shown[0]


def test_half_blocks_carry_two_pixels_per_character() -> None:
    from nfoforge.cli.tui.images import BlockImage, half_blocks

    image = PILImage.new("RGB", (4, 4), (255, 0, 0))
    image.paste((0, 0, 255), (0, 2, 4, 4))  # lower half blue

    lines = half_blocks(image, 4)

    assert len(lines) == BlockImage.rows_for(image, 4) == 2
    assert all(len(line) == 4 for line in lines)
    top, bottom = lines[0][0].style, lines[1][0].style
    assert top is not None and bottom is not None
    assert top.color is not None and top.color.triplet == (255, 0, 0)
    assert bottom.bgcolor is not None and bottom.bgcolor.triplet == (0, 0, 255)


def test_a_wide_frame_keeps_its_shape() -> None:
    from nfoforge.cli.tui.images import BlockImage

    # 16:9 at 32 characters: 18 pixel rows, 9 character rows
    assert BlockImage.rows_for(PILImage.new("RGB", (1920, 1080)), 32) == 9
