"""A picture of what frequencies an audio track holds, to see whether a
lossless track was made from a lossy one: that usually ends in a hard edge
below the top. A look for the person uploading; nothing is decided by it."""

from __future__ import annotations

from pathlib import Path
import subprocess

from pymediainfo import MediaInfo

from nfoforge.backend.media_info_reader import MEDIA_INFO, MediaInfoError
from nfoforge.backend.utils.subprocess_flags import get_subprocess_creation_flags

SECONDS = 300
"""How much is read, from the middle: enough to see it, also over a network."""
_TIMEOUT = 300


class AudioSpectrumError(Exception):
    pass


def audio_tracks(file: Path) -> list[str]:
    """What each audio track of the file is, in its order."""
    parsed = _media_info(file)
    labels = []
    for number, track in enumerate(parsed.audio_tracks, 1):
        language = (track.other_language or [""])[0]
        # a track with a core lists both: "8 channels / 6 channels"
        channels = (track.other_channel_s or [""])[0].split(" / ")[0]
        parts = (language, track.commercial_name or track.format, channels, track.title)
        labels.append(f"{number}. " + ", ".join(str(part) for part in parts if part))
    return labels


def _media_info(file: Path) -> MediaInfo:
    try:
        return MEDIA_INFO.read(file).parsed()
    except (OSError, RuntimeError, MediaInfoError) as error:
        raise AudioSpectrumError(f"{file.name} cannot be read: {error}") from error


def _length(file: Path) -> float:
    for track in _media_info(file).general_tracks:
        if track.duration:
            return float(track.duration) / 1000
    return 0.0


def draw_spectrum(ffmpeg: Path | None, file: Path, track: int) -> bytes:
    """The picture (PNG) of the file's audio track `track`, counted from 0."""
    if not ffmpeg or not ffmpeg.is_file():
        raise AudioSpectrumError("FFmpeg is not set up: see Settings, Tools")
    if not file.is_file():
        raise AudioSpectrumError(f"{file} is not there any more")
    start = max(0.0, (_length(file) - SECONDS) / 2)
    command = [
        str(ffmpeg), "-hide_banner", "-loglevel", "error", "-nostdin",
        "-ss", f"{start:.3f}", "-t", str(SECONDS), "-i", str(file),
        "-filter_complex",
        f"[0:a:{track}]showspectrumpic=s=1200x512:legend=1[out]",
        "-map", "[out]", "-frames:v", "1", "-f", "image2pipe", "-c:v", "png", "-",
    ]  # fmt: skip
    try:
        done = subprocess.run(  # noqa: S603 - list argv, no shell; the configured ffmpeg
            command,
            capture_output=True,
            timeout=_TIMEOUT,
            creationflags=get_subprocess_creation_flags(),
        )
    except subprocess.TimeoutExpired:
        raise AudioSpectrumError("Reading the audio took too long") from None
    except OSError as error:
        raise AudioSpectrumError(f"FFmpeg cannot be started: {error}") from error
    if done.returncode or not done.stdout:
        said = done.stderr.decode(errors="replace").strip().splitlines()
        raise AudioSpectrumError(
            f"FFmpeg could not read the audio: {said[-1] if said else 'no picture'}"
        )
    return done.stdout
