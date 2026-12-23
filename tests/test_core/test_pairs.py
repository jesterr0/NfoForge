"""Encodes and their sources, as an input plugin matched them."""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
from typing import Any

import pytest

from nfoforge.config.config import ConfigManager
from nfoforge.core import video_frame
from nfoforge.core.video_frame import VideoFrameError, draw_frame
from nfoforge.core.workflow.decisions import (
    Decision,
    DecisionKind,
    DecisionShape,
    InteractivePolicy,
)
from nfoforge.core.workflow.draft import Part, ReleaseDraft
from nfoforge.core.workflow.pairs import clean_move, shown_pairs
from nfoforge.plugins.api import InputPrepareRequest, PluginDefinition, PluginInputError
from tests.test_core.test_draft import NamedProcess, _part, _work, _workflow
from tests.test_core.test_workflow_engine import _request, config, movie

__all__ = ["config", "movie"]  # fixtures

SOURCE, CHECKS = "plugin:demo:source", "plugin:demo:checks"


def _question(name: str, shape: DecisionShape, **context: Any) -> Decision:
    return Decision(
        DecisionKind.PLUGIN,
        f"{name}?",
        subject=f"demo:{name}",
        shape=shape,
        context=context,
    )


def _drafted(config: ConfigManager, movie: Path, fails: bool = False) -> ReleaseDraft:
    def prepare(request: InputPrepareRequest) -> None:
        given = request.offer(
            _question("source", DecisionShape.TEXT, optional=True, reopens=[CHECKS])
        )
        source = given or "found.mkv"
        pair = {
            "source": source,
            "source_path": source,
            "encode": movie.name,
            "encode_path": str(movie),
            "fix": {"id": SOURCE, "path": source, "given": bool(given)},
        }
        request.show_pairs([pair])
        if fails and not given:
            raise PluginInputError("The checks failed")
        request.ask(_question("checks", DecisionShape.CONFIRM, pairs=[pair]))
        request.context.media_input.input_path = movie
        request.context.media_input.file_list[:] = [movie]

    config.settings.general.enable_plugins = True
    config.settings.plugins.wizard_page = "demo"
    config.plugin_manager.register(
        "demo",
        PluginDefinition(display_name="Demo", version="1.0", input_preparer=prepare),
        "test",
    )
    draft = ReleaseDraft.create(_workflow(config, NamedProcess()), _request(movie))
    _work(draft)
    return draft


def _source(draft: ReleaseDraft) -> str:
    [pair] = _part(draft, Part.INPUT)["details"]["pairs"]
    return pair["source"]


def test_a_source_can_be_changed_also_after_the_checks_were_agreed_to(
    config: ConfigManager, movie: Path
) -> None:
    draft = _drafted(config, movie)
    asked = _part(draft, Part.INPUT)["question"]
    assert asked is not None and asked.id == CHECKS  # the source was not asked for
    draft.change(answers={CHECKS: True})
    _work(draft)
    assert draft.ready
    assert _source(draft) == "found.mkv"

    draft.change(answers={SOURCE: "better.mkv"})
    _work(draft)
    # it was agreed to with another source
    asked = _part(draft, Part.INPUT)["question"]
    assert asked is not None and asked.id == CHECKS
    assert _source(draft) == "better.mkv"

    draft.change(answers={SOURCE: None, CHECKS: True})
    _work(draft)
    assert draft.ready
    assert _source(draft) == "found.mkv"


def test_the_pairs_are_shown_with_a_failure_and_can_be_changed_there(
    config: ConfigManager, movie: Path
) -> None:
    draft = _drafted(config, movie, fails=True)
    part = _part(draft, Part.INPUT)
    assert (part["state"], "checks failed" in part["problem"]) == ("error", True)
    assert _source(draft) == "found.mkv"

    draft.change(answers={SOURCE: "better.mkv"})
    _work(draft)
    assert _part(draft, Part.INPUT)["question"].id == CHECKS


def test_an_offered_question_is_never_put_to_a_person() -> None:
    def ask(_decision: Decision) -> Any:
        raise AssertionError("asked")

    question = _question("source", DecisionShape.TEXT)
    assert InteractivePolicy(ask).given(question) is None
    given = InteractivePolicy(ask, {SOURCE: "a.mkv"}).given(question)
    assert given is not None and given.value == "a.mkv"


def test_a_page_is_not_told_where_the_files_are() -> None:
    [shown] = shown_pairs([{"source_path": "/s/a.mkv", "encode_path": "/e/a.mkv"}])
    assert shown["frames"] is True
    assert "/s/a.mkv" not in str(shown) and "/e/a.mkv" not in str(shown)
    assert shown_pairs([{"source_path": "/s/a.mkv"}])[0]["frames"] is False


def test_a_move_is_put_in_the_form_the_page_draws() -> None:
    assert clean_move({"folder": "/f", "files": 2, "bytes": "x", "free": -1}) == {
        "folder": "/f",
        "files": 2,
        "bytes": 0,
        "free": None,
        "copies": False,
    }
    assert clean_move(None) is clean_move({"files": 2}) is None


# --------------------------------------------------------------------------
# frames
# --------------------------------------------------------------------------
@pytest.fixture(scope="module")
def ffmpeg() -> Path:
    program = shutil.which("ffmpeg")
    if program is None:
        pytest.skip("needs FFmpeg")
    return Path(program)


def test_the_same_moment_of_both_is_shown(
    ffmpeg: Path, config: ConfigManager, movie: Path, tmp_path: Path
) -> None:
    video = tmp_path / "video.mkv"
    subprocess.run(  # noqa: S603
        [
            str(ffmpeg), "-v", "error", "-f", "lavfi", "-i",
            "testsrc2=s=320x180:r=24:d=2", "-c:v", "mpeg4", str(video),
        ],
        check=True,
    )  # fmt: skip
    first, last = (draw_frame(ffmpeg, video, at) for at in (0.1, 0.9))
    assert first.startswith(b"\xff\xd8") and last.startswith(b"\xff\xd8")
    assert first != last

    draft = _drafted(config, movie)
    config.settings.dependencies.ffmpeg = ffmpeg
    draft.change(answers={SOURCE: str(video)})
    _work(draft)
    assert draft.pair_frame(0, "source", 0.1) == first
    with pytest.raises(VideoFrameError, match="no video"):
        draft.pair_frame(0, "encode", 0.1)  # a second of sound
    with pytest.raises(IndexError):
        draft.pair_frame(1, "source", 0.1)


def test_what_is_wrong_with_a_frame_is_said(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    program, video = tmp_path / "ffmpeg.exe", tmp_path / "a.mkv"
    program.touch()
    with pytest.raises(VideoFrameError, match="not set up"):
        draw_frame(None, video, 0.5)
    with pytest.raises(VideoFrameError, match="not where it was"):
        draw_frame(program, video, 0.5)

    video.touch()
    monkeypatch.setattr(video_frame, "_read", lambda _file: (100.0, True))
    asked: list[list[str]] = []

    def late(command: list[str], **_kwargs: Any) -> Any:
        asked.append(command)
        raise subprocess.TimeoutExpired(command, 1)

    monkeypatch.setattr(video_frame.subprocess, "run", late)
    with pytest.raises(VideoFrameError, match="too long"):
        draw_frame(program, video, 0.5, length=80)
    [command] = asked
    # the moment is counted in the shorter of the two, and HDR is made visible
    assert command[command.index("-ss") + 1] == "40.000"
    assert "tonemap" in command[command.index("-vf") + 1]
