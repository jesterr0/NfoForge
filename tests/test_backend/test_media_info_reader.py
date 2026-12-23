"""MediaInfo read once, and found again after a file was moved."""

from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import shutil
from typing import Any
import wave

from pymediainfo import MediaInfo
import pytest

from nfoforge.backend.media_info_reader import MediaInfoReader


@pytest.fixture
def opened(monkeypatch: pytest.MonkeyPatch) -> list[Path]:
    """Every file MediaInfo opened, once for each time."""
    files: list[Path] = []
    real = MediaInfo.parse

    def parse(path: Path, *args: Any, **kwargs: Any) -> Any:
        files.append(Path(path))
        return real(path, *args, **kwargs)

    monkeypatch.setattr(MediaInfo, "parse", parse)
    return files


def _media(path: Path, seconds: int = 1) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as sound:
        sound.setnchannels(2)
        sound.setsampwidth(2)
        sound.setframerate(8000)
        sound.writeframes(bytes(32000 * seconds))
    return path


def test_it_says_what_mediainfo_says(tmp_path: Path) -> None:
    media = _media(tmp_path / "one.wav")
    dump = MediaInfoReader().read(media)
    fresh = MediaInfo.parse(media, legacy_stream_display=True)
    assert isinstance(fresh, MediaInfo)
    assert dump.parsed().to_data() == fresh.to_data()
    assert dump.text == MediaInfo.parse(
        media, full=False, output="", legacy_stream_display=True
    )


def test_a_file_is_opened_again_only_when_it_changed(
    tmp_path: Path, opened: list[Path]
) -> None:
    reader = MediaInfoReader()
    media = _media(tmp_path / "one.wav")
    first = reader.read(media)
    count = len(opened)
    assert reader.read(media) == first
    assert reader.read(media).parsed() is not reader.read(media).parsed()
    assert len(opened) == count

    _media(media, seconds=2)
    assert reader.read(media) != first
    assert len(opened) > count


@pytest.mark.parametrize("folder", ["plain", "R&D (it's) $1"])
def test_a_moved_file_is_not_opened_again(
    tmp_path: Path, opened: list[Path], folder: str
) -> None:
    reader = MediaInfoReader()
    media = _media(tmp_path / "before" / "one.wav")
    reader.read(media)
    moved = tmp_path / folder / "one.wav"
    moved.parent.mkdir()
    shutil.move(media, moved)

    count = len(opened)
    dump = reader.read(moved)
    assert len(opened) == count
    general = dump.parsed().general_tracks[0]
    fresh: Any = MediaInfo.parse(moved, legacy_stream_display=True)
    assert general.complete_name == str(moved)
    assert general.folder_name == fresh.general_tracks[0].folder_name
    assert dump.text == MediaInfo.parse(
        moved, full=False, output="", legacy_stream_display=True
    )


def test_another_file_of_that_name_is_opened(
    tmp_path: Path, opened: list[Path]
) -> None:
    reader = MediaInfoReader()
    reader.read(_media(tmp_path / "a" / "one.wav"))
    other = _media(tmp_path / "b" / "one.wav")
    os.utime(other, (1, 1))
    count = len(opened)
    reader.read(other)
    assert len(opened) > count


def test_several_are_read_and_a_bad_one_has_its_error(tmp_path: Path) -> None:
    files = [_media(tmp_path / f"{name}.wav") for name in "abcdef"]
    gone = tmp_path / "gone.wav"
    told: list[tuple[int, int]] = []
    found = MediaInfoReader().read_all(
        [files[0], gone, *files], lambda done, total: told.append((done, total))
    )
    assert list(found) == [files[0], gone, *files[1:]]
    assert isinstance(found[gone], FileNotFoundError)
    assert told == [(n, 7) for n in range(1, 8)]


def test_only_so_many_are_kept(tmp_path: Path, opened: list[Path]) -> None:
    reader = MediaInfoReader(max_entries=1)
    first, second = _media(tmp_path / "a.wav"), _media(tmp_path / "b.wav")
    reader.read(first)
    reader.read(second)
    count = len(opened)
    reader.read(first)
    assert len(opened) > count


def test_reads_at_the_same_time_do_not_mix(tmp_path: Path) -> None:
    files = [_media(tmp_path / f"{number}.wav") for number in range(8)]
    # what each says when nothing else is read
    alone = {file: MediaInfoReader().read(file) for file in files}
    # a reader of its own each time, so every one opens the file
    with ThreadPoolExecutor(8) as pool:
        for file, dump in zip(
            files * 10,
            pool.map(lambda file: MediaInfoReader().read(file), files * 10),
            strict=True,
        ):
            assert dump == alone[file]
