"""MediaInfo read once, and found again after a file was moved."""

from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import shutil
from typing import Any
import wave

from pymediainfo import MediaInfo
import pytest

from nfoforge.backend.media_info_cache import MediaInfoCache
from nfoforge.backend.media_info_reader import MediaInfoReader, _library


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


def _started_again(tmp_path: Path, library: str = "", most: int = 100) -> Any:
    """A reader as after a restart: nothing in memory, the same folder."""
    return MediaInfoReader(
        cache=MediaInfoCache(
            lambda: tmp_path / "cache", lambda: library or _library(), most
        )
    )


def test_a_restart_does_not_open_it_again(tmp_path: Path, opened: list[Path]) -> None:
    media = _media(tmp_path / "before" / "one.wav")
    first = _started_again(tmp_path).read(media)
    count = len(opened)
    assert _started_again(tmp_path).read(media) == first

    moved = tmp_path / "R&D (it's) $1" / "one.wav"
    moved.parent.mkdir()
    shutil.move(media, moved)
    found = _started_again(tmp_path).read(moved)
    assert len(opened) == count
    fresh = MediaInfoReader().read(moved)
    assert (found.parsed().to_data(), found.text) == (
        fresh.parsed().to_data(),
        fresh.text,
    )


def test_a_changed_file_or_another_mediainfo_is_read_again(
    tmp_path: Path, opened: list[Path]
) -> None:
    media = _media(tmp_path / "one.wav")
    _started_again(tmp_path).read(media)
    count = len(opened)
    _started_again(tmp_path, library="99.1").read(media)
    assert len(opened) > count
    count = len(opened)
    _media(media, seconds=2)
    _started_again(tmp_path, library="99.1").read(media)
    assert len(opened) > count


def test_a_damaged_entry_is_read_again_and_replaced(
    tmp_path: Path, opened: list[Path]
) -> None:
    media = _media(tmp_path / "one.wav")
    first = _started_again(tmp_path).read(media)
    [entry] = (tmp_path / "cache").iterdir()
    whole = entry.read_bytes()
    for damaged in (b"", b"nonsense", whole[: len(whole) // 2]):
        entry.write_bytes(damaged)
        count = len(opened)
        assert _started_again(tmp_path).read(media) == first
        assert len(opened) > count
    count = len(opened)
    _started_again(tmp_path).read(media)
    assert len(opened) == count


def test_a_cache_that_cannot_be_written_stops_nothing(tmp_path: Path) -> None:
    (tmp_path / "cache").write_text("a file is in its way")
    media = _media(tmp_path / "one.wav")
    assert _started_again(tmp_path).read(media) == MediaInfoReader().read(media)


def test_the_entries_not_used_for_longest_go_first(tmp_path: Path) -> None:
    cache = MediaInfoCache(lambda: tmp_path / "cache", lambda: "1", max_entries=2)
    for age, name in enumerate("abc"):
        cache.save(Path(name), 1, 1, "xml", "text")
        os.utime(cache._entry(Path(name), 1, 1), (age + 1, age + 1))
    assert cache.load(Path("a"), 1, 1) is not None  # used now, so it stays
    cache._prune(tmp_path / "cache")
    assert [cache.load(Path(n), 1, 1) is not None for n in "abc"] == [True, False, True]


@pytest.fixture
def fails(monkeypatch: pytest.MonkeyPatch) -> list[Path]:
    """Each file in it cannot be read once more; every try is in `tries`."""
    left: list[Path] = []
    real = MediaInfo.parse

    def parse(path: Path, *args: Any, **kwargs: Any) -> Any:
        if Path(path) in left:
            left.remove(Path(path))
            raise RuntimeError(f"An error occurred while opening {path}")
        return real(path, *args, **kwargs)

    monkeypatch.setattr(MediaInfo, "parse", parse)
    return left


def test_a_file_that_cannot_be_read_for_a_moment_is_tried_again(
    tmp_path: Path, fails: list[Path]
) -> None:
    media = _media(tmp_path / "one.wav")
    fails += [media, media]
    assert MediaInfoReader().read(media).parsed().general_tracks
    fails += [media] * 3
    with pytest.raises(RuntimeError, match="An error occurred"):
        MediaInfoReader().read(media)
    assert not fails


def test_after_one_stays_unreadable_the_others_get_one_try(
    tmp_path: Path, fails: list[Path]
) -> None:
    files = [_media(tmp_path / f"{name}.wav") for name in "abc"]
    fails += [files[0]] * 9 + [files[1]] * 9
    found = MediaInfoReader().read_all(files)
    assert [isinstance(found[file], Exception) for file in files] == [True, True, False]
    assert (fails.count(files[0]), fails.count(files[1])) == (6, 8)


def test_a_file_that_is_not_there_is_not_waited_for(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def waited(_seconds: float) -> None:
        raise AssertionError("waited")

    monkeypatch.setattr("nfoforge.backend.media_info_reader.time.sleep", waited)
    with pytest.raises(FileNotFoundError):
        MediaInfoReader().read(tmp_path / "gone.wav")
