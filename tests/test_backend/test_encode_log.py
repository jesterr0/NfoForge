"""The encoder's statistics, from a log or from VideoForge's job record."""

from datetime import datetime
import json
import os
from pathlib import Path
from typing import Any

import pytest

from nfoforge.backend.utils import encode_log
from nfoforge.backend.utils.encode_log import (
    EncodeLogError,
    find_encode_log,
    parse_encode_log,
    read_encode_log,
)

SUMMARY = ["x264 [info]: frame I:20 Avg QP:17.39", "encoded 120 frames, 48.00 fps"]

STAXRIP = """\
------------------------- Video encoding -------------------------
x265 [INFO]: frame I:     19, Avg QP:30.00  kb/s: 1.41
encoded 48 frames in 1.49s (30.10 fps), 1.34 kb/s, Avg QP:30.51
------------------- Video encoding second pass -------------------
x265 [INFO]: tools: rd=4 psy-rd=2.00
Output 48 frames in 15.49 seconds (3.10 fps)

x265 [INFO]: frame I:     19, Avg QP:23.50  kb/s: 33220.41
x265 [INFO]: Weighted P-Frames: Y:5.3% UV:5.3%

encoded 48 frames in 15.49s (3.10 fps), 16544.34 kb/s, Avg QP:25.51
------------------------- Muxing -------------------------
mkvmerge v97.0
"""


def write_record(
    folder: Path, output: Path, summary: list[str] | None, **video: Any
) -> Path:
    """A job record as VideoForge writes it beside a job's other files."""
    st = output.stat()
    record = {
        "v": 1,
        "run": {"status": "done"},
        "output": {
            "path": str(output),
            "name": output.name,
            "size": st.st_size,
            "modified": datetime.fromtimestamp(st.st_mtime).astimezone().isoformat(),
        },
        "video": {"encoded": True, "encoder_summary": summary, **video},
    }
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{output.name}.videoforge.json"
    path.write_text(json.dumps(record), encoding="utf-8")
    return path


def _film(folder: Path, name: str = "Film.mkv") -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    film = folder / name
    film.write_bytes(b"a film")
    os.utime(film, (1_790_000_000, 1_790_000_000))
    return film


def test_the_last_pass_is_read_from_a_staxrip_log() -> None:
    assert parse_encode_log(STAXRIP) == (
        "x265 [INFO]: frame I:     19, Avg QP:23.50  kb/s: 33220.41\n"
        "x265 [INFO]: Weighted P-Frames: Y:5.3% UV:5.3%\n"
        "encoded 48 frames in 15.49s (3.10 fps), 16544.34 kb/s, Avg QP:25.51"
    )
    # its second pass was cut short: the first one's say nothing of the video
    assert parse_encode_log(STAXRIP.split("x265 [INFO]: Weighted")[0]) is None
    assert parse_encode_log(STAXRIP.split("Output 48")[0]) is None


def test_other_logs_are_read_without_what_is_not_the_encoders() -> None:
    tagged = "[x264] x264 [info]: frame I:2 Avg QP:1\n[vspipe] Output 3 frames\n"
    tagged += "[x264] x264 [info]: kb/s:9.41\n[x264] encoded 3 frames, 1.0 fps\n"
    assert parse_encode_log(tagged) == (
        "x264 [info]: frame I:2 Avg QP:1\nx264 [info]: kb/s:9.41\n"
        "encoded 3 frames, 1.0 fps"
    )
    ffmpeg = "frame=  9 fps=0.0\r[libx264 @ 0a1] frame I:2 Avg QP:1\n"
    ffmpeg += "[libx264 @ 0a1] kb/s:9.41\n[aac @ 0b2] Qavg: 1.0\n"
    assert parse_encode_log(ffmpeg) == (
        "[libx264 @ 0a1] frame I:2 Avg QP:1\n[libx264 @ 0a1] kb/s:9.41"
    )
    assert (
        parse_encode_log("frame I: nothing of an encoder's\nencoded 3 frames") is None
    )
    assert parse_encode_log("") is None


def test_a_picked_file_is_read_by_what_it_is(tmp_path: Path) -> None:
    log = tmp_path / "x_staxrip.log"
    log.write_text(STAXRIP, encoding="utf-16")
    assert read_encode_log(log).startswith("x265 [INFO]: frame I:     19, Avg QP:23.5")

    film = _film(tmp_path)
    with pytest.raises(EncodeLogError, match="No VideoForge record"):
        read_encode_log(film)
    record = write_record(tmp_path / "Source.mkv_tmp" / "main", film, SUMMARY)
    assert read_encode_log(record) == read_encode_log(film) == "\n".join(SUMMARY)

    log.write_text("nothing here", encoding="utf-8")
    with pytest.raises(EncodeLogError, match="no x264 or x265 statistics"):
        read_encode_log(log)
    for missing in (tmp_path / "gone.log", tmp_path):
        with pytest.raises(EncodeLogError, match="Could not read"):
            read_encode_log(missing)


@pytest.mark.parametrize("where", ["beside", "folder beside", "source"])
def test_a_files_record_is_found_in_its_work_folder(tmp_path: Path, where: str) -> None:
    film = _film(tmp_path / "out")
    home = {"beside": tmp_path / "out", "folder beside": tmp_path}.get(
        where, tmp_path / "in"
    )
    record = write_record(home / "Source.mkv_tmp" / "main", film, SUMMARY)
    source = tmp_path / "in" / "Source.mkv" if where == "source" else None
    assert find_encode_log([film], source) == ("\n".join(SUMMARY), record)


def test_a_reused_video_has_the_log_of_the_encode_it_came_from(tmp_path: Path) -> None:
    film = _film(tmp_path)
    folder = tmp_path / "Source.mkv_tmp" / "main"
    write_record(folder, film, None, encoded=False, original=None)
    assert find_encode_log([film]) is None
    earlier = {"encoded": True, "encoder_summary": SUMMARY}
    write_record(folder, film, None, encoded=False, original=earlier)
    found = find_encode_log([film])
    assert found is not None and found[0] == "\n".join(SUMMARY)


def test_only_a_certain_match_counts(tmp_path: Path) -> None:
    film = _film(tmp_path)
    folder = tmp_path / "Source.mkv_tmp"
    write_record(folder / "main", film, SUMMARY)
    renamed = film.rename(tmp_path / "Film.2024.1080p-GRP.mkv")
    assert find_encode_log([renamed]) is not None  # its time stays
    os.utime(renamed, (1_790_009_000, 1_790_009_000))
    assert find_encode_log([renamed]) is None
    film = renamed.rename(tmp_path / "Film.mkv")
    assert find_encode_log([film]) is not None
    write_record(folder / "other", film, ["encoded 1 frames"])
    assert find_encode_log([film]) is None  # the records disagree
    film.write_bytes(b"another film")
    assert find_encode_log([film, tmp_path / "gone.mkv"]) is None


def test_videoforges_own_data_leads_to_a_record_anywhere(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    film = _film(tmp_path / "library" / "films")
    record = write_record(tmp_path / "far" / "away" / "main", film, SUMMARY)
    data = tmp_path / "VideoForge"
    (data / "logs").mkdir(parents=True)
    monkeypatch.setattr(encode_log, "videoforge_data_dir", lambda: data)
    assert find_encode_log([film]) is None

    event = {
        "event": "run.finished",
        "output": f"D:\\{film.name}",
        "record": str(record),
    }
    (data / "logs" / "events.jsonl.1").write_text(
        '{"run.finished" half\n' + json.dumps(event) + "\n", encoding="utf-8"
    )
    assert find_encode_log([film]) == ("\n".join(SUMMARY), record)

    record.unlink()  # the work folder is deleted, and its record kept
    assert find_encode_log([film]) is None
    kept = write_record(data / "records", film, SUMMARY)
    assert find_encode_log([film]) == ("\n".join(SUMMARY), kept)


def test_broken_records_are_passed_over(tmp_path: Path) -> None:
    film = _film(tmp_path)
    folder = tmp_path / "Source.mkv_tmp"
    folder.mkdir()
    for number, text in enumerate(("{", "[]", '{"v": 1, "output": []}', '{"v": 2}')):
        (folder / f"{number}.videoforge.json").write_text(text, encoding="utf-8")
    assert find_encode_log([film]) is None
    write_record(folder, film, SUMMARY)
    assert find_encode_log([film]) is not None
