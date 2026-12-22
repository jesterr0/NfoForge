"""The folder new releases are taken from."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
import pytest

from nfoforge.server.watcher import SETTLED_SECONDS, Watcher
from tests.test_server.test_server_drafts import (
    DRAFTS,
    NamedProcess,
    _create,
    _settled,
    client,
    movie,
    process,
    profile,
)

__all__ = ["client", "movie", "process", "profile"]  # fixtures


class Clock:
    now = 0.0

    def __call__(self) -> float:
        return self.now


@pytest.fixture
def folder(tmp_path: Path, profile: Path) -> Path:
    folder = tmp_path / "new"
    folder.mkdir()
    text = profile.read_text(encoding="utf-8")
    assert 'release_folder = ""' in text
    text = text.replace('release_folder = ""', f"release_folder = '{folder}'")
    # neither of these may let what it starts out by itself
    text = text.replace("review_uploads = true", "review_uploads = false")
    text = text.replace('folder_preset = ""', 'folder_preset = "new"')
    text += '\n[presets.new]\ntrackers = ["ATH"]\nreview = false\n'
    profile.write_text(text, "utf-8")
    return folder


def _watcher(client: TestClient, clock: Clock) -> Watcher:
    state: Any = client.app.state  # type: ignore[attr-defined]
    return Watcher(state.profiles, state.drafts, state.runs, clock)


def _names(client: TestClient) -> list[str]:
    return sorted(row["summary"]["input_name"] for row in client.get(DRAFTS).json())


def test_a_new_release_becomes_a_draft_once_it_is_all_there(
    client: TestClient, process: NamedProcess, movie: Path, folder: Path
) -> None:
    (folder / "Old.2020.mkv").write_bytes(b"x")
    clock = Clock()
    watcher = _watcher(client, clock)

    def look(later: float = 0) -> list[str]:
        clock.now += later
        watcher.look()
        watched = watcher.watched("config")
        assert watched is not None and not watched.problem, watched
        return watched.waiting

    assert look() == []  # what was there is left alone
    release = folder / movie.name
    release.write_bytes(movie.read_bytes()[:1000])
    (folder / "notes.txt").write_text("no media")
    assert look() == [release.name, "notes.txt"]
    assert release.name in look(SETTLED_SECONDS - 1)
    # still growing: it starts over
    release.write_bytes(movie.read_bytes())
    assert release.name in look(2)
    assert release.name in look(SETTLED_SECONDS - 1)
    assert _names(client) == []
    assert look(2) == ["notes.txt"]
    assert _names(client) == [release.name]

    # once, also after a restart
    look(SETTLED_SECONDS * 2)
    watcher = _watcher(client, clock)
    look()
    look(SETTLED_SECONDS * 2)
    [row] = client.get(DRAFTS).json()

    # it never uploads by itself
    view = _settled(client, row["id"])
    assert view["request"]["trackers"] == ["ATH"]
    assert not view["by_itself"] and view["approved"] is None
    assert not process.uploaded


def test_what_is_still_written_or_known_already_is_not_started(
    client: TestClient, process: NamedProcess, movie: Path, folder: Path
) -> None:
    clock = Clock()
    watcher = _watcher(client, clock)
    watcher.look()
    pack = folder / "Pack"
    pack.mkdir()
    (pack / "a.mkv").write_bytes(b"x")
    (pack / "b.mkv.!qB").write_bytes(b"x")
    mine = folder / movie.name
    mine.write_bytes(movie.read_bytes())
    started = _create(client, mine, review=True)
    _settled(client, started)
    for _ in range(3):
        clock.now += SETTLED_SECONDS + 1
        watcher.look()
    assert _names(client) == [mine.name]

    os.rename(pack / "b.mkv.!qB", pack / "b.mkv")
    for _ in range(2):
        clock.now += SETTLED_SECONDS + 1
        watcher.look()
    assert _names(client) == ["Pack", mine.name]


def test_a_folder_that_is_gone_is_said(client: TestClient, folder: Path) -> None:
    folder.rmdir()
    watcher = _watcher(client, Clock())
    watcher.look()
    watched = watcher.watched("config")
    assert watched is not None and "There is no folder" in watched.problem
    assert client.get("/api/profiles/config/watching").json() is None


def test_a_release_is_kept_for_when_its_preset_is_back(
    client: TestClient, process: NamedProcess, movie: Path, folder: Path, profile: Path
) -> None:
    clock = Clock()
    watcher = _watcher(client, clock)
    watcher.look()
    text = profile.read_text(encoding="utf-8")
    profile.write_text(text.replace("[presets.new]", "[presets.other]"), "utf-8")
    (folder / movie.name).write_bytes(movie.read_bytes())
    for _ in range(3):
        clock.now += SETTLED_SECONDS + 1
        watcher.look()
    watched = watcher.watched("config")
    assert watched is not None and "new" in watched.problem
    assert _names(client) == []

    profile.write_text(text, "utf-8")
    for _ in range(2):
        clock.now += SETTLED_SECONDS + 1
        watcher.look()
    assert _names(client) == [movie.name]
