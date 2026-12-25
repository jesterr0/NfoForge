"""Sending an uploaded release to more trackers, as a draft of its archive."""

from pathlib import Path
from typing import Any

import pytest
from torf import Torrent

from nfoforge.backend.jobs import (
    archived_base_is_valid,
    base_torrent_path,
    load_job,
    mark_uploaded,
    said_uploaded,
    settle_uncertain,
    write_job_document,
)
from nfoforge.backend.torrents import BASE_TORRENT_SUFFIX
from nfoforge.backend.upload_retry import TrackerRunOutcome
from nfoforge.config.config import ConfigManager
from nfoforge.core.workflow.draft import DraftError, Part, ReleaseDraft
from nfoforge.enums.automation import JobState
from nfoforge.enums.tracker_selection import TrackerSelection
from tests.test_core.test_draft import (
    NamedProcess,
    _part,
    _request,
    _upload,
    _work,
    _workflow,
    config,
    movie,
)

__all__ = ["config", "movie"]  # fixtures

HUNO = TrackerSelection.HUNO


class TorrentProcess(NamedProcess):
    """Leaves the base torrent a real upload makes, or uses the carried one."""

    def __init__(self, *args: Any, uncertain: tuple[str, ...] = ()) -> None:
        super().__init__(*args)
        self.carried: list[Path | None] = []
        self.uncertain = uncertain

    def process_trackers(self, **kwargs: Any) -> None:
        context = kwargs["context"]
        media_input = context.media_input
        path = media_input.require_input_path()
        self.carried.append(context.shared_data.base_torrent)
        if context.shared_data.base_torrent is None:
            base = media_input.require_working_dir() / f"{path.stem}"
            base = base.with_name(base.name + BASE_TORRENT_SUFFIX)
            if not base.exists():
                torrent = Torrent(path=path)
                torrent.generate()
                torrent.write(base)
        super().process_trackers(**kwargs)
        for name in kwargs["process_dict"]:
            tracker = TrackerSelection(name)
            context.shared_data.tracker_release_data[tracker] = {
                "title": path.stem,
                "nfo": "sent",
            }
            if tracker.name in self.uncertain:
                kwargs["run_outcome_cb"](tracker, TrackerRunOutcome.MAY_HAVE_UPLOADED)


@pytest.fixture
def archive(config: ConfigManager, movie: Path) -> Path:
    """A release a draft uploaded to Aither."""
    process = TorrentProcess()
    draft = ReleaseDraft.create(
        _workflow(config, process), _request(movie, release_notes="first")
    )
    _work(draft)
    assert _upload(draft, config, process).state is JobState.COMPLETE
    assert draft.closed
    return draft.path


def test_a_drafts_archive_keeps_its_torrent(archive: Path) -> None:
    job = load_job(archive)
    base = base_torrent_path(archive)
    assert job.archived and base is not None
    assert archived_base_is_valid(base, job.context["base_torrent"]["snapshot"])


def test_a_release_goes_to_more_trackers_without_its_files(
    config: ConfigManager, movie: Path, archive: Path
) -> None:
    movie.unlink()
    process = TorrentProcess()
    draft = ReleaseDraft.extend(_workflow(config, process), archive)
    assert draft.path == archive
    assert draft.view()["archive"] == {"uploaded": ["AITHER"], "uncertain": []}
    _work(draft)
    assert "No trackers" in _part(draft, "trackers")["problem"]

    # never the ones that have it, and nothing that was uploaded changes
    draft.change({"trackers": ["aither", "huno"]})
    _work(draft)
    assert "already on" in _part(draft, "trackers")["problem"]
    with pytest.raises(DraftError, match="uploaded already"):
        draft.change({"tmdb_id": "7"})
    with pytest.raises(DraftError, match="uploaded already"):
        draft.redo(Part.SCREENSHOTS)

    draft.change({"trackers": ["huno"], "release_notes": "second"})
    assert _work(draft) == ["trackers", "notes", "review"]
    assert draft.ready
    assert draft.nfo("HUNO")["nfo"].endswith("second")

    result = _upload(draft, config, process)
    assert result.state is JobState.COMPLETE, result.error
    assert process.uploaded == ["HUNO"]
    assert process.carried == [base_torrent_path(archive)]
    job = load_job(archive)
    assert job.archived and job.state is JobState.COMPLETE and job.draft is None
    assert job.uploaded_trackers == ["AITHER", "HUNO"]
    assert not (archive / "archive.json").exists()


def test_leaving_it_puts_the_archive_back(config: ConfigManager, archive: Path) -> None:
    before = (archive / "job.json").read_text(encoding="utf-8")
    draft = ReleaseDraft.extend(_workflow(config, TorrentProcess()), archive)
    draft.change({"trackers": ["huno"]})
    _work(draft)
    # it is a draft like any other meanwhile
    draft = ReleaseDraft.extend(_workflow(config, TorrentProcess()), archive)
    _work(draft)
    assert draft.ready
    draft.delete()
    assert (archive / "job.json").read_text(encoding="utf-8") == before


def test_a_failure_leaves_it_a_draft_that_still_knows_what_has_it(
    config: ConfigManager, archive: Path
) -> None:
    process = TorrentProcess((), True)
    draft = ReleaseDraft.extend(_workflow(config, process), archive)
    draft.change({"trackers": ["huno"]})
    _work(draft)
    assert _upload(draft, config, process).state is JobState.FAILED
    assert not draft.closed
    _work(draft)
    assert draft.ready
    job = load_job(archive)
    assert job.archived and job.uploaded_trackers == ["AITHER"]
    process.fails = False
    assert _upload(draft, config, process).state is JobState.COMPLETE
    assert load_job(archive).uploaded_trackers == ["AITHER", "HUNO"]


def test_an_upload_cut_off_by_a_stopped_server_is_not_repeated(
    config: ConfigManager, archive: Path
) -> None:
    draft = ReleaseDraft.extend(_workflow(config, TorrentProcess()), archive)
    draft.change({"trackers": ["huno"]})
    _work(draft)
    draft.prepare_upload()  # and nothing after

    draft = ReleaseDraft.extend(_workflow(config, TorrentProcess()), archive)
    assert draft.view()["archive"] == {"uploaded": ["AITHER"], "uncertain": ["HUNO"]}
    draft.change({"trackers": ["huno"]})
    _work(draft)
    assert "could not be confirmed" in _part(draft, "trackers")["problem"]


def test_an_unconfirmed_upload_is_settled_either_way(
    config: ConfigManager, archive: Path
) -> None:
    process = TorrentProcess(uncertain=("HUNO",))
    draft = ReleaseDraft.extend(_workflow(config, process), archive)
    draft.change({"trackers": ["huno"]})
    _work(draft)
    _upload(draft, config, process)
    job = load_job(archive)
    assert job.uncertain_trackers == ["HUNO"]
    with pytest.raises(ValueError, match="nothing to settle"):
        settle_uncertain(job, {"AITHER": False})

    there = load_job(archive)
    settle_uncertain(there, {"HUNO": True})
    assert there.uploaded_trackers == ["AITHER", "HUNO"]
    assert there.summary.uncertain_trackers == []

    settle_uncertain(job, {"HUNO": False})
    assert job.uploaded_trackers == ["AITHER"]
    write_job_document(job, archive)
    draft = ReleaseDraft.extend(_workflow(config, TorrentProcess()), archive)
    assert draft.request.trackers == ("HUNO",)


def test_one_uploaded_by_hand_is_not_sent_there_again(
    config: ConfigManager, archive: Path
) -> None:
    process = TorrentProcess(uncertain=("HUNO",))
    draft = ReleaseDraft.extend(_workflow(config, process), archive)
    draft.change({"trackers": ["huno"]})
    _work(draft)
    _upload(draft, config, process)
    job = load_job(archive)
    with pytest.raises(ValueError, match="not one it was still"):
        mark_uploaded(job, "HUNO", True)  # nobody knows yet whether it is there
    settle_uncertain(job, {"HUNO": False})

    mark_uploaded(job, "HUNO", True)
    assert said_uploaded(job) == {"HUNO"}
    with pytest.raises(ValueError, match="Nobody said"):
        mark_uploaded(job, "AITHER", False)  # NfoForge uploaded that one
    write_job_document(job, archive)
    draft = ReleaseDraft.extend(_workflow(config, TorrentProcess()), archive)
    assert draft.request.trackers == ()
    draft.change({"trackers": ["huno"]})
    _work(draft)
    assert "already on" in _part(draft, "trackers")["problem"]
    draft.delete()

    job = load_job(archive)
    mark_uploaded(job, "HUNO", False)
    write_job_document(job, archive)
    draft = ReleaseDraft.extend(_workflow(config, TorrentProcess()), archive)
    assert draft.request.trackers == ("HUNO",)


def test_only_an_uploaded_release_with_its_torrent_can_be_extended(
    config: ConfigManager, movie: Path, archive: Path
) -> None:
    fresh = ReleaseDraft.create(_workflow(config, TorrentProcess()), _request(movie))
    with pytest.raises(DraftError, match="not been uploaded"):
        ReleaseDraft.extend(_workflow(config, TorrentProcess()), fresh.path)
    (archive / "base.torrent").unlink()
    with pytest.raises(DraftError, match="missing or damaged"):
        ReleaseDraft.extend(_workflow(config, TorrentProcess()), archive)
    assert load_job(archive).state is JobState.COMPLETE
