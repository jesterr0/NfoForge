"""Sending a release to a remote of rclone's, with the real program: the remote is
a folder of this machine."""

from collections.abc import Mapping
import os
from pathlib import Path
import shutil

import pytest

from nfoforge.backend.send_release import (
    RemoteDestination,
    SendError,
    Sent,
    destination,
    problem,
    send_release,
    try_folder,
)
from nfoforge.backend.torrent_clients.qbittorrent.save_path import (
    resolve_configured_qbittorrent_save_path,
)
from nfoforge.backend.utils import cancellation
from nfoforge.backend.utils.rclone import Rclone, join, remote_name
from nfoforge.enums.torrent_client import QBittorrentSavePathMode
from nfoforge.exceptions import ProcessCancelled, TrackerClientError
from tests.test_backend.test_qbittorrent_save_path import _config, _movie_context

PROGRAM = shutil.which("rclone")
with_rclone = pytest.mark.skipif(
    PROGRAM is None and not os.environ.get("CI"), reason="needs rclone"
)


@pytest.fixture
def box(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "there"
    (folder / "movies").mkdir(parents=True)
    settings = tmp_path / "rclone.conf"
    settings.write_text(
        f"[seedbox]\ntype = alias\nremote = {folder.as_posix()}\n", encoding="utf-8"
    )
    monkeypatch.setenv("RCLONE_CONFIG", str(settings))
    return folder / "movies"


@pytest.fixture
def release(tmp_path: Path) -> Path:
    folder = tmp_path / "here" / "New.S01 [x]{y}"
    folder.mkdir(parents=True)
    for number in (1, 2):
        (folder / f"New.E0{number} é.mkv").write_bytes(b"x" * 100 * number)
    return folder


def _place(folder: str = "seedbox:movies/N", root: str = "seedbox:movies/"):
    return RemoteDestination(folder, root, Rclone(Path(PROGRAM or "rclone")))


def _send(
    release: Path,
    names: Mapping[str, list[str]] | None = None,
    place: RemoteDestination | None = None,
) -> Sent:
    return send_release(
        release, place or _place(), names or {}, lambda _text, _percent: None
    )


def _files(folder: Path) -> list[str]:
    return sorted(
        path.relative_to(folder).as_posix()
        for path in folder.rglob("*")
        if path.is_file()
    )


@pytest.mark.parametrize(
    ("path", "name"),
    [
        ("seedbox:movies", "seedbox"),
        ("my box:", "my box"),
        ("D:\\movies", None),
        ("d:/movies", None),
        ("\\\\tower\\media", None),
        ("/mnt/a:b", None),
        ("{usr_folder}:x", None),
    ],
)
def test_a_remote_is_told_from_a_folder(path: str, name: str | None) -> None:
    assert remote_name(path) == name


def test_names_are_added_to_a_remote() -> None:
    assert join("box:", "a") == "box:a"
    assert join("box:movies", "a") == "box:movies/a"


def test_the_setting_gives_a_remote_and_its_fixed_folder(tmp_path: Path) -> None:
    config = _config(QBittorrentSavePathMode.SOURCE)
    config.general.send_folder = "seedbox:media/movies/{title|initial}"
    config.dependencies = type("Tools", (), {"rclone": tmp_path / "none"})()
    place = destination(config, _movie_context())
    assert isinstance(place, RemoteDestination)
    assert place.root == "seedbox:media/movies/"
    assert place.folder.startswith(place.root)
    assert len(place.folder) == len(place.root) + 1
    assert "rclone, which was not found" in problem(place)

    # and qBittorrent cannot be pointed at that path
    with pytest.raises(TrackerClientError, match="Template"):
        resolve_configured_qbittorrent_save_path(config, _movie_context())


@with_rclone
def test_a_release_is_sent_and_then_found(box: Path, release: Path) -> None:
    sent = _send(release)
    assert (sent.copied, sent.renamed, sent.present) == (2, 0, 0)
    names = [f"N/{release.name}/New.E0{number} é.mkv" for number in (1, 2)]
    assert _files(box) == names
    assert (box / names[1]).read_bytes() == b"x" * 200

    again = _send(release)
    assert (again.copied, again.renamed, again.present) == (0, 0, 2)


@with_rclone
@pytest.mark.parametrize("base", ["", "N"])
def test_one_sent_under_its_old_name_is_renamed_there(
    box: Path, release: Path, base: str
) -> None:
    first, second = sorted(release.iterdir())
    old = box / base / "Old [S01]" / "Old.E01.mkv"
    old.parent.mkdir(parents=True)
    old.write_bytes(first.read_bytes())
    sent = _send(
        release,
        {
            str(first): [str(Path("Old [S01]/Old.E01.mkv"))],
            str(second): [str(Path("Old [S01]/Old.E02.mkv"))],
        },
    )
    assert (sent.copied, sent.renamed, sent.present) == (1, 1, 0)
    assert _files(box) == [f"N/{release.name}/{file.name}" for file in (first, second)]
    assert not old.parent.exists()


@with_rclone
def test_another_file_with_the_name_is_left_alone(box: Path, release: Path) -> None:
    other = box / "N" / release.name / "New.E02 é.mkv"
    other.parent.mkdir(parents=True)
    other.write_bytes(b"another")
    with pytest.raises(SendError, match="this name already"):
        _send(release)
    assert len(_files(box)) == 1
    assert other.read_bytes() == b"another"


@with_rclone
def test_what_is_not_there_is_said(box: Path, release: Path) -> None:
    with pytest.raises(SendError, match="no remote with the name other"):
        _send(release, place=_place("other:x", "other:x"))
    with pytest.raises(SendError, match="does not exist"):
        _send(release, place=_place("seedbox:none/N", "seedbox:none/"))
    assert not (box.parent / "none").exists()


def _slow(release: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Have the sending still be at it when it is stopped."""
    monkeypatch.setenv("RCLONE_BWLIMIT", "1M")
    for path in release.iterdir():
        path.write_bytes(b"x" * 20 * 1024 * 1024)


@with_rclone
@pytest.mark.parametrize("cancel", [False, True])
def test_an_upload_that_is_stopped_leaves_nothing_of_it(
    box: Path, release: Path, monkeypatch: pytest.MonkeyPatch, cancel: bool
) -> None:
    _slow(release, monkeypatch)
    # of another release, and so not ours to remove
    other = box / "N" / "Other.mkv.1a2b3c4d.nfoforge"
    other.parent.mkdir()
    other.write_bytes(b"x")
    run, seen = cancellation.Cancellation(), []

    def progress(_text: str, _percent: float) -> None:
        seen.append([name for name in _files(box) if name.endswith(".nfoforge")])
        if cancel:
            run.cancel()

    with cancellation.use(run), pytest.raises(ProcessCancelled):
        send_release(release, _place(), {}, progress, lambda: not cancel and bool(seen))
    assert len(seen[0]) == 3, "the files are sent under other names"
    assert _files(box) == ["N/Other.mkv.1a2b3c4d.nfoforge"]
    assert not (box / "N" / release.name).exists()


@with_rclone
@pytest.mark.parametrize("length", [20, 150])
def test_what_a_crash_left_is_removed_by_the_next_try(
    box: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, length: int
) -> None:
    name = "é [x]{y} * ".replace("*", "") + "n" * length + ".mkv"
    release = tmp_path / name
    release.write_bytes(b"x" * 20 * 1024 * 1024)
    monkeypatch.setenv("RCLONE_BWLIMIT", "1M")
    seen: list[str] = []
    with monkeypatch.context() as crashed:
        crashed.setattr(Rclone, "drop_partial", lambda *_args: None)
        with pytest.raises(ProcessCancelled):
            send_release(
                release,
                _place(),
                {},
                lambda _text, _percent: seen.append(_files(box)[0]),
                lambda: bool(seen),
            )
    (left,) = _files(box)
    assert left.endswith(".nfoforge")

    monkeypatch.delenv("RCLONE_BWLIMIT")
    release.write_bytes(b"another size, so another checksum")
    _send(release)
    assert _files(box) == [f"N/{name}"]


@with_rclone
def test_the_folder_is_tried_without_sending(box: Path, tmp_path: Path) -> None:
    program = Path(PROGRAM or "rclone")
    said = try_folder("seedbox:movies/{title|initial}", program)
    assert said.startswith("seedbox:movies/ is there")
    assert "GiB free" in said
    with pytest.raises(SendError, match="does not exist"):
        try_folder("seedbox:nothing/{title}", program)
    with pytest.raises(SendError, match="no remote with the name other"):
        try_folder("other:movies", program)
    assert _files(box.parent) == []

    # and one of this machine
    assert "is there" in try_folder(f"{tmp_path}/{{title}}", None)
    for wrong, why in (
        (str(tmp_path / "none"), "cannot be reached"),
        ("movies/{title}", "not a full path"),
        ("{title}", "not a full path"),
        (" ", "Enter a folder"),
        ("seedbox:movies", "rclone, which was not found"),
    ):
        with pytest.raises(SendError, match=why):
            try_folder(wrong, None)


@pytest.mark.parametrize(
    ("said", "refused"),
    [
        ("rclone v1.60.1-DEV\n- os/version: debian 12", "v1.60.1-DEV"),
        ("rclone v1.65.0", ""),
        ("rclone v2.0", ""),
        ("something else", ""),
    ],
)
def test_an_rclone_that_sends_unsafely_is_refused(
    monkeypatch: pytest.MonkeyPatch, said: str, refused: str
) -> None:
    monkeypatch.setattr(Rclone, "_run", lambda *_args, **_options: (0, said))
    assert Rclone(Path("rclone")).too_old() == refused
    if refused:
        assert "too old" in problem(_place())
