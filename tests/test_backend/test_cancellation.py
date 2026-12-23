"""Cancelling a run at once: its programs, its requests, and what is said of each
tracker afterwards."""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Iterator
from pathlib import Path
import subprocess
import sys
import threading
import time
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import niquests
import psutil
import pytest

from nfoforge.backend import process as process_module
from nfoforge.backend.process import ProcessBackEnd
from nfoforge.backend.torrents import generate_torrent
from nfoforge.backend.trackers import speedapp as speedapp_module
from nfoforge.backend.trackers.speedapp import SpeedApp
from nfoforge.backend.upload_retry import TrackerRunOutcome
from nfoforge.backend.utils import cancellation
from nfoforge.backend.utils.cancellation import Cancellation, UploadCancelled
from nfoforge.backend.utils.http_client import new_http_session
from nfoforge.backend.utils.subprocess_flags import get_subprocess_creation_flags
from nfoforge.enums.tracker_selection import TrackerSelection
from nfoforge.exceptions import ProcessCancelled, TrackerError

SLEEPER = [sys.executable, "-c", "import time; time.sleep(60)"]
PARENT = [
    sys.executable,
    "-c",
    "import subprocess, sys, time\n"
    "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
    "print(child.pid, flush=True)\n"
    "time.sleep(60)",
]


@pytest.fixture
def current() -> Iterator[Cancellation]:
    cancel = Cancellation()
    with cancellation.use(cancel):
        yield cancel


def _soon(cancel: Cancellation, when: Callable[[], bool] = lambda: True) -> None:
    """Cancel from another thread, as the page does, once `when` holds."""

    def go() -> None:
        time.sleep(0.1)
        while not when():
            time.sleep(0.01)
        cancel.cancel()

    threading.Thread(target=go, daemon=True).start()


# -- programs ----------------------------------------------------------------
def test_a_program_and_what_it_started_are_killed(current: Cancellation) -> None:
    with subprocess.Popen(  # noqa: S603 - this test's own Python
        PARENT,
        stdout=subprocess.PIPE,
        text=True,
        creationflags=get_subprocess_creation_flags(),
    ) as process:
        cancellation.track(process)
        assert process.stdout
        child = psutil.Process(int(process.stdout.readline()))
        current.cancel()
        assert process.stdout.read() == ""  # nobody holds it open any more
        process.wait(10)
    child.wait(10)
    assert not child.is_running()


def test_a_program_is_not_waited_for(current: Cancellation) -> None:
    _soon(current)
    began = time.monotonic()
    with pytest.raises(ProcessCancelled):
        cancellation.run(
            SLEEPER,
            capture_output=True,
            timeout=50,
            creationflags=get_subprocess_creation_flags(),
        )
    assert time.monotonic() - began < 20
    with pytest.raises(ProcessCancelled):  # and no other is started
        cancellation.run(["no such program"])


def test_a_program_that_starts_during_the_cancel_is_killed(
    current: Cancellation,
) -> None:
    current.cancel()
    process = subprocess.Popen(  # noqa: S603 - this test's own Python
        SLEEPER, creationflags=get_subprocess_creation_flags()
    )
    cancellation.track(process)
    process.wait(10)


def test_a_program_that_ends_by_itself_is_as_ever(current: Cancellation) -> None:
    done = cancellation.run(
        [sys.executable, "-c", "print('hi')"],
        capture_output=True,
        text=True,
        timeout=50,
        creationflags=get_subprocess_creation_flags(),
    )
    assert (done.returncode, done.stdout.strip()) == (0, "hi")


def test_the_built_in_hasher_stops(current: Cancellation, tmp_path: Path) -> None:
    media = tmp_path / "Movie.mkv"
    media.write_bytes(b"x" * 2**20)
    current.cancel()
    seen = MagicMock()
    with pytest.raises(ProcessCancelled):
        generate_torrent(media, 14, seen)
    seen.assert_not_called()


def test_a_killed_mkbrr_does_not_fall_back_and_leaves_no_file(
    current: Cancellation, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    media, mkbrr = tmp_path / "Movie.mkv", tmp_path / "mkbrr"
    media.write_bytes(b"x")
    mkbrr.touch()
    written: list[Path] = []

    def killed(*, output_path: Path, **_kwargs: Any) -> None:
        output_path.write_bytes(b"half")
        written.append(output_path)
        current.cancel()
        raise RuntimeError("killed")

    fallback = MagicMock()
    monkeypatch.setattr(process_module, "mkbrr_generate_torrent", killed)
    monkeypatch.setattr(process_module, "generate_torrent", fallback)
    backend: Any = object.__new__(ProcessBackEnd)
    backend.config = SimpleNamespace(
        settings=SimpleNamespace(
            dependencies=SimpleNamespace(enable_mkbrr=True, mkbrr=mkbrr)
        )
    )
    backend.mkbrr_torrent_gen_cb = MagicMock()
    with pytest.raises(ProcessCancelled):
        backend._prepare_base_torrent(tmp_path, media, None, MagicMock())
    fallback.assert_not_called()
    assert written and not written[0].exists()


# -- requests ----------------------------------------------------------------
def test_an_image_upload_is_dropped(current: Cancellation) -> None:
    dropped: list[bool] = []

    async def send() -> None:
        try:
            await asyncio.sleep(60)
        except asyncio.CancelledError:
            dropped.append(True)
            raise

    _soon(current)
    with pytest.raises(ProcessCancelled):
        asyncio.run(cancellation.until_cancelled(send()))
    assert dropped == [True]


def test_nothing_is_sent_after_the_cancel(
    current: Cancellation, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent: list[str] = []
    monkeypatch.setattr(
        niquests.Session,
        "request",
        lambda _self, method, *_a, **_k: sent.append(method),
    )
    go, tried = threading.Event(), threading.Event()

    def upload() -> None:
        session = new_http_session()
        session.get("https://tracker.invalid")
        go.wait(10)
        try:
            session.post("https://tracker.invalid")
        finally:
            tried.set()

    _soon(current, lambda: bool(sent))
    with pytest.raises(UploadCancelled) as stopped:
        cancellation.run_upload(upload)
    assert not stopped.value.may_have_landed
    go.set()  # the thread that was left behind carries on, and is held back
    assert tried.wait(10)
    assert sent == ["GET"]


def _sent_and(then: Callable[[], Any], sent: threading.Event) -> Callable[[], Any]:
    def upload() -> Any:
        cancellation.sending()
        sent.set()
        return then()

    return upload


def test_a_request_without_an_answer_may_have_landed(current: Cancellation) -> None:
    sent, never = threading.Event(), threading.Event()
    _soon(current, sent.is_set)
    with pytest.raises(UploadCancelled) as stopped:
        cancellation.run_upload(_sent_and(lambda: never.wait(30), sent), grace=0.2)
    never.set()
    assert stopped.value.may_have_landed


def test_an_answer_that_still_comes_counts(current: Cancellation) -> None:
    sent = threading.Event()

    def answer() -> str:
        while not current.cancelled:
            time.sleep(0.01)
        return "uploaded"

    _soon(current, sent.is_set)
    assert cancellation.run_upload(_sent_and(answer, sent)) == "uploaded"


@pytest.mark.parametrize("landed", [False, True])
def test_a_refusal_that_still_comes_counts(current: Cancellation, landed: bool) -> None:
    sent = threading.Event()

    def refuse() -> None:
        while not current.cancelled:
            time.sleep(0.01)
        raise TrackerError("no", server_accepted=landed)

    _soon(current, sent.is_set)
    with pytest.raises(UploadCancelled) as stopped:
        cancellation.run_upload(_sent_and(refuse, sent))
    assert stopped.value.may_have_landed is landed


def test_what_a_tracker_took_is_finished(current: Cancellation) -> None:
    """Its torrent is fetched, also with a POST, however long that takes."""
    sent = threading.Event()

    def fetch() -> str:
        cancellation.accepted()
        current.cancel()
        time.sleep(0.5)
        cancellation.sending()
        return "torrent"

    assert cancellation.run_upload(_sent_and(fetch, sent), grace=0) == "torrent"


def test_without_a_run_nothing_changes() -> None:
    caller = threading.get_ident()
    assert cancellation.run_upload(threading.get_ident) == caller
    cancellation.sending()
    cancellation.raise_if_cancelled()


# -- one tracker -------------------------------------------------------------
def _upload(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, request: Callable[[], Any]
) -> tuple[list[TrackerRunOutcome], MagicMock]:
    monkeypatch.setattr(process_module, "ensure_tracker_health", lambda **_kwargs: None)
    backend: Any = object.__new__(ProcessBackEnd)
    backend.config = SimpleNamespace(
        settings=SimpleNamespace(general=SimpleNamespace(timeout=60))
    )
    outcomes: list[TrackerRunOutcome] = []
    ask = MagicMock()
    with pytest.raises(ProcessCancelled):
        backend._upload_tracker_with_retry(
            tracker=TrackerSelection.AITHER,
            torrent_path=tmp_path / "release.torrent",
            tracker_health_cache={},
            upload_request=request,
            queued_status_update=MagicMock(),
            queued_text_update=MagicMock(),
            caught_error=MagicMock(),
            upload_retry_cb=ask,
            record_outcome=outcomes.append,
        )
    return outcomes, ask


def test_a_cancelled_wait_does_not_try_again(
    current: Cancellation, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(
        process_module, "wait_exponential", lambda **_kwargs: lambda _state: 50
    )
    tries: list[int] = []

    def refuse() -> None:
        tries.append(1)
        raise TrackerError("busy", retryable=True)

    _soon(current, lambda: bool(tries))
    outcomes, ask = _upload(monkeypatch, tmp_path, refuse)
    assert (len(tries), outcomes) == (1, [TrackerRunOutcome.NOT_ATTEMPTED])
    ask.assert_not_called()


def test_an_upload_left_without_an_answer_is_never_sent_again(
    current: Cancellation, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(
        cancellation.run_upload, "__defaults__", (0.2,)
    )  # the grace period
    sent, never = threading.Event(), threading.Event()
    _soon(current, sent.is_set)
    outcomes, ask = _upload(
        monkeypatch, tmp_path, _sent_and(lambda: never.wait(30), sent)
    )
    never.set()
    assert outcomes == [TrackerRunOutcome.MAY_HAVE_UPLOADED]
    ask.assert_not_called()


def test_speedapp_gives_its_reservation_back(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []

    def request(method: str, url: str, **_kwargs: Any) -> Any:
        calls.append(f"{method} {url.rpartition('/api')[2]}")
        if method == "POST":
            raise UploadCancelled(False)
        return SimpleNamespace(status_code=204)

    monkeypatch.setattr(speedapp_module._SESSION, "request", request)
    with pytest.raises(ProcessCancelled):
        SpeedApp("token", 5)._publish({}, 7)
    assert calls == ["POST /torrent_uploads", "DELETE /reservations/7"]
