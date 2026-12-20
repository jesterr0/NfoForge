import json
from pathlib import Path
import subprocess
from types import SimpleNamespace

import pytest

from nfoforge.backend.utils import frameforge_progress as progress_module
from nfoforge.backend.utils.frameforge_progress import (
    FrameForgeProgress,
    parse_version,
    supports_json_progress,
)


def _event(**data: object) -> str:
    return json.dumps(data) + "\n"


def test_json_events_drive_progress_and_completion() -> None:
    tracker = FrameForgeProgress()
    lines = [
        _event(
            event="step",
            step="index_source",
            message="Source index completed",
            progress=15,
        ),
        _event(event="log", level="info", message="Using existing index"),
        _event(
            event="image",
            kind="comparison",
            path="C:/out/01a_source__100.png",
            frame=100,
            progress=52,
        ),
        _event(event="done", output="C:/out", progress=100),
    ]

    messages = [tracker.feed(line) for line in lines]

    assert messages == [
        "Source index completed",
        "Using existing index",
        "Writing file: 01a_source__100.png, frame: 100",
        "Output: C:/out",
    ]
    assert tracker.completed
    assert tracker.progress == 100
    assert tracker.output == "C:/out"


def test_progress_never_goes_backwards() -> None:
    tracker = FrameForgeProgress()
    tracker.feed(_event(event="step", step="render", message="Rendering", progress=50))
    tracker.feed(
        _event(event="step", step="sync_frames", message="Sync frames", progress=10)
    )

    assert tracker.progress == 50


def test_json_error_is_kept_and_not_completed() -> None:
    tracker = FrameForgeProgress()

    message = tracker.feed(_event(event="error", message="Encode not found"))

    assert message == "Encode not found"
    assert tracker.error == "Encode not found"
    assert not tracker.completed


def test_json_blank_step_message_is_not_shown() -> None:
    tracker = FrameForgeProgress()

    assert (
        tracker.feed(_event(event="step", step="folders", message="\n", progress=45))
        is None
    )
    assert tracker.progress == 45


def test_warning_is_prefixed() -> None:
    tracker = FrameForgeProgress()

    assert (
        tracker.feed(_event(event="log", level="warning", message="Sync drift"))
        == "WARNING: Sync drift"
    )


def test_text_output_from_frameforge_1x_still_tracks_milestones() -> None:
    tracker = FrameForgeProgress()
    lines = [
        "Source index completed\n",
        "Encode index completed\n",
        "No de-interlacing detected\n",
        "Generating 6 'B' frames for comparison images (Trimmed Range: 1 - 9)\n",
        "Finished generating 6 'B' frames\n",
        "Writing file: 01a_source__100.png, frame: 100\n",
        "\n",
        "Output: C:\\out\\img_comparison\n",
    ]

    for line in lines[:5]:
        tracker.feed(line)
    assert tracker.progress == 60

    for line in lines[5:]:
        tracker.feed(line)
    assert tracker.completed
    assert tracker.progress == 100
    assert tracker.output == "C:\\out\\img_comparison"


def test_non_event_lines_fall_back_to_text() -> None:
    tracker = FrameForgeProgress()

    assert tracker.feed("{not json\n") == "{not json"
    assert tracker.feed('{"no_event": 1}\n') == '{"no_event": 1}'
    assert tracker.progress == 0


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("FrameForge v2.0.0", (2, 0, 0)),
        ("FrameForge v1.4.0\n", (1, 4, 0)),
        ("FrameForge v2.1", (2, 1, 0)),
        ("usage: FrameForge [-h]", None),
    ],
)
def test_parse_version(text: str, expected: tuple[int, int, int] | None) -> None:
    assert parse_version(text) == expected


@pytest.mark.parametrize(
    ("output", "expected"),
    [("FrameForge v2.0.0\n", True), ("FrameForge v1.4.0\n", False)],
)
def test_supports_json_progress_probes_version(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, output: str, expected: bool
) -> None:
    exe = tmp_path / f"FrameForge-{expected}.exe"
    exe.write_bytes(b"exe")
    calls: list[list[str]] = []

    def fake_run(args, **_kwargs):
        calls.append(args)
        return SimpleNamespace(stdout=output, stderr="")

    progress_module._probe_version.cache_clear()
    monkeypatch.setattr(progress_module.subprocess, "run", fake_run)

    assert supports_json_progress(exe) is expected
    assert supports_json_progress(exe) is expected
    assert calls == [[str(exe), "--version"]]


def test_supports_json_progress_is_false_when_binary_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    exe = tmp_path / "Broken.exe"
    exe.write_bytes(b"exe")

    def fake_run(args, **_kwargs):
        raise subprocess.TimeoutExpired(args, 60)

    progress_module._probe_version.cache_clear()
    monkeypatch.setattr(progress_module.subprocess, "run", fake_run)

    assert supports_json_progress(exe) is False
    assert supports_json_progress(tmp_path / "missing.exe") is False


@pytest.mark.parametrize(
    ("output", "json_progress", "ffmpeg"),
    [
        ("FrameForge v3.0.0\n", True, True),
        ("FrameForge v2.0.1\n", True, False),
        ("FrameForge v1.4.0\n", False, False),
    ],
)
def test_uses_ffmpeg_from_version_3(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    output: str,
    json_progress: bool,
    ffmpeg: bool,
) -> None:
    exe = tmp_path / "frameforge.exe"
    exe.write_bytes(output.encode())

    def fake_run(args, **_kwargs):
        return SimpleNamespace(stdout=output, stderr="")

    progress_module._probe_version.cache_clear()
    monkeypatch.setattr(progress_module.subprocess, "run", fake_run)

    assert supports_json_progress(exe) is json_progress
    assert progress_module.uses_ffmpeg(exe) is ffmpeg
