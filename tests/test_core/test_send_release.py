"""Sending a release to the machine that seeds it, or using what is there."""

from collections.abc import Mapping
from pathlib import Path

import pytest

from nfoforge.backend import send_release as module
from nfoforge.backend.send_release import Destination, SendError, send_release
from nfoforge.config.config import ConfigManager
from nfoforge.core.workflow.draft import ReleaseDraft
from nfoforge.enums.automation import JobState
from nfoforge.enums.torrent_client import QBittorrentSavePathMode
from tests.test_core.test_draft import NamedProcess, _part, _upload, _work, _workflow
from tests.test_core.test_workflow_engine import _request, config, movie

__all__ = ["config", "movie"]  # fixtures


@pytest.fixture
def share(config: ConfigManager, tmp_path: Path) -> Path:
    folder = tmp_path / "share"
    folder.mkdir()
    config.settings.general.send_folder = f"{folder}/{{title|initial}}"
    config.settings.movie.filename_token = "{title_clean}{:opt=-:release_group}"  # noqa: S105
    config.settings.torrent_clients.qbittorrent.enabled = True
    config.settings.torrent_clients.qbittorrent.save_path_mode = (
        QBittorrentSavePathMode.SOURCE
    )
    return folder


def _draft(
    config: ConfigManager, movie: Path, process: NamedProcess, **request: object
) -> ReleaseDraft:
    draft = ReleaseDraft.create(
        _workflow(config, process), _request(movie, rename=True, **request)
    )
    _work(draft)
    return draft


def _files(folder: Path) -> list[Path]:
    return sorted(path for path in folder.rglob("*") if path.is_file())


def test_a_release_is_sent_under_its_new_name(
    config: ConfigManager, movie: Path, share: Path
) -> None:
    process = NamedProcess()
    data = movie.read_bytes()
    draft = _draft(config, movie, process)
    assert draft.ready, draft.view()
    details = _part(draft, "review")["details"]
    folder = Path(details["send"]["folder"])
    assert folder.parent == share
    assert len(folder.name) == 1
    assert Path(details["save_path"]["path"]) == folder
    assert _files(share) == []

    result = _upload(draft, config, process)
    assert result.state is JobState.COMPLETE, result.error
    (sent,) = _files(share)
    assert sent.parent == folder
    assert sent.stem == _part(draft, "names")["details"]["names"][0]
    assert sent.read_bytes() == data
    assert sent.name in {path.name for path in _files(movie.parent)}


@pytest.mark.parametrize("in_letter_folder", [True, False])
def test_one_sent_under_its_old_name_is_renamed_there(
    config: ConfigManager,
    movie: Path,
    share: Path,
    in_letter_folder: bool,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    process = NamedProcess()
    draft = _draft(config, movie, process)
    folder = Path(_part(draft, "review")["details"]["send"]["folder"])
    before = (folder if in_letter_folder else share) / movie.name
    before.parent.mkdir(exist_ok=True)
    before.write_bytes(movie.read_bytes())

    def no_copy(*_args: object) -> None:
        raise AssertionError("it was there already")

    monkeypatch.setattr(module, "_copy", no_copy)
    result = _upload(draft, config, process)
    assert result.state is JobState.COMPLETE, result.error
    (sent,) = _files(share)
    assert sent.parent == folder
    assert sent.stem == _part(draft, "names")["details"]["names"][0]


def test_what_cannot_be_sent_is_not_uploaded(
    config: ConfigManager, movie: Path, share: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    process = NamedProcess()
    draft = _draft(config, movie, process)

    def fails(*_args: object) -> None:
        raise OSError("the network is gone")

    monkeypatch.setattr(module, "_copy", fails)
    result = _upload(draft, config, process)
    assert result.state is JobState.FAILED
    assert "the network is gone" in (result.error or "")
    assert process.uploaded == []
    assert _files(share) == []


def test_a_share_that_is_gone_is_said_before_the_upload(
    config: ConfigManager, movie: Path, share: Path
) -> None:
    share.rmdir()
    draft = _draft(config, movie, NamedProcess())
    assert not draft.ready
    assert "cannot be reached" in _part(draft, "review")["problem"]
    assert not share.exists()


def test_nothing_is_sent_without_a_torrent_client(
    config: ConfigManager, movie: Path, share: Path
) -> None:
    process = NamedProcess()
    draft = _draft(config, movie, process, no_inject=True)
    result = _upload(draft, config, process)
    assert result.state is JobState.COMPLETE, result.error
    assert _files(share) == []


def _pack(tmp_path: Path) -> tuple[Path, Destination]:
    release = tmp_path / "here" / "New.S01"
    release.mkdir(parents=True)
    for number in (1, 2):
        (release / f"New.E0{number}.mkv").write_bytes(b"x" * 100 * number)
    root = tmp_path / "there"
    root.mkdir()
    return release, Destination(root / "N", root)


def _send(
    release: Path, place: Destination, names: Mapping[str, list[str]] | None = None
) -> module.Sent:
    return send_release(release, place, names or {}, lambda _text, _percent: None)


def test_a_pack_sent_in_part_is_completed(tmp_path: Path) -> None:
    release, place = _pack(tmp_path)
    old = place.root / "Old.S01" / "Old.E01.mkv"
    old.parent.mkdir()
    old.write_bytes(b"x" * 100)
    sent = _send(
        release,
        place,
        {str(release / "New.E01.mkv"): [str(Path("Old.S01/Old.E01.mkv"))]},
    )
    assert (sent.copied, sent.renamed, sent.present) == (1, 1, 0)
    assert [path.name for path in _files(place.root)] == ["New.E01.mkv", "New.E02.mkv"]
    assert not old.parent.exists()

    again = _send(release, place)
    assert (again.copied, again.renamed, again.present) == (0, 0, 2)


def test_another_file_with_the_name_is_left_alone(tmp_path: Path) -> None:
    release, place = _pack(tmp_path)
    other = place.folder / release.name / "New.E02.mkv"
    other.parent.mkdir(parents=True)
    other.write_bytes(b"another")
    with pytest.raises(SendError, match="this name already"):
        _send(release, place)
    assert _files(place.root) == [other]
    assert other.read_bytes() == b"another"


def test_a_copy_that_is_stopped_leaves_no_part_of_a_file(tmp_path: Path) -> None:
    release, place = _pack(tmp_path)
    with pytest.raises(Exception, match="stopped"):
        send_release(release, place, {}, lambda _text, _percent: None, lambda: True)
    assert _files(place.root) == []
    assert len(_files(release)) == 2


def test_what_a_cut_off_copy_left_is_gone_after_the_next_try(tmp_path: Path) -> None:
    release, place = _pack(tmp_path)
    left = module._passing(place.folder / release.name / "New.E01.mkv")
    left.parent.mkdir(parents=True)
    left.write_bytes(b"half")
    _send(release, place)
    assert [path.name for path in _files(place.root)] == ["New.E01.mkv", "New.E02.mkv"]
