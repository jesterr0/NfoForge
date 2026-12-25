"""The encoder's closing statistics of a release's video, for the `encode_logs` token.

x264 and x265 end with a block of statistics ("frame I: ..." to "encoded N
frames ..."), which is what an NFO quotes. It is read from a log (StaxRip's,
VideoForge's, FFmpeg's or the encoder's own output) or from the job record
VideoForge writes (its docs/job-record.md, schema v1). A record also says which
file it is about, so the one of a release can be found without being asked for;
a log does not, and is only read when it is pointed at.
"""

from collections.abc import Iterable, Iterator
from datetime import datetime
import json
import os
from pathlib import Path, PureWindowsPath
import re
import sys
from typing import Any

RECORD_SUFFIX = ".videoforge.json"
_RECORDS = f"*{RECORD_SUFFIX}"
_VIDEO_SUFFIXES = frozenset({".mkv", ".mp4", ".264", ".h264", ".265", ".hevc"})
_MAX_SIZE = 64 * 1024 * 1024  # a log with every tool's output is a few MB
_CLOCK_SLACK = 2.0  # seconds: records and some file systems keep no fractions

_ENCODER_LINE = re.compile(r"x26[45] \[info\]: .*|\[libx26[45] @ [^\]]+\] .*", re.I)
_START = re.compile(r"(?:\[info\]:|\[libx26[45] @ [^\]]+\]) frame I:", re.I)
_END = re.compile(r"\bencoded \d+ frames\b.*")
# FFmpeg's x264 stops at its bitrate
_FFMPEG_END = re.compile(r"\[libx264 @ [^\]]+\] kb/s:", re.I)
# StaxRip's heading over the pass that makes the video
_LAST_PASS = re.compile(r"^-+ .*\bsecond pass\b.* ?-+$", re.I)


class EncodeLogError(Exception):
    """A file that has no encoder statistics to give."""


def parse_encode_log(text: str) -> str | None:
    """The statistics of the last pass in a log. None without a whole block: the
    first pass of an encode whose last one was cut short is not the video's."""
    block: list[str] | None = None
    whole = False
    for line in text.splitlines():
        if _LAST_PASS.match(line.strip()):
            block, whole = None, False
        elif _START.search(line) and (found := _ENCODER_LINE.search(line)):
            block, whole = [found.group().rstrip()], False
        elif block is None or whole:
            continue
        elif end := _END.search(line):
            block.append(end.group().rstrip())
            whole = True
        elif found := _ENCODER_LINE.search(line):
            block.append(found.group().rstrip())
            whole = _FFMPEG_END.search(line) is not None
    return "\n".join(block) if block and whole else None


def read_encode_log(path: Path) -> str:
    """The statistics in a log or a job record, or those of a video that has one."""
    try:
        if path.suffix.lower() in _VIDEO_SUFFIXES and path.is_file():
            if found := find_encode_log([path]):
                return found[0]
            raise EncodeLogError(
                f"No VideoForge record was found for {path.name}. Choose its log instead"
            )
        if path.stat().st_size > _MAX_SIZE:
            raise EncodeLogError(f"{path.name} is too large to be a log")
        data = path.read_bytes()
    except OSError as error:
        raise EncodeLogError(
            f"Could not read {path}: {error.strerror or error}"
        ) from error
    wide = data.startswith((b"\xff\xfe", b"\xfe\xff"))
    text = data.decode("utf-16" if wide else "utf-8-sig", errors="replace")
    if path.name.lower().endswith(RECORD_SUFFIX):
        log = _summary(_document(text))
    else:
        log = parse_encode_log(text)
    if not log:
        raise EncodeLogError(
            f"{path.name} has no x264 or x265 statistics (the lines from "
            '"frame I:" to "encoded ... frames")'
        )
    return log


def find_encode_log(
    files: Iterable[Path], source: Path | None = None
) -> tuple[str, Path] | None:
    """The statistics of the first file VideoForge has a job record of, and that
    record. `source` is what it was encoded from, when that is known: the record
    is in a work folder beside it.

    Only a certain match counts: the record's output has the file's size to the
    byte, and its name or its time (a renamed file keeps that), and no other
    record says otherwise."""
    for file in files:
        try:
            found = _find(file, source)
        except OSError:
            continue
        if found:
            return found
    return None


def _find(file: Path, source: Path | None) -> tuple[str, Path] | None:
    if not file.is_file():
        return None
    st = file.stat()
    logs: dict[str, Path] = {}
    seen: set[str] = set()
    for path in _candidates(file, st, source):
        key = os.path.normcase(path)
        if key in seen:
            continue
        seen.add(key)
        try:
            record = _document(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError):
            continue
        if _is_output(record, file, st) and (log := _summary(record)):
            logs.setdefault(log, path)
    return next(iter(logs.items())) if len(logs) == 1 else None


def _candidates(file: Path, st: os.stat_result, source: Path | None) -> Iterator[Path]:
    """Work folders are beside the source, which the output is saved with, in a
    folder beside, or anywhere: then VideoForge's own list of runs has it, on the
    computer it runs on."""
    folders = {file.parent: None, file.parent.parent: None}
    if source is not None:
        folders[source.parent] = None
    yield from file.parent.glob(_RECORDS)
    for folder in folders:
        yield from folder.glob(f"*_tmp/{_RECORDS}")
        yield from folder.glob(f"*_tmp/*/{_RECORDS}")
    if (data := videoforge_data_dir()) is not None:
        yield from (data / "records").glob(_RECORDS)
        yield from _told(data / "logs", file, st)


def videoforge_data_dir() -> Path | None:
    """Where VideoForge keeps its data on this computer, when it does."""
    if given := os.environ.get("VIDEOFORGE_DATA_DIR", "").strip():
        return Path(given)
    if sys.platform == "win32":
        base = os.environ.get("APPDATA")
    else:
        base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local/share")
    folder = Path(base) / "VideoForge" if base else None
    return folder if folder is not None and folder.is_dir() else None


def _told(logs: Path, file: Path, st: os.stat_result) -> Iterator[Path]:
    """The records of the finished runs in VideoForge's queue-wide events that
    could be about the file. Each file is read at once: it cannot be rolled over
    on Windows while it is open."""
    for path in sorted(logs.glob("events.jsonl*")):
        try:
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for line in text.splitlines():
            if '"run.finished"' not in line:
                continue
            event = _document(line)
            record, output = event.get("record"), event.get("output")
            if not isinstance(record, str) or not isinstance(output, str):
                continue
            same_name = PureWindowsPath(output).name == file.name
            if same_name or event.get("output_size") == st.st_size:
                yield Path(record)


def _document(text: str) -> dict[str, Any]:
    try:
        document = json.loads(text)
    except ValueError:
        return {}
    return document if isinstance(document, dict) else {}


def _part(document: dict[str, Any], key: str) -> dict[str, Any]:
    part = document.get(key)
    return part if isinstance(part, dict) else {}


def _is_output(record: dict[str, Any], file: Path, st: os.stat_result) -> bool:
    output = _part(record, "output")
    if record.get("v") != 1 or not st.st_size or output.get("size") != st.st_size:
        return False
    if output.get("name") == file.name:
        return True
    try:
        modified = datetime.fromisoformat(output["modified"]).timestamp()
    except (KeyError, TypeError, ValueError):
        return False
    return abs(st.st_mtime - modified) <= _CLOCK_SLACK


def _summary(record: dict[str, Any]) -> str | None:
    """What the job's encoder said, or that of the job whose video it reused."""
    video = _part(record, "video")
    lines = video.get("encoder_summary") or _part(video, "original").get(
        "encoder_summary"
    )
    if record.get("v") != 1 or not isinstance(lines, list) or not lines:
        return None
    return "\n".join(str(line) for line in lines)
