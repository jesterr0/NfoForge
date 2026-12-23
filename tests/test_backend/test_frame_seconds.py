"""Where screenshots are taken, and noticing a frame FFmpeg did not write."""

from pathlib import Path
import subprocess
from types import SimpleNamespace
from typing import Any

import pytest

from nfoforge.backend.images import (
    BasicImageGeneration,
    frame_seconds,
    random_frame_shift,
)


class SignalSpy:
    def __init__(self) -> None:
        self.messages: list[tuple[str, float]] = []

    def emit(self, message: str, progress: float) -> None:
        self.messages.append((message, progress))


@pytest.mark.parametrize("fraction", [0.0, 0.5, 1.0])
@pytest.mark.parametrize(
    ("duration", "total"),
    [(3.0, 4), (1.0, 12), (7200.0, 6), (60.0, 1), (0.04, 3)],
)
def test_every_frame_is_inside_the_window(
    duration: float, total: int, fraction: float
) -> None:
    start = 12.5
    shift = random_frame_shift(
        duration=duration, frame_rate=24.0, total_images=total, fraction=fraction
    )
    seconds = frame_seconds(
        start=start, duration=duration, frame_rate=24.0, total_images=total, shift=shift
    )
    last = start + max(0.0, duration - 1 / 24)
    assert len(seconds) == total
    assert all(start <= second <= last + 1e-9 for second in seconds)
    assert seconds == sorted(seconds)


def test_a_short_clip_is_not_shifted_past_its_end() -> None:
    """A 3 second clip used to get up to 10 seconds added to every frame."""
    shift = random_frame_shift(
        duration=3.0, frame_rate=24.0, total_images=4, fraction=1.0
    )
    assert shift < 3.0 / 3  # under half the gap between frames
    seconds = frame_seconds(
        start=0.0, duration=3.0, frame_rate=24.0, total_images=4, shift=shift
    )
    assert max(seconds) < 3.0


def test_a_long_release_keeps_its_ten_second_jitter() -> None:
    shift = random_frame_shift(
        duration=7200.0, frame_rate=24.0, total_images=6, fraction=1.0
    )
    assert shift == pytest.approx(10.0)
    seconds = frame_seconds(
        start=0.0, duration=7200.0, frame_rate=24.0, total_images=6, shift=shift
    )
    assert seconds[0] == pytest.approx(10.0)
    assert seconds[-1] == pytest.approx(7200.0 - 1 / 24)


def test_a_comparison_shares_one_shift() -> None:
    """The source and encode take the same frames when they are as long."""
    kwargs = {
        "start": 30.0,
        "duration": 5000.0,
        "frame_rate": 23.976,
        "total_images": 8,
    }
    assert frame_seconds(**kwargs, shift=4.2) == frame_seconds(**kwargs, shift=4.2)


def test_a_frame_ffmpeg_did_not_write_is_a_failure(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Seeking past the end, FFmpeg exits 0 and writes nothing."""
    written: list[str] = []

    def fake_run(command: list[str], **_kwargs: Any) -> SimpleNamespace:
        output = command[command.index("-y") + 1]
        if len(written) == 0:  # only the first frame is really there
            Path(output).write_bytes(b"png")
        written.append(output)
        return SimpleNamespace(returncode=0, stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    mediainfo = SimpleNamespace(video_tracks=[SimpleNamespace(other_hdr_format=None)])
    signal = SignalSpy()
    code = BasicImageGeneration().extract_frames(
        [(tmp_path / "a.mkv", 1.0), (tmp_path / "a.mkv", 99.0)],
        tmp_path,
        mediainfo,  # type: ignore[arg-type]
        tmp_path / "ffmpeg",
        signal,  # type: ignore[arg-type]
    )
    assert code == 1
    assert len(written) == 2
    assert [message for message, _ in signal.messages] == ["Extracted frame 1/2"]
