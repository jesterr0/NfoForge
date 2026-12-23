"""One frame of a video, small, to see at a glance what the video is. A look
for the person uploading; a release's screenshots are made elsewhere."""

from __future__ import annotations

from pathlib import Path
import subprocess

from nfoforge.backend.media_info_reader import MEDIA_INFO, MediaInfoError
from nfoforge.backend.utils.images import get_ffmpeg_tone_map_str
from nfoforge.backend.utils.subprocess_flags import get_subprocess_creation_flags

WIDTH = 960
_TIMEOUT = 90
"""Seconds. A 4K source on a network share needs a while."""


class VideoFrameError(Exception):
    pass


def draw_frame(ffmpeg: Path | None, file: Path, at: float, length: float = 0) -> bytes:
    """The picture (JPEG) `at` of the way (0 to 1) through the file, or through
    its first `length` seconds: the same moment in two files of one video."""
    if not ffmpeg or not ffmpeg.is_file():
        raise VideoFrameError("FFmpeg is not set up: see Settings, Tools")
    if not file.is_file():
        raise VideoFrameError(f"{file.name} is not where it was")
    known, hdr = _read(file)
    seconds = max(0.0, min(length or known, known or length) * at)
    filters = f"scale={WIDTH}:-2" + (get_ffmpeg_tone_map_str() if hdr else "")
    command = [
        str(ffmpeg), "-hide_banner", "-loglevel", "error", "-nostdin",
        "-ss", f"{seconds:.3f}", "-i", str(file), "-map", "0:v:0", "-an", "-sn",
        "-vf", filters, "-frames:v", "1",
        "-f", "image2pipe", "-c:v", "mjpeg", "-pix_fmt", "yuvj420p", "-q:v", "4", "-",
    ]  # fmt: skip
    try:
        done = subprocess.run(  # noqa: S603 - list argv, no shell; the configured ffmpeg
            command,
            capture_output=True,
            timeout=_TIMEOUT,
            creationflags=get_subprocess_creation_flags(),
        )
    except subprocess.TimeoutExpired:
        raise VideoFrameError("Reading the video took too long") from None
    except OSError as error:
        raise VideoFrameError(f"FFmpeg cannot be started: {error}") from error
    if done.returncode or not done.stdout:
        said = done.stderr.decode(errors="replace").strip().splitlines()
        raise VideoFrameError(
            f"FFmpeg could not read {file.name}: {said[-1] if said else 'no picture'}"
        )
    return done.stdout


def _read(file: Path) -> tuple[float, bool]:
    """The video's length in seconds, 0 when unknown, and whether it is HDR."""
    try:
        parsed = MEDIA_INFO.read(file).parsed()
    except (OSError, RuntimeError, MediaInfoError) as error:
        raise VideoFrameError(f"{file.name} cannot be read: {error}") from error
    if not parsed.video_tracks:
        raise VideoFrameError(f"There is no video in {file.name}")
    video = parsed.video_tracks[0]
    length = video.duration or next(
        (track.duration for track in parsed.general_tracks if track.duration), 0
    )
    return float(length) / 1000, bool(video.other_hdr_format)
