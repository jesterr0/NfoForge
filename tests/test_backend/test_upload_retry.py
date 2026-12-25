from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import MagicMock

import pytest
from tenacity.wait import wait_none

import nfoforge.backend.process as process_module
from nfoforge.backend.process import ProcessBackEnd
from nfoforge.backend.upload_retry import (
    RETRY_ATTEMPTS,
    TrackerRunOutcome,
    UploadFailurePhase,
    UploadRetryAction,
)
from nfoforge.config.config import ConfigManager
from nfoforge.config.models import ClaimSwitches
from nfoforge.context.processing_context import ProcessingContext
from nfoforge.enums.media_type import MediaType
from nfoforge.enums.tracker_selection import TrackerSelection
from nfoforge.exceptions import ProcessCancelled, TrackerClientError, TrackerError
from nfoforge.payloads.shared_data import SharedPayload
from nfoforge.plugins.api import (
    PluginDefinition,
    PostUploadOutcome,
    PostUploadRequest,
    PreUploadDecision,
)
from nfoforge.plugins.manager import PluginManager

_CLAIMS_OFF = ClaimSwitches(
    enabled=False,
    edition=False,
    frame_size=False,
    localization=False,
    re_release=False,
    remux=False,
    hybrid=False,
    release_group=False,
)


def _backend() -> ProcessBackEnd:
    backend = object.__new__(ProcessBackEnd)
    backend.config = cast(
        ConfigManager,
        SimpleNamespace(settings=SimpleNamespace(general=SimpleNamespace(timeout=60))),
    )
    return backend


def _kwargs(tmp_path: Path) -> dict[str, Any]:
    return {
        "tracker": TrackerSelection.AITHER,
        "torrent_path": tmp_path / "release.torrent",
        "tracker_health_cache": {},
        "queued_status_update": MagicMock(),
        "queued_text_update": MagicMock(),
        "caught_error": MagicMock(),
    }


def test_transient_upload_failure_is_retried_automatically(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(process_module, "ensure_tracker_health", lambda **_kwargs: None)
    monkeypatch.setattr(
        process_module, "wait_exponential", lambda **_kwargs: wait_none()
    )
    upload = MagicMock(
        side_effect=[TrackerError("temporary timeout", retryable=True), True]
    )
    kwargs = _kwargs(tmp_path)

    result, skipped = _backend()._upload_tracker_with_retry(
        upload_request=upload,
        upload_retry_cb=None,
        **kwargs,
    )

    assert result is True
    assert skipped is False
    assert upload.call_count == 2
    kwargs["queued_status_update"].assert_called_once()


def test_permanent_failure_can_be_skipped(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(process_module, "ensure_tracker_health", lambda **_kwargs: None)
    upload = MagicMock(side_effect=TrackerError("invalid API key", retryable=False))
    callback = MagicMock(return_value=UploadRetryAction.SKIP)
    kwargs = _kwargs(tmp_path)

    result, skipped = _backend()._upload_tracker_with_retry(
        upload_request=upload,
        upload_retry_cb=callback,
        **kwargs,
    )

    assert result is None
    assert skipped is True
    callback.assert_called_once()
    failure = callback.call_args.args[0]
    assert failure.phase is UploadFailurePhase.UPLOAD
    assert failure.attempt == 1
    assert upload.call_count == 1


def test_a_later_clean_failure_does_not_make_a_landed_upload_safe(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The first attempt may be on the tracker, whatever the second one did."""
    monkeypatch.setattr(process_module, "ensure_tracker_health", lambda **_kwargs: None)
    upload = MagicMock(
        side_effect=[
            TrackerError("read timed out", retryable=True, server_accepted=True),
            TrackerError("invalid API key", retryable=False),
        ]
    )
    callback = MagicMock(side_effect=[UploadRetryAction.RETRY, UploadRetryAction.SKIP])
    outcomes: list[TrackerRunOutcome] = []

    _backend()._upload_tracker_with_retry(
        upload_request=upload,
        upload_retry_cb=callback,
        record_outcome=outcomes.append,
        **_kwargs(tmp_path),
    )

    assert callback.call_args.args[0].server_accepted
    assert outcomes == [TrackerRunOutcome.MAY_HAVE_UPLOADED]


def test_upload_failure_message_has_credentials_scrubbed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Deleting the ``scrub_secrets()`` call must be caught by a test, not
    just by review: drive the real failure path with a message containing a
    tracker API token and assert it never reaches the callback."""
    monkeypatch.setattr(process_module, "ensure_tracker_health", lambda **_kwargs: None)
    upload = MagicMock(
        side_effect=TrackerError(
            "Failed to upload: /api/torrents/upload?api_token=SECRETKEY123",
            retryable=False,
        )
    )
    callback = MagicMock(return_value=UploadRetryAction.SKIP)
    kwargs = _kwargs(tmp_path)

    _backend()._upload_tracker_with_retry(
        upload_request=upload,
        upload_retry_cb=callback,
        **kwargs,
    )

    callback.assert_called_once()
    failure = callback.call_args.args[0]
    assert "SECRETKEY123" not in failure.message
    assert "api_token=[redacted]" in failure.message
    caught_error = kwargs["caught_error"]
    caught_error.emit.assert_called_once()
    assert "SECRETKEY123" not in caught_error.emit.call_args.args[0]


def test_download_phase_skip_is_reported_as_kept_not_skipped(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A DOWNLOAD-phase failure means the upload already succeeded; only
    fetching the tracker's copy of the torrent failed. Choosing SKIP there
    must not be reported the same way as a genuine skip, or a user reading
    the status afterwards could mistakenly re-upload by hand."""
    monkeypatch.setattr(process_module, "ensure_tracker_health", lambda **_kwargs: None)
    upload = MagicMock(
        side_effect=TrackerError(
            "Failed to download torrent from Aither: connection reset",
            retryable=True,
            server_accepted=True,
            phase="download",
        )
    )
    callback = MagicMock(return_value=UploadRetryAction.SKIP)
    status_update = MagicMock()
    text_update = MagicMock()
    kwargs = _kwargs(tmp_path)
    kwargs["queued_status_update"] = status_update
    kwargs["queued_text_update"] = text_update

    result, skipped = _backend()._upload_tracker_with_retry(
        upload_request=upload,
        upload_retry_cb=callback,
        **kwargs,
    )

    assert result is None
    assert skipped is True
    failure = callback.call_args.args[0]
    assert failure.phase is UploadFailurePhase.DOWNLOAD

    final_status_calls = [call.args for call in status_update.call_args_list]
    assert (str(TrackerSelection.AITHER), "⏭ Skipped") not in final_status_calls
    assert (
        str(TrackerSelection.AITHER),
        "⚠️ Uploaded - tracker torrent not downloaded",
    ) in final_status_calls

    final_text_calls = "".join(call.args[0] for call in text_update.call_args_list)
    assert "skipped upload" not in final_text_calls.lower()
    assert "upload succeeded" in final_text_calls.lower()


def test_cancel_decision_stops_processing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(process_module, "ensure_tracker_health", lambda **_kwargs: None)
    upload = MagicMock(side_effect=TrackerError("tracker unavailable", retryable=False))
    kwargs = _kwargs(tmp_path)

    with pytest.raises(ProcessCancelled):
        _backend()._upload_tracker_with_retry(
            upload_request=upload,
            upload_retry_cb=lambda _failure: UploadRetryAction.CANCEL,
            **kwargs,
        )

    assert upload.call_count == 1


def test_user_retry_runs_the_upload_again(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A RETRY decision restarts the whole attempt budget and can succeed."""
    monkeypatch.setattr(process_module, "ensure_tracker_health", lambda **_kwargs: None)
    upload = MagicMock(
        side_effect=[TrackerError("invalid API key", retryable=False), True]
    )
    callback = MagicMock(return_value=UploadRetryAction.RETRY)
    kwargs = _kwargs(tmp_path)

    result, skipped = _backend()._upload_tracker_with_retry(
        upload_request=upload,
        upload_retry_cb=callback,
        **kwargs,
    )

    assert result is True
    assert skipped is False
    assert upload.call_count == 2
    callback.assert_called_once()


def test_automatic_attempts_are_exhausted_before_prompting(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """Retryable failures use the full automatic budget, then reach the user."""
    monkeypatch.setattr(process_module, "ensure_tracker_health", lambda **_kwargs: None)
    monkeypatch.setattr(
        process_module, "wait_exponential", lambda **_kwargs: wait_none()
    )
    upload = MagicMock(side_effect=TrackerError("temporary timeout", retryable=True))
    callback = MagicMock(return_value=UploadRetryAction.SKIP)
    kwargs = _kwargs(tmp_path)

    result, skipped = _backend()._upload_tracker_with_retry(
        upload_request=upload,
        upload_retry_cb=callback,
        **kwargs,
    )

    assert result is None
    assert skipped is True
    assert upload.call_count == RETRY_ATTEMPTS
    failure = callback.call_args.args[0]
    assert failure.attempt == RETRY_ATTEMPTS


def test_server_accepted_failure_prompts_on_the_first_attempt(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A possibly-accepted upload must reach the user without a silent re-POST."""
    monkeypatch.setattr(process_module, "ensure_tracker_health", lambda **_kwargs: None)
    upload = MagicMock(
        side_effect=TrackerError("read timed out", retryable=True, server_accepted=True)
    )
    callback = MagicMock(return_value=UploadRetryAction.SKIP)
    kwargs = _kwargs(tmp_path)

    result, skipped = _backend()._upload_tracker_with_retry(
        upload_request=upload,
        upload_retry_cb=callback,
        **kwargs,
    )

    assert result is None
    assert skipped is True
    assert upload.call_count == 1
    failure = callback.call_args.args[0]
    assert failure.server_accepted is True


def test_injection_retry_prompts_and_succeeds(tmp_path: Path) -> None:
    """Injection failures are transient and carry no duplicate risk."""
    backend = _backend()
    inject = MagicMock(side_effect=[TrackerClientError("client offline"), None])
    backend._handle_injection = inject  # type: ignore[method-assign]
    callback = MagicMock(return_value=UploadRetryAction.RETRY)

    injected, injection_error = backend._inject_with_user_retry(
        tracker=TrackerSelection.AITHER,
        tracker_name="Aither",
        torrent_path=tmp_path / "release.torrent",
        file_input=tmp_path / "release.mkv",
        queued_text_update=MagicMock(),
        queued_status_update=MagicMock(),
        caught_error=MagicMock(),
        upload_retry_cb=callback,
    )

    assert injected is True
    assert injection_error is None
    assert inject.call_count == 2
    failure = callback.call_args.args[0]
    assert failure.phase is UploadFailurePhase.INJECTION
    assert failure.server_accepted is False


def test_injection_failure_without_callback_is_reported_once(tmp_path: Path) -> None:
    backend = _backend()
    backend._handle_injection = MagicMock(  # type: ignore[method-assign]
        side_effect=TrackerClientError("client offline")
    )
    status_update = MagicMock()

    injected, injection_error = backend._inject_with_user_retry(
        tracker=TrackerSelection.AITHER,
        tracker_name="Aither",
        torrent_path=tmp_path / "release.torrent",
        file_input=tmp_path / "release.mkv",
        queued_text_update=MagicMock(),
        queued_status_update=status_update,
        caught_error=MagicMock(),
        upload_retry_cb=None,
    )

    assert injected is False
    assert injection_error is not None


def test_injection_status_text_scrubs_credentials_without_callback(
    tmp_path: Path,
) -> None:
    """rTorrent embeds credentials as userinfo in its host URI, and
    RTorrentClient.inject_torrent has no exception handling of its own, so
    an xmlrpc.client.ProtocolError carrying the full netloc can reach this
    status line."""
    backend = _backend()
    backend._handle_injection = MagicMock(  # type: ignore[method-assign]
        side_effect=TrackerClientError(
            "<ProtocolError for https://user:hunter2@host.example/rpc: "
            "500 Internal Server Error>"
        )
    )
    status_update = MagicMock()
    caught_error = MagicMock()

    injected, injection_error = backend._inject_with_user_retry(
        tracker=TrackerSelection.AITHER,
        tracker_name="Aither",
        torrent_path=tmp_path / "release.torrent",
        file_input=tmp_path / "release.mkv",
        queued_text_update=MagicMock(),
        queued_status_update=status_update,
        caught_error=caught_error,
        upload_retry_cb=None,
    )

    assert injected is False
    assert injection_error is not None
    assert "hunter2" not in injection_error
    status_text = status_update.call_args.args[1]
    assert "hunter2" not in status_text
    caught_error.emit.assert_called_once()
    assert "hunter2" not in caught_error.emit.call_args.args[0]


def test_injection_status_and_message_scrub_credentials_after_skip(
    tmp_path: Path,
) -> None:
    backend = _backend()
    backend._handle_injection = MagicMock(  # type: ignore[method-assign]
        side_effect=TrackerClientError(
            "<ProtocolError for https://user:hunter2@host.example/rpc: "
            "500 Internal Server Error>"
        )
    )
    callback = MagicMock(return_value=UploadRetryAction.SKIP)
    status_update = MagicMock()

    injected, injection_error = backend._inject_with_user_retry(
        tracker=TrackerSelection.AITHER,
        tracker_name="Aither",
        torrent_path=tmp_path / "release.torrent",
        file_input=tmp_path / "release.mkv",
        queued_text_update=MagicMock(),
        queued_status_update=status_update,
        caught_error=MagicMock(),
        upload_retry_cb=callback,
    )

    assert injected is False
    assert injection_error is not None
    assert "hunter2" not in injection_error
    failure = callback.call_args.args[0]
    assert "hunter2" not in failure.message
    final_status_text = status_update.call_args.args[1]
    assert "hunter2" not in final_status_text


def test_injection_cancel_marks_remaining_trackers_and_disconnects(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """A CANCEL decision at an injection prompt must run the same cleanup as
    a CANCEL decision at an upload prompt: mark the remaining trackers
    cancelled and disconnect the torrent clients.

    This exercises the real `process_trackers` loop (not
    `_inject_with_user_retry` in isolation) because the defect this guards
    against was in how the two call sites did, or did not, share the
    surrounding `try`/`except ProcessCancelled` handler: a `ProcessCancelled`
    raised from injection used to escape `process_trackers` entirely,
    skipping both the per-tracker cancellation status updates and
    `disconnect_from_clients()`.
    """
    monkeypatch.setattr(process_module, "ensure_tracker_health", lambda **_kwargs: None)
    monkeypatch.setattr(process_module, "content_size", lambda _path: 1024)
    monkeypatch.setattr(
        process_module, "generate_torrent", lambda **_kwargs: MagicMock()
    )
    monkeypatch.setattr(process_module, "clone_torrent", lambda **_kwargs: MagicMock())
    monkeypatch.setattr(
        process_module,
        "write_torrent",
        lambda *_a, **_kwargs: tmp_path / "written.torrent",
    )
    monkeypatch.setattr(
        process_module,
        "build_series_release_info",
        lambda *_a, **_kwargs: MagicMock(),
    )

    tracker_info = SimpleNamespace(upload_enabled=True, nfo_template=None)
    backend = object.__new__(ProcessBackEnd)
    backend.config = cast(
        ConfigManager,
        SimpleNamespace(
            settings=SimpleNamespace(
                general=SimpleNamespace(
                    timeout=60,
                    enable_plugins=False,
                ),
                trackers=SimpleNamespace(
                    by_selection=lambda: {
                        TrackerSelection.AITHER: tracker_info,
                        TrackerSelection.BEYOND_HD: tracker_info,
                    }
                ),
                # Stage 1 seeding reads the claim switches for the run's
                # media type; off means it detects nothing, which keeps these
                # tests about retry behaviour.
                movie=SimpleNamespace(claims=_CLAIMS_OFF),
                user_tokens=SimpleNamespace(tokens={}),
                dependencies=SimpleNamespace(mkbrr=None, enable_mkbrr=False),
                torrent_clients=SimpleNamespace(
                    qbittorrent=SimpleNamespace(enabled=False)
                ),
            )
        ),
    )
    backend.template_selector_be = SimpleNamespace(
        load_templates=lambda: None, read_template=lambda name=None: None
    )
    backend.handle_images_for_trackers = MagicMock(return_value={})  # type: ignore[method-assign]
    backend.generate_tracker_title = MagicMock(return_value=None)  # type: ignore[method-assign]
    backend.upload = MagicMock(return_value=True)  # type: ignore[method-assign]
    backend._handle_injection = MagicMock(  # type: ignore[method-assign]
        side_effect=TrackerClientError("client offline")
    )
    backend.upload_overrides = {}
    backend.disconnect_from_clients = MagicMock()  # type: ignore[method-assign]
    # These tests are about the upload lifecycle, not about titles. The
    # context here is a stub with no metadata, which a tracker's hardcoded
    # rules now refuse rather than quietly turning into a filename -- so the
    # title is supplied the same way the upload itself is.
    backend.generate_tracker_title = MagicMock(  # type: ignore[method-assign]
        return_value="Example Release 2026 1080p BluRay x264-GRP"
    )

    context = cast(
        ProcessingContext,
        SimpleNamespace(
            media_input=SimpleNamespace(
                require_input_path=lambda: tmp_path / "media.mkv",
                require_working_dir=lambda: tmp_path,
                # Stage 1 runs for any path that reaches processing, so the
                # stub carries what it reads.
                file_list=[tmp_path / "media.mkv"],
                media_type=MediaType.MOVIE,
            ),
            shared_data=SharedPayload(),
            custom_edition_info=(),
        ),
    )
    process_dict = {
        "Aither": {"path": tmp_path / "aither.torrent"},
        "BeyondHD": {"path": tmp_path / "beyondhd.torrent"},
    }
    status_updates: list[tuple[str, str]] = []

    with pytest.raises(ProcessCancelled):
        backend.process_trackers(
            process_dict=process_dict,
            queued_status_update=lambda tracker, status: status_updates.append(
                (tracker, status)
            ),
            queued_text_update=MagicMock(),
            queued_text_update_replace_last_line=MagicMock(),
            progress_bar_cb=MagicMock(),
            caught_error=MagicMock(),
            context=context,
            upload_retry_cb=lambda _failure: UploadRetryAction.CANCEL,
        )

    backend.disconnect_from_clients.assert_called_once()
    assert ("Aither", "⏹ Cancelled") in status_updates


def _patch_torrent_pipeline(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr(process_module, "ensure_tracker_health", lambda **_kwargs: None)
    monkeypatch.setattr(process_module, "content_size", lambda _path: 1024)
    monkeypatch.setattr(
        process_module, "generate_torrent", lambda **_kwargs: MagicMock()
    )
    monkeypatch.setattr(process_module, "clone_torrent", lambda **_kwargs: MagicMock())
    monkeypatch.setattr(
        process_module,
        "write_torrent",
        lambda *_a, **_kwargs: tmp_path / "written.torrent",
    )
    monkeypatch.setattr(
        process_module,
        "build_series_release_info",
        lambda *_a, **_kwargs: MagicMock(),
    )


def _process_trackers_backend(
    *,
    upload_return: object = True,
    injection_side_effect: Exception | None = None,
    skip_via_pre_upload: bool = False,
) -> tuple[ProcessBackEnd, list[PostUploadRequest]]:
    """Build a `ProcessBackEnd` wired for a real `process_trackers()` run,
    with a post-upload plugin registered that records every request it sees.
    """
    received: list[PostUploadRequest] = []

    def notify(request: PostUploadRequest) -> None:
        received.append(request)

    plugin_manager = PluginManager()
    plugin_manager.register(
        "test.notify",
        PluginDefinition(
            display_name="test.notify", version="1.0.0", post_upload=notify
        ),
        "test",
    )
    pre_upload_plugin_id = ""
    if skip_via_pre_upload:
        from nfoforge.plugins.api import PreUploadRequest

        def skip(request: PreUploadRequest) -> PreUploadDecision:
            return PreUploadDecision.SKIP

        plugin_manager.register(
            "test.skip",
            PluginDefinition(
                display_name="test.skip", version="1.0.0", pre_upload=skip
            ),
            "test",
        )
        pre_upload_plugin_id = "test.skip"

    tracker_info = SimpleNamespace(upload_enabled=True, nfo_template=None)
    backend = object.__new__(ProcessBackEnd)
    backend.config = cast(
        ConfigManager,
        SimpleNamespace(
            settings=SimpleNamespace(
                general=SimpleNamespace(
                    timeout=60,
                    enable_plugins=True,
                ),
                trackers=SimpleNamespace(
                    by_selection=lambda: {TrackerSelection.AITHER: tracker_info}
                ),
                plugins=SimpleNamespace(
                    pre_upload=pre_upload_plugin_id,
                    post_upload="test.notify",
                    token_replacer="",
                ),
                # Stage 1 seeding reads the claim switches for the run's
                # media type; off means it detects nothing, which keeps these
                # tests about retry behaviour.
                movie=SimpleNamespace(claims=_CLAIMS_OFF),
                user_tokens=SimpleNamespace(tokens={}),
                dependencies=SimpleNamespace(mkbrr=None, enable_mkbrr=False),
                torrent_clients=SimpleNamespace(
                    qbittorrent=SimpleNamespace(enabled=False)
                ),
            ),
            plugin_manager=plugin_manager,
        ),
    )
    backend.template_selector_be = SimpleNamespace(
        load_templates=lambda: None, read_template=lambda name=None: None
    )
    backend.handle_images_for_trackers = MagicMock(return_value={})  # type: ignore[method-assign]
    backend.generate_tracker_title = MagicMock(return_value=None)  # type: ignore[method-assign]
    backend.upload = MagicMock(return_value=upload_return)  # type: ignore[method-assign]
    backend.progress_bar_cb = None
    if injection_side_effect is not None:
        backend._handle_injection = MagicMock(  # type: ignore[method-assign]
            side_effect=injection_side_effect
        )
    else:
        backend._handle_injection = MagicMock(return_value=None)  # type: ignore[method-assign]
    backend.upload_overrides = {}
    backend.disconnect_from_clients = MagicMock()  # type: ignore[method-assign]
    # These tests are about the upload lifecycle, not about titles. The
    # context here is a stub with no metadata, which a tracker's hardcoded
    # rules now refuse rather than quietly turning into a filename -- so the
    # title is supplied the same way the upload itself is.
    backend.generate_tracker_title = MagicMock(  # type: ignore[method-assign]
        return_value="Example Release 2026 1080p BluRay x264-GRP"
    )
    return backend, received


def _run_process_trackers(
    backend: ProcessBackEnd,
    tmp_path: Path,
    *,
    upload_retry_cb: object = None,
    run_outcome_cb: Any = None,
) -> None:
    context = cast(
        ProcessingContext,
        SimpleNamespace(
            media_input=SimpleNamespace(
                require_input_path=lambda: tmp_path / "media.mkv",
                require_working_dir=lambda: tmp_path,
                # Stage 1 runs for any path that reaches processing, so the
                # stub carries what it reads.
                file_list=[tmp_path / "media.mkv"],
                media_type=MediaType.MOVIE,
            ),
            shared_data=SharedPayload(),
            custom_edition_info=(),
        ),
    )
    process_dict = {"Aither": {"path": tmp_path / "aither.torrent"}}
    backend.process_trackers(
        process_dict=process_dict,
        queued_status_update=lambda _tracker, _status: None,
        queued_text_update=MagicMock(),
        queued_text_update_replace_last_line=MagicMock(),
        progress_bar_cb=MagicMock(),
        caught_error=MagicMock(),
        context=context,
        upload_retry_cb=upload_retry_cb,  # type: ignore[arg-type]
        run_outcome_cb=run_outcome_cb,
    )


@pytest.mark.parametrize("plugin", [False, True])
@pytest.mark.parametrize(
    ("profile", "said", "uploads"),
    [(True, False, False), (False, True, True), (False, None, False)],
)
def test_a_run_says_whether_it_uploads_over_the_profile(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    profile: bool,
    said: bool | None,
    uploads: bool,
    plugin: bool,
) -> None:
    _patch_torrent_pipeline(monkeypatch, tmp_path)
    backend, _received = _process_trackers_backend()
    aither = TrackerSelection.AITHER
    backend.config.settings.trackers.by_selection()[aither].upload_enabled = profile
    if said is not None:
        backend.upload_overrides = {aither: said}
    if plugin:
        # one that has nothing against it
        backend._run_pre_upload_plugin = MagicMock(  # type: ignore[method-assign]
            return_value=(PreUploadDecision.CONTINUE, None)
        )
    outcomes = []
    _run_process_trackers(
        backend, tmp_path, run_outcome_cb=lambda *given: outcomes.append(given)
    )
    assert cast(MagicMock, backend.upload).called is uploads
    assert cast(MagicMock, backend._handle_injection).called is uploads
    wanted = (
        TrackerRunOutcome.UPLOADED if uploads else TrackerRunOutcome.UPLOAD_DISABLED
    )
    assert outcomes[-1] == (aither, wanted)


def test_post_upload_plugin_fires_success_on_full_cycle(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _patch_torrent_pipeline(monkeypatch, tmp_path)
    backend, received = _process_trackers_backend()

    _run_process_trackers(backend, tmp_path)

    assert len(received) == 1
    assert received[0].outcome is PostUploadOutcome.SUCCESS
    assert received[0].error is None


def test_post_upload_plugin_fires_injection_failed_with_scrubbed_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _patch_torrent_pipeline(monkeypatch, tmp_path)
    backend, received = _process_trackers_backend(
        injection_side_effect=TrackerClientError("client offline, token=SECRET123")
    )

    _run_process_trackers(backend, tmp_path)

    assert len(received) == 1
    assert received[0].outcome is PostUploadOutcome.INJECTION_FAILED
    assert received[0].error is not None
    assert "SECRET123" not in received[0].error


def test_post_upload_plugin_fires_upload_failed_on_falsy_result(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _patch_torrent_pipeline(monkeypatch, tmp_path)
    backend, received = _process_trackers_backend(upload_return=False)

    _run_process_trackers(backend, tmp_path, upload_retry_cb=None)

    assert len(received) == 1
    assert received[0].outcome is PostUploadOutcome.UPLOAD_FAILED


def test_post_upload_plugin_fires_skipped_when_pre_upload_plugin_skips(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _patch_torrent_pipeline(monkeypatch, tmp_path)
    backend, received = _process_trackers_backend(skip_via_pre_upload=True)

    _run_process_trackers(backend, tmp_path)

    assert len(received) == 1
    assert received[0].outcome is PostUploadOutcome.SKIPPED


def test_post_upload_plugin_does_not_fire_for_a_disabled_tracker(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _patch_torrent_pipeline(monkeypatch, tmp_path)
    backend, received = _process_trackers_backend()
    backend.config.settings.trackers.by_selection = lambda: {  # type: ignore[method-assign]
        TrackerSelection.AITHER: SimpleNamespace(
            upload_enabled=False, nfo_template=None
        )
    }

    _run_process_trackers(backend, tmp_path)

    assert received == []
