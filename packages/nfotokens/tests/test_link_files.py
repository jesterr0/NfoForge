"""New names as hard links, with the release's own files left alone."""

from dataclasses import replace
import os
from pathlib import Path

import pytest

from nfotokens.link_files import link_problem, link_release, unlink_release
from nfotokens.rename_files import RenamePlan


@pytest.fixture
def links(tmp_path: Path) -> Path:
    folder = tmp_path / "links"
    folder.mkdir()
    return folder


def _movie(tmp_path: Path, links: Path) -> tuple[Path, RenamePlan]:
    source = tmp_path / "old.mkv"
    source.write_bytes(b"film")
    plan = RenamePlan.build({source: tmp_path / "New.mkv"}, source)
    return source, replace(plan, link_folder=links)


def _pack(tmp_path: Path, links: Path) -> tuple[Path, RenamePlan]:
    root = tmp_path / "show"
    (root / "one").mkdir(parents=True)
    files = {}
    for name in ("a.mkv", "b.mkv"):
        (root / "one" / name).write_bytes(name.encode())
        files[root / "one" / name] = tmp_path / "Show.S01" / "S01" / f"New.{name}"
    (root / "extra.srt").write_bytes(b"text")
    plan = RenamePlan.build(
        files,
        root,
        {root: tmp_path / "Show.S01", root / "one": tmp_path / "Show.S01" / "S01"},
    )
    return root, replace(plan, link_folder=links)


def test_a_movie_keeps_its_file_and_is_linked(tmp_path: Path, links: Path) -> None:
    source, plan = _movie(tmp_path, links)
    assert link_problem(plan) is None
    result = link_release(plan)
    assert result.success, result.message
    assert result.updated_input_path == links / "New.mkv"
    assert result.path_mapping == {source: links / "New.mkv"}
    assert source.samefile(links / "New.mkv")

    # again, as after an upload that failed
    assert link_release(plan).success
    unlink_release(plan)
    assert source.read_bytes() == b"film"
    assert list(links.iterdir()) == []


def test_a_pack_is_linked_whole_with_its_folders(tmp_path: Path, links: Path) -> None:
    root, plan = _pack(tmp_path, links)
    result = link_release(plan)
    assert result.success, result.message
    made = sorted(
        path.relative_to(links).as_posix()
        for path in links.rglob("*")
        if path.is_file()
    )
    assert made == [
        "Show.S01/S01/New.a.mkv",
        "Show.S01/S01/New.b.mkv",
        "Show.S01/extra.srt",
    ]
    assert result.updated_input_path == links / "Show.S01"
    outside = tmp_path / "source.mkv"
    assert plan.final_path(outside) == outside

    (links / "Show.S01" / "mine.txt").write_text("kept")
    unlink_release(plan)
    assert [path.name for path in links.rglob("*") if path.is_file()] == ["mine.txt"]
    assert (root / "one" / "a.mkv").exists()


def test_a_name_that_is_taken_stops_it_and_leaves_nothing(
    tmp_path: Path, links: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source, plan = _movie(tmp_path, links)
    (links / "New.mkv").write_bytes(b"other")
    assert "has this name already" in (link_problem(plan) or "")
    assert not link_release(plan).success
    unlink_release(plan)  # not a link of this release
    assert (links / "New.mkv").read_bytes() == b"other"
    assert source.exists()

    _root, pack = _pack(tmp_path, links)
    real, calls = os.link, []

    def fails_second(old: Path, new: Path) -> None:
        calls.append(new)
        if len(calls) == 2:
            raise OSError("no more links")
        real(old, new)

    monkeypatch.setattr("nfotokens.link_files.os.link", fails_second)
    result = link_release(pack)
    assert not result.success
    assert "no more links" in (result.message or "")
    assert not (links / "Show.S01").exists()


def test_the_folder_has_to_be_there(tmp_path: Path) -> None:
    _source, plan = _movie(tmp_path, tmp_path / "missing")
    assert "does not exist" in (link_problem(plan) or "")
