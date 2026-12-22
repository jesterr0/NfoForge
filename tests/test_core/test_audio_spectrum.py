"""The picture of what frequencies an audio track holds."""

from __future__ import annotations

from pathlib import Path
import shutil
import subprocess
from types import SimpleNamespace
from typing import Any

import pytest

from nfoforge.core import audio_spectrum
from nfoforge.core.audio_spectrum import (
    AudioSpectrumError,
    audio_tracks,
    draw_spectrum,
)
from tests.conftest import write_sample_media

PNG = b"\x89PNG\r\n\x1a\n"


@pytest.fixture
def ffmpeg(tmp_path: Path) -> Path:
    program = tmp_path / "ffmpeg.exe"
    program.touch()
    return program


def _ffmpeg_says(monkeypatch: pytest.MonkeyPatch, **result: Any) -> list[list[str]]:
    asked: list[list[str]] = []

    def run(command: list[str], **_kwargs: Any) -> Any:
        asked.append(command)
        return SimpleNamespace(
            **{"returncode": 0, "stdout": b"", "stderr": b""} | result
        )

    monkeypatch.setattr(audio_spectrum.subprocess, "run", run)
    return asked


def test_the_tracks_are_named(tmp_path: Path) -> None:
    assert audio_tracks(write_sample_media(tmp_path / "a.mkv")) == [
        "1. PCM, 2 channels"
    ]


def test_five_minutes_from_the_middle_are_read(
    tmp_path: Path, ffmpeg: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    media = write_sample_media(tmp_path / "a.mkv")
    asked = _ffmpeg_says(monkeypatch, stdout=PNG)
    monkeypatch.setattr(audio_spectrum, "_length", lambda _file: 7200.0)

    assert draw_spectrum(ffmpeg, media, 2) == PNG
    command = asked[0]
    assert command[command.index("-ss") + 1] == "3450.000"
    assert command[command.index("-t") + 1] == "300"
    assert any(part.startswith("[0:a:2]") for part in command)


def test_what_went_wrong_is_said(
    tmp_path: Path, ffmpeg: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    media = write_sample_media(tmp_path / "a.mkv")
    with pytest.raises(AudioSpectrumError, match="not set up"):
        draw_spectrum(None, media, 0)
    with pytest.raises(AudioSpectrumError, match="not there"):
        draw_spectrum(ffmpeg, tmp_path / "gone.mkv", 0)
    _ffmpeg_says(monkeypatch, returncode=1, stderr=b"first\nno such stream\n")
    with pytest.raises(AudioSpectrumError, match="no such stream"):
        draw_spectrum(ffmpeg, media, 5)

    def late(*_a: Any, **_k: Any) -> None:
        raise subprocess.TimeoutExpired("ffmpeg", 1)

    monkeypatch.setattr(audio_spectrum.subprocess, "run", late)
    with pytest.raises(AudioSpectrumError, match="too long"):
        draw_spectrum(ffmpeg, media, 0)


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs FFmpeg")
def test_ffmpeg_draws_it(tmp_path: Path) -> None:
    media = write_sample_media(tmp_path / "a.mkv")
    program = Path(str(shutil.which("ffmpeg")))
    assert draw_spectrum(program, media, 0).startswith(PNG)
