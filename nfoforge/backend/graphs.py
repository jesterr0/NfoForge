"""Pictures of a release's audio and HDR for its NFO, each a token's value:
what frequencies the first audio track holds, and how bright Dolby Vision and
HDR10+ say each frame is. Made only for a template that has the token."""

from __future__ import annotations

from collections.abc import Callable, Collection, Mapping, Sequence
from enum import StrEnum
from pathlib import Path
import re
import subprocess
import tempfile
from typing import Any, BinaryIO, cast

from nfoforge.backend.utils import cancellation
from nfoforge.backend.utils.subprocess_flags import get_subprocess_creation_flags
from nfoforge.core.audio_spectrum import AudioSpectrumError, draw_spectrum
from nfoforge.logger.nfo_forge_logger import LOG

GRAPHS_DIR_NAME = "graphs"
"""In the release's working folder."""
_CHUNK = 1024 * 1024
_PLOT_TIMEOUT = 300


class Graph(StrEnum):
    """By the name of its token."""

    AUDIO = "audio_spectrum"
    DOLBY_VISION = "dv_graph"
    HDR10_PLUS = "hdr10plus_graph"

    @property
    def label(self) -> str:
        return {
            Graph.AUDIO: "Audio spectrum",
            Graph.DOLBY_VISION: "Dolby Vision graph",
            Graph.HDR10_PLUS: "HDR10+ graph",
        }[self]


def graphs_in(template: str | None) -> set[Graph]:
    """Those a template asks for."""
    return {graph for graph in Graph if re.search(rf"\b{graph}\b", template or "")}


def has(graph: Graph, media_info: Any) -> bool:
    """Whether the file holds what the graph shows."""
    if graph is Graph.AUDIO:
        return bool(media_info and media_info.audio_tracks)
    if not media_info or not media_info.video_tracks:
        return False
    hdr = " ".join(media_info.video_tracks[0].other_hdr_format or ())
    marks = ("Dolby Vision",) if graph is Graph.DOLBY_VISION else ("HDR10+", "2094")
    return any(mark in hdr for mark in marks)


def make_graphs(
    wanted: Collection[Graph],
    media: Path,
    media_info: Any,
    folder: Path,
    tools: Any,
    progress: Callable[[str, float], None],
) -> tuple[dict[Graph, Path], dict[Graph, str]]:
    """The pictures, and why any the file has something for could not be made.
    One made before is used again, and so is what was wrong with the file.
    `tools` has the programs' paths (`DependencySettings`)."""
    stat = media.stat()
    # not by its name, which a rename changes
    key = f"{stat.st_size:x}-{stat.st_mtime_ns:x}"
    folder.mkdir(parents=True, exist_ok=True)
    made: dict[Graph, Path] = {}
    problems: dict[Graph, str] = {}
    hdr: dict[Graph, Path] = {}
    for graph in sorted(wanted):
        picture = folder / f"{graph}-{key}.png"
        refused = picture.with_suffix(".txt")
        if picture.is_file():
            made[graph] = picture
        elif not has(graph, media_info):
            continue
        elif refused.is_file():
            problems[graph] = refused.read_text(encoding="utf-8")
        elif graph is Graph.AUDIO:
            progress("Reading the audio for its spectrum", 0)
            try:
                picture.write_bytes(draw_spectrum(tools.ffmpeg, media, 0))
                made[graph] = picture
            except AudioSpectrumError as error:
                problems[graph] = str(error)
        elif (codec := media_info.video_tracks[0].format) != "HEVC":
            problems[graph] = f"it can only be read from HEVC video, not {codec}"
        else:
            hdr[graph] = picture
    for graph in tuple(hdr):
        name = _TOOLS[graph]
        for program, path in (("FFmpeg", tools.ffmpeg), (name, getattr(tools, name))):
            if not path or not Path(path).is_file():
                problems[graph] = f"{program} is not set up: see Settings, Tools"
                hdr.pop(graph, None)
    if hdr:
        with tempfile.TemporaryDirectory(dir=folder) as work:
            failed = _hdr_graphs(hdr, media, Path(work), tools, progress)
        for graph, picture in hdr.items():
            if graph in failed:
                problems[graph] = failed[graph]
                picture.with_suffix(".txt").write_text(failed[graph], encoding="utf-8")
            else:
                made[graph] = picture
    return made, problems


_TOOLS = {Graph.DOLBY_VISION: "dovi_tool", Graph.HDR10_PLUS: "hdr10plus_tool"}


def _hdr_graphs(
    pictures: Mapping[Graph, Path],
    media: Path,
    work: Path,
    tools: Any,
    progress: Callable[[str, float], None],
) -> dict[Graph, str]:
    """Write the pictures; returns why any could not be."""
    programs = {graph: str(getattr(tools, _TOOLS[graph])) for graph in pictures}
    data = {graph: work / f"{graph}.data" for graph in pictures}
    verb = {Graph.DOLBY_VISION: "extract-rpu", Graph.HDR10_PLUS: "extract"}
    failed = _read_once(
        [
            str(tools.ffmpeg), "-hide_banner", "-loglevel", "error", "-nostdin",
            "-i", str(media), "-map", "0:v:0", "-c", "copy",
            "-bsf:v", "hevc_mp4toannexb", "-f", "hevc", "-",
        ],
        {
            graph: [programs[graph], verb[graph], "-", "-o", str(data[graph])]
            for graph in pictures
        },
        media.stat().st_size,
        lambda percent: progress("Reading the video for its HDR graph", percent),
    )  # fmt: skip
    for graph, picture in pictures.items():
        if graph in failed:
            continue
        title = (
            f"{'Dolby Vision' if graph is Graph.DOLBY_VISION else 'HDR10+'} brightness"
        )
        drawn = work / f"{graph}.png"
        try:
            done = cancellation.run(
                [
                    programs[graph],
                    "plot",
                    str(data[graph]),
                    "-t",
                    title,
                    "-o",
                    str(drawn),
                ],
                capture_output=True,
                stdin=subprocess.DEVNULL,
                timeout=_PLOT_TIMEOUT,
                creationflags=get_subprocess_creation_flags(),
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            failed[graph] = f"{_TOOLS[graph]} could not draw it: {error}"
            continue
        if done.returncode or not drawn.is_file():
            failed[graph] = f"{_TOOLS[graph]} could not draw it: {_last(done.stderr)}"
        else:
            drawn.replace(picture)
    return failed


def _read_once(
    source: Sequence[str],
    takers: Mapping[Graph, Sequence[str]],
    size: int,
    progress: Callable[[float], None],
) -> dict[Graph, str]:
    """Send what `source` writes to every taker, so a large file is read once
    for all of them. Returns what went wrong for whom."""
    flags = get_subprocess_creation_flags()
    running: dict[Graph, subprocess.Popen[bytes]] = {}
    logs: dict[Graph, BinaryIO] = {}
    failed: dict[Graph, str] = {}
    reader: subprocess.Popen[bytes] | None = None
    reader_log = cast(BinaryIO, tempfile.TemporaryFile())
    try:
        for graph, command in takers.items():
            logs[graph] = cast(BinaryIO, tempfile.TemporaryFile())
            running[graph] = subprocess.Popen(  # noqa: S603 - list argv, no shell
                command,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=logs[graph],
                creationflags=flags,
            )
            cancellation.track(running[graph])
        reader = subprocess.Popen(  # noqa: S603 - list argv, no shell
            source,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=reader_log,
            creationflags=flags,
        )
        cancellation.track(reader)
        listening = set(running)
        done, shown = 0, -1
        while listening and reader.stdout and (chunk := reader.stdout.read(_CHUNK)):
            for graph in tuple(listening):
                pipe = running[graph].stdin
                try:
                    if pipe:
                        pipe.write(chunk)
                except OSError:  # it gave up; its own words say why
                    listening.discard(graph)
            done += len(chunk)
            if (percent := min(99, done * 100 // max(size, 1))) != shown:
                shown = percent
                progress(percent)
        cut_short = listening and reader.wait()
        for graph, taker in running.items():
            if cut_short and graph in listening:
                failed[graph] = f"FFmpeg could not read the video: {_said(reader_log)}"
                taker.kill()
            _close(taker)
            if taker.wait(_PLOT_TIMEOUT) and graph not in failed:
                failed[graph] = f"{_TOOLS[graph]} says: {_said(logs[graph])}"
    except (OSError, subprocess.TimeoutExpired) as error:
        LOG.debug(LOG.LOG_SOURCE.BE, f"HDR graph: {error}")
        failed |= {graph: f"it could not be read: {error}" for graph in takers}
    finally:
        for process in (*running.values(), reader):
            if process is not None and process.poll() is None:
                process.kill()
                process.wait()
            if process is not None and process.stdout:
                process.stdout.close()
            if process is not None:
                _close(process)
        for log in (*logs.values(), reader_log):
            log.close()
    cancellation.raise_if_cancelled()
    return failed


def _close(process: subprocess.Popen[bytes]) -> None:
    try:
        if process.stdin:
            process.stdin.close()
    except OSError:
        pass  # it ended before it took everything


def _said(log: BinaryIO) -> str:
    log.seek(0)
    return _last(log.read())


def _last(said: bytes) -> str:
    lines = said.decode(errors="replace").strip().splitlines()
    return lines[-1].removeprefix("Error: ") if lines else "nothing about why"
