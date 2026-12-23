"""Coverage for preparing a job and resuming a prepared one.

A prepared job must not stop to ask anything -- that silence is the
precondition for running jobs from a queue. Its NFO is reused as saved; its
title is rebuilt from the tracker's current rules, which cannot prompt.
"""

from pathlib import Path
from types import MethodType, SimpleNamespace
from typing import Any, cast
from unittest.mock import MagicMock

import pytest

import nfoforge.backend.process as process_module
from nfoforge.backend.process import ProcessBackEnd
from nfoforge.backend.template_selector import TemplateSelectorBackEnd
from nfoforge.backend.torrents import generate_torrent
from nfoforge.backend.upload_retry import TrackerRunOutcome
from nfoforge.context.processing_context import ProcessingContext
from nfoforge.enums.tracker_selection import TrackerSelection
from nfoforge.enums.upload_process import RunPhase
from nfoforge.exceptions import ProcessCancelled


def _tracker_info() -> Any:
    return SimpleNamespace(
        upload_enabled=True,
        nfo_template="default",
        announce_url="https://tracker.test/announce",
        source="TEST",
        comments=None,
    )


def _backend(monkeypatch: pytest.MonkeyPatch) -> ProcessBackEnd:
    backend = object.__new__(ProcessBackEnd)
    info = _tracker_info()
    backend.config = cast(
        Any,
        SimpleNamespace(
            settings=SimpleNamespace(
                general=SimpleNamespace(
                    timeout=60,
                    enable_plugins=False,
                    releasers_name="tester",
                    release_group="",
                ),
                trackers=SimpleNamespace(
                    by_selection=lambda: {TrackerSelection.AITHER: info}
                ),
                torrent_clients=SimpleNamespace(
                    qbittorrent=SimpleNamespace(enabled=False)
                ),
                dependencies=SimpleNamespace(mkbrr=None, enable_mkbrr=False),
                user_tokens=SimpleNamespace(tokens={}),
                global_management=SimpleNamespace(
                    title_clean_rules=[], video_dynamic_range=None
                ),
                series=SimpleNamespace(multi_episode_style=None),
            )
        ),
    )
    backend.template_selector_be = cast(
        Any,
        SimpleNamespace(
            load_templates=lambda: {"default": Path("default.txt")},
            read_template=lambda **_k: "{{ prompt_group }}",
        ),
    )
    monkeypatch.setattr(
        backend, "handle_images_for_trackers", lambda *_a, **_k: {}, raising=False
    )
    monkeypatch.setattr(
        backend, "disconnect_from_clients", lambda *_a, **_k: None, raising=False
    )
    return cast(ProcessBackEnd, backend)


def _context(tmp_path: Path) -> ProcessingContext:
    context = ProcessingContext()
    media = tmp_path / "media.mkv"
    media.write_bytes(b"media")
    context.media_input.input_path = media
    context.media_input.working_dir = tmp_path
    # nothing reaches processing without a tracker chosen, and "prepared" is
    # answered against that selection
    context.shared_data.selected_trackers = [TrackerSelection.AITHER]
    # the real flow creates each tracker's output dir when building the paths
    (tmp_path / "aither").mkdir(parents=True, exist_ok=True)
    # carrying a base torrent keeps these tests off real hashing, which is also
    # what a resumed prepared job does
    base = tmp_path / "carried.torrent"
    generate_torrent(path=media, piece_exponent=16, cb=lambda *_a: None).write(
        base, overwrite=True
    )
    context.shared_data.base_torrent = base
    return context


@pytest.fixture(autouse=True)
def _stub_torrent_writes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(process_module, "clone_torrent", lambda **_k: MagicMock())
    monkeypatch.setattr(
        process_module, "write_torrent", lambda **_k: Path("out.torrent")
    )


@pytest.fixture
def generating(monkeypatch: pytest.MonkeyPatch) -> None:
    """Let the unprepared path run without standing up the whole config tree.

    These tests are about *whether* generation and its prompts happen, not about
    how an NFO renders, so title/NFO rendering is stubbed out.
    """
    monkeypatch.setattr(
        process_module,
        "TokenReplacer",
        lambda **_k: SimpleNamespace(get_output=lambda: "generated nfo"),
    )


def _kwargs(context: ProcessingContext, tmp_path: Path, **overrides: Any) -> dict:
    base = {
        "process_dict": {"Aither": {"path": tmp_path / "aither" / "release.torrent"}},
        "queued_status_update": MagicMock(),
        "queued_text_update": MagicMock(),
        "queued_text_update_replace_last_line": MagicMock(),
        "progress_bar_cb": MagicMock(),
        "caught_error": MagicMock(),
        "context": context,
    }
    base.update(overrides)
    return base


def _prepare(context: ProcessingContext) -> None:
    context.shared_data.tracker_release_data[TrackerSelection.AITHER] = {
        "title": "Frozen Title",
        "nfo": "frozen nfo body",
    }


def _record_titles(
    backend: ProcessBackEnd,
    monkeypatch: pytest.MonkeyPatch,
    value: str = "Regenerated",
) -> list[TrackerSelection]:
    """Stub title generation and return the log of trackers it ran for."""
    rebuilt: list[TrackerSelection] = []
    monkeypatch.setattr(
        backend,
        "generate_tracker_title",
        lambda tracker, **_k: (rebuilt.append(tracker), value)[1],
        raising=False,
    )
    return rebuilt


# --------------------------------------------------------------------------
# a prepared job asks nothing, reuses its NFO and rebuilds its title
# --------------------------------------------------------------------------
def test_a_prepared_job_never_prompts_for_tokens(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Re-asking on every resume is what would block an unattended queue.

    Rebuilding the title must not reintroduce prompting. It cannot:
    `generate_tracker_title` passes only `TokenSelection.FILE_TOKEN` user
    tokens, and prompt answers are collected from NFO templates alone. The
    title path having run here is what makes the silence meaningful.
    """
    context = _context(tmp_path)
    _prepare(context)
    token_prompt = MagicMock(return_value={"prompt_group": "x"})
    backend = _backend(monkeypatch)
    rebuilt = _record_titles(backend, monkeypatch)

    backend.process_trackers(
        **_kwargs(context, tmp_path, token_prompt_cb=token_prompt),
        phase=RunPhase.PREPARE,
    )

    assert rebuilt == [TrackerSelection.AITHER]
    token_prompt.assert_not_called()


@pytest.mark.parametrize("asked", [[True], [False, True]])
def test_a_stop_leaves_the_trackers_not_started_on(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, asked: list[bool]
) -> None:
    """Before the torrent is made, or right before a tracker's turn."""
    context = _context(tmp_path)
    _prepare(context)
    backend = _backend(monkeypatch)
    _record_titles(backend, monkeypatch)
    upload = MagicMock()
    monkeypatch.setattr(backend, "upload", upload, raising=False)
    outcomes: dict[TrackerSelection, TrackerRunOutcome] = {}

    with pytest.raises(ProcessCancelled):
        backend.process_trackers(
            **_kwargs(context, tmp_path),
            run_outcome_cb=outcomes.__setitem__,
            stop_requested=lambda: asked.pop(0),
        )

    assert asked == []
    assert outcomes == {TrackerSelection.AITHER: TrackerRunOutcome.NOT_ATTEMPTED}
    upload.assert_not_called()


def test_a_prepared_job_reuses_its_stored_nfo_untouched(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Frozen wins for the NFO: a since-edited template must not rewrite it.

    This is the half that preserves the unattended-upload property -- NFO
    generation is what reads templates and asks for prompt tokens.
    """
    context = _context(tmp_path)
    _prepare(context)
    backend = _backend(monkeypatch)
    _record_titles(backend, monkeypatch)

    backend.process_trackers(**_kwargs(context, tmp_path), phase=RunPhase.PREPARE)

    written = (tmp_path / "aither" / "release.nfo").read_text(encoding="utf-8")
    assert written == "frozen nfo body"
    assert (
        context.shared_data.tracker_release_data[TrackerSelection.AITHER]["nfo"]
        == "frozen nfo body"
    )


def test_a_prepared_job_uploads_the_regenerated_title(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The reported bug: an override edited after a job was prepared had no
    effect on that job, and nothing said so.

    The "Using the titles and NFOs saved with this job" line only printed
    when *every* tracker was prepared, so a mixed job was silent. Under this
    design the frozen value would be a hardcoded rule, so a tracker rules
    fix shipped in a release would never reach an already-prepared job.
    """
    context = _context(tmp_path)
    _prepare(context)
    backend = _backend(monkeypatch)
    rebuilt = _record_titles(backend, monkeypatch)

    backend.process_trackers(**_kwargs(context, tmp_path), phase=RunPhase.PREPARE)

    assert rebuilt == [TrackerSelection.AITHER]
    assert (
        context.shared_data.tracker_release_data[TrackerSelection.AITHER]["title"]
        == "Regenerated"
    )


def test_reusing_a_stored_nfo_is_announced(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, generating: None
) -> None:
    """A mixed job used to say nothing at all about what it reused."""
    context = _context(tmp_path)
    _prepare(context)
    context.shared_data.selected_trackers = (
        TrackerSelection.AITHER,
        TrackerSelection.LST,
    )
    backend = _backend(monkeypatch)
    info = _tracker_info()
    backend.config.settings.trackers.by_selection = lambda: {
        TrackerSelection.AITHER: info,
        TrackerSelection.LST: info,
    }
    _record_titles(backend, monkeypatch)
    monkeypatch.setattr(process_module, "get_prompt_tokens", lambda _t: [])
    text_update = MagicMock()
    (tmp_path / "lst").mkdir()

    backend.process_trackers(
        **_kwargs(
            context,
            tmp_path,
            process_dict={
                "Aither": {"path": tmp_path / "aither" / "release.torrent"},
                "LST": {"path": tmp_path / "lst" / "release.torrent"},
            },
            queued_text_update=text_update,
        ),
        phase=RunPhase.PREPARE,
    )

    said = " ".join(str(call.args[0]) for call in text_update.call_args_list)
    assert "Reusing the NFOs saved with this job" in said
    # the mixed job names which tracker it reused
    assert "Aither" in said


def test_an_unprepared_job_still_prompts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, generating: None
) -> None:
    """The skip must be driven by carried data, not by always being off."""
    context = _context(tmp_path)
    token_prompt = MagicMock(return_value={"prompt_group": "x"})
    backend = _backend(monkeypatch)
    monkeypatch.setattr(
        backend, "generate_tracker_title", lambda **_k: "Generated", raising=False
    )
    monkeypatch.setattr(
        process_module, "get_prompt_tokens", lambda _t: ["prompt_group"]
    )

    backend.process_trackers(
        **_kwargs(context, tmp_path, token_prompt_cb=token_prompt),
        phase=RunPhase.PREPARE,
    )

    token_prompt.assert_called_once()


def test_a_tracker_with_no_template_assigned_still_runs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, generating: None
) -> None:
    """An unassigned template means "no NFO", not "abort the run".

    Generation below already tolerates it -- the NFO simply comes out empty.
    Asking the reader for a template by an empty name does not: that is a
    programmer error to it, and the ValueError used to surface as a bare
    "Failed to process trackers" partway through an archived re-run.
    """
    context = _context(tmp_path)
    backend = _backend(monkeypatch)
    backend.config.settings.trackers.by_selection()[
        TrackerSelection.AITHER
    ].nfo_template = ""
    # the real reader, so this test cannot drift from what it actually raises
    reader = cast(Any, SimpleNamespace(templates={}, load_templates=lambda: {}))
    reader.read_template = MethodType(TemplateSelectorBackEnd.read_template, reader)
    backend.template_selector_be = reader
    monkeypatch.setattr(
        backend, "generate_tracker_title", lambda **_k: "Generated", raising=False
    )
    token_prompt = MagicMock(return_value={})

    backend.process_trackers(
        **_kwargs(context, tmp_path, token_prompt_cb=token_prompt),
        phase=RunPhase.PREPARE,
    )

    assert context.shared_data.tracker_release_data[TrackerSelection.AITHER] == {
        "title": "Generated",
        "nfo": "",
    }
    token_prompt.assert_not_called()


# --------------------------------------------------------------------------
# preparing records what a save needs, and publishes nothing
# --------------------------------------------------------------------------
def test_preparing_never_uploads_or_injects(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The whole point: prepare stops one step short of publishing."""
    context = _context(tmp_path)
    _prepare(context)
    backend = _backend(monkeypatch)
    _record_titles(backend, monkeypatch)
    upload = MagicMock()
    inject = MagicMock()
    monkeypatch.setattr(backend, "_upload_tracker_with_retry", upload, raising=False)
    monkeypatch.setattr(backend, "_inject_with_user_retry", inject, raising=False)

    backend.process_trackers(**_kwargs(context, tmp_path), phase=RunPhase.PREPARE)

    upload.assert_not_called()
    inject.assert_not_called()


def test_preparing_still_writes_the_torrent_and_nfo(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    context = _context(tmp_path)
    _prepare(context)
    backend = _backend(monkeypatch)
    _record_titles(backend, monkeypatch)

    backend.process_trackers(**_kwargs(context, tmp_path), phase=RunPhase.PREPARE)

    assert (tmp_path / "aither" / "release.nfo").is_file()


def test_generation_records_release_data_for_saving(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, generating: None
) -> None:
    """Without this, a save right after a run would still be unprepared."""
    context = _context(tmp_path)
    backend = _backend(monkeypatch)
    monkeypatch.setattr(
        backend, "generate_tracker_title", lambda **_k: "Generated", raising=False
    )
    monkeypatch.setattr(process_module, "get_prompt_tokens", lambda _t: [])

    assert not context.shared_data.tracker_release_data
    backend.process_trackers(**_kwargs(context, tmp_path), phase=RunPhase.PREPARE)

    assert TrackerSelection.AITHER in context.shared_data.tracker_release_data


def test_only_new_trackers_have_their_nfo_generated_in_a_mixed_archive(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, generating: None
) -> None:
    """The two fields separate: every title is rebuilt, only new NFOs are."""
    context = _context(tmp_path)
    _prepare(context)
    context.shared_data.selected_trackers = (
        TrackerSelection.AITHER,
        TrackerSelection.LST,
    )
    backend = _backend(monkeypatch)
    info = _tracker_info()
    backend.config.settings.trackers.by_selection = lambda: {
        TrackerSelection.AITHER: info,
        TrackerSelection.LST: info,
    }
    generated = _record_titles(backend, monkeypatch, value="Generated")
    monkeypatch.setattr(process_module, "get_prompt_tokens", lambda _t: [])
    process_dict = {
        "Aither": {"path": tmp_path / "aither" / "release.torrent"},
        "LST": {"path": tmp_path / "lst" / "release.torrent"},
    }
    (tmp_path / "lst").mkdir()

    backend.process_trackers(
        **_kwargs(
            context,
            tmp_path,
            process_dict=process_dict,
        ),
        phase=RunPhase.PREPARE,
    )

    assert generated == [TrackerSelection.AITHER, TrackerSelection.LST]
    assert context.shared_data.tracker_release_data[TrackerSelection.AITHER] == {
        "title": "Generated",
        "nfo": "frozen nfo body",
    }
    assert context.shared_data.tracker_release_data[TrackerSelection.LST] == {
        "title": "Generated",
        "nfo": "generated nfo",
    }


def test_a_carried_archive_prepares_without_the_original_media(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, generating: None
) -> None:
    context = _context(tmp_path)
    context.media_input.input_kind = "file"
    context.media_input.require_input_path().unlink()
    backend = _backend(monkeypatch)
    _record_titles(backend, monkeypatch, value="Generated")
    monkeypatch.setattr(process_module, "get_prompt_tokens", lambda _t: [])

    backend.process_trackers(
        **_kwargs(context, tmp_path),
        phase=RunPhase.PREPARE,
    )

    assert TrackerSelection.AITHER in context.shared_data.tracker_release_data


def test_a_prepared_tracker_rebuilds_its_title_without_the_original_media(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A queued job may run long after the media was moved or deleted.

    Rebuilding titles is the one thing a prepared tracker now reaches that
    it previously skipped, so the surrounding path must not need the file.
    It does not: `require_input_path` checks only that a path was recorded,
    and `resolve_tracker_title` reads the stem only in its fallback branch.
    """
    context = _context(tmp_path)
    _prepare(context)
    context.media_input.input_kind = "file"
    context.media_input.require_input_path().unlink()
    backend = _backend(monkeypatch)
    rebuilt = _record_titles(backend, monkeypatch)

    backend.process_trackers(**_kwargs(context, tmp_path), phase=RunPhase.PREPARE)

    assert rebuilt == [TrackerSelection.AITHER]
    assert context.shared_data.tracker_release_data[TrackerSelection.AITHER] == {
        "title": "Regenerated",
        "nfo": "frozen nfo body",
    }


def test_generation_records_prompt_answers_for_saving(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, generating: None
) -> None:
    context = _context(tmp_path)
    backend = _backend(monkeypatch)
    monkeypatch.setattr(
        backend, "generate_tracker_title", lambda **_k: "Generated", raising=False
    )
    monkeypatch.setattr(
        process_module, "get_prompt_tokens", lambda _t: ["prompt_group"]
    )

    backend.process_trackers(
        **_kwargs(
            context,
            tmp_path,
            token_prompt_cb=lambda _tokens: {"prompt_group": "answered"},
        ),
        phase=RunPhase.PREPARE,
    )

    assert context.shared_data.prompt_token_answers == {"prompt_group": "answered"}


def test_generation_records_template_fingerprints(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, generating: None
) -> None:
    context = _context(tmp_path)
    backend = _backend(monkeypatch)
    monkeypatch.setattr(
        backend, "generate_tracker_title", lambda **_k: "Generated", raising=False
    )
    monkeypatch.setattr(process_module, "get_prompt_tokens", lambda _t: [])

    backend.process_trackers(**_kwargs(context, tmp_path), phase=RunPhase.PREPARE)

    assert "default" in context.shared_data.template_fingerprints
