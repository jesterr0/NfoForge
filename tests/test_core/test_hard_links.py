"""Seeding under the new names while the release's own files stay put."""

from pathlib import Path

import pytest

from nfoforge.config.config import ConfigManager
from nfoforge.core.workflow.draft import ReleaseDraft
from nfoforge.enums.automation import JobState
from nfoforge.enums.torrent_client import QBittorrentSavePathMode
from tests.test_core.test_draft import NamedProcess, _part, _upload, _work, _workflow
from tests.test_core.test_workflow_engine import _request, config, movie

__all__ = ["config", "movie"]  # fixtures


@pytest.fixture
def links(config: ConfigManager, tmp_path: Path) -> Path:
    folder = tmp_path / "links"
    folder.mkdir()
    config.settings.general.link_folder = folder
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


def test_a_release_is_linked_on_upload_and_seeded_from_there(
    config: ConfigManager, movie: Path, links: Path
) -> None:
    process = NamedProcess()
    draft = _draft(config, movie, process)
    assert draft.ready, draft.view()
    details = _part(draft, "names")["details"]
    assert details["link_folder"] == str(links)
    assert _part(draft, "review")["details"]["save_path"]["path"] == str(links)
    assert list(links.iterdir()) == []

    result = _upload(draft, config, process)
    assert result.state is JobState.COMPLETE, result.error
    (link,) = links.iterdir()
    assert link.stem == details["names"][0]
    assert link.samefile(movie)


def test_a_failed_upload_takes_its_links_away(
    config: ConfigManager, movie: Path, links: Path
) -> None:
    process = NamedProcess()
    process.fails = True
    draft = _draft(config, movie, process)
    failed = _upload(draft, config, process)
    assert failed.state is JobState.FAILED
    assert movie.exists()
    assert list(links.iterdir()) == []

    # and it can be given another name and sent again
    process.fails = False
    draft.change({"rename_choices": {"release_group": "NEW"}})
    _work(draft)
    assert draft.ready, draft.view()
    done = _upload(draft, config, process)
    assert done.state is JobState.COMPLETE, done.error
    assert [link.stem.rpartition("-")[2] for link in links.iterdir()] == ["NEW"]
    assert movie.exists()


def test_a_folder_that_is_gone_is_said_before_the_upload(
    config: ConfigManager, movie: Path, links: Path
) -> None:
    links.rmdir()
    draft = _draft(config, movie, NamedProcess())
    assert not draft.ready
    assert "hard links" in _part(draft, "names")["problem"]
