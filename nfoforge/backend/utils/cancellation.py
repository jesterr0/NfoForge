"""Cancelling a run at once: its programs are killed and its requests left.

The run's thread holds a `Cancellation` (`use`), and the work it does looks it
up here, so nothing has to pass it along. Work outside a run, the command line
included, has none, and everything here then does nothing special.

A request that was sent to a tracker cannot be taken back. `run_upload` makes
sure that none is sent after the cancel, and tells whether one was before it.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Coroutine, Generator
from contextlib import contextmanager
from contextvars import ContextVar, copy_context
import subprocess
import threading
import time
from typing import Any

import psutil

from nfoforge.exceptions import ProcessCancelled

CANCELLED = "The upload was cancelled"

_POLL = 0.1
_GRACE = 5.0
"""How long a request that is under way when the run is cancelled still gets
to answer: most do, and then it is known whether the tracker has the release."""


class Cancellation:
    def __init__(self) -> None:
        self._event = threading.Event()
        self._lock = threading.Lock()
        self._processes: list[subprocess.Popen[Any]] = []

    @property
    def cancelled(self) -> bool:
        return self._event.is_set()

    def cancel(self) -> None:
        with self._lock:
            self._event.set()
            processes, self._processes = self._processes, []
        for process in processes:
            kill_tree(process)

    def track(self, process: subprocess.Popen[Any]) -> None:
        """Kill `process` when the run is cancelled, or now if it was."""
        with self._lock:
            if not self.cancelled:
                self._processes = [p for p in self._processes if p.poll() is None]
                self._processes.append(process)
                return
        kill_tree(process)

    def wait(self, seconds: float) -> bool:
        """Wait, but no longer than until the cancel. Returns whether it was."""
        return self._event.wait(seconds)


class UploadCancelled(ProcessCancelled):
    """An upload to a tracker that was cancelled."""

    def __init__(self, may_have_landed: bool) -> None:
        super().__init__(CANCELLED)
        self.may_have_landed = may_have_landed


class _Upload:
    """What one upload to a tracker has sent so far."""

    def __init__(self, cancellation: Cancellation) -> None:
        self._cancellation = cancellation
        self._lock = threading.Lock()
        self._closed = False
        self.sent = False
        self.refused = False
        """A request was held back, so the release itself was not sent."""
        self.accepted = False

    def sending(self) -> None:
        with self._lock:
            if self.accepted:
                return
            if self._closed or self._cancellation.cancelled:
                self.refused = True
                raise UploadCancelled(False)
            self.sent = True

    def close(self) -> bool:
        """Send nothing more. Returns whether the tracker may have it."""
        with self._lock:
            self._closed = True
            return self.accepted or (self.sent and not self.refused)


_current: ContextVar[Cancellation | None] = ContextVar("cancellation", default=None)
_upload: ContextVar[_Upload | None] = ContextVar("cancellable_upload", default=None)


@contextmanager
def use(cancellation: Cancellation) -> Generator[None]:
    """Have what this thread does be cancelled by `cancellation`."""
    token = _current.set(cancellation)
    try:
        yield
    finally:
        _current.reset(token)


def cancelled() -> bool:
    current = _current.get()
    return current is not None and current.cancelled


def raise_if_cancelled() -> None:
    if cancelled():
        raise ProcessCancelled(CANCELLED)


def sleep(seconds: float) -> None:
    """`time.sleep`, cut short by the cancel."""
    current = _current.get()
    if current is None:
        time.sleep(seconds)
    elif current.wait(seconds):
        raise ProcessCancelled(CANCELLED)


# -- programs ----------------------------------------------------------------
def kill_tree(process: subprocess.Popen[Any]) -> None:
    """Kill `process` and what it started: a child left alive would keep its
    output open, and whoever reads that waiting."""
    if process.poll() is not None:
        return
    try:
        children = psutil.Process(process.pid).children(recursive=True)
    except psutil.Error:
        children = []
    try:
        process.kill()
    except OSError:
        pass  # it ended by itself just now
    for child in children:
        try:
            child.kill()
        except psutil.Error:
            pass


def track(process: subprocess.Popen[Any]) -> None:
    """Have the cancel kill `process`."""
    current = _current.get()
    if current is not None:
        current.track(process)


def run(command: list[str], **options: Any) -> subprocess.CompletedProcess[Any]:
    """`subprocess.run`, killed by the cancel, which then raises. Takes no
    `input` or `check`."""
    if _current.get() is None:
        return subprocess.run(command, check=False, **options)  # noqa: S603 - the caller's list argv, no shell
    raise_if_cancelled()
    timeout = options.pop("timeout", None)
    if options.pop("capture_output", False):
        options |= {"stdout": subprocess.PIPE, "stderr": subprocess.PIPE}
    with subprocess.Popen(command, **options) as process:  # noqa: S603 - the caller's list argv, no shell
        track(process)
        try:
            out, err = process.communicate(timeout=timeout)
        except BaseException:
            kill_tree(process)
            raise
    raise_if_cancelled()
    return subprocess.CompletedProcess(command, process.returncode, out, err)


# -- requests ----------------------------------------------------------------
async def until_cancelled[T](work: Coroutine[Any, Any, T]) -> T:
    """Await `work`, and drop it at the cancel."""
    current = _current.get()
    if current is None:
        return await work
    task = asyncio.ensure_future(work)
    while not task.done():
        if current.cancelled:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            raise ProcessCancelled(CANCELLED)
        await asyncio.wait({task}, timeout=_POLL)
    return task.result()


def sending() -> None:
    """Called before each request that changes something at its server. In a
    tracker upload that was cancelled it raises, so the request is not sent."""
    if (upload := _upload.get()) is not None:
        upload.sending()


def accepted() -> None:
    """The tracker has the release. What still belongs to it, such as fetching
    its torrent, is finished whether or not the run is cancelled."""
    if (upload := _upload.get()) is not None:
        upload.accepted = True


def run_upload[T](work: Callable[[], T], grace: float = _GRACE) -> T:
    """Run one upload to a tracker, and stop waiting for it at the cancel.

    Raises UploadCancelled then, unless the tracker took the release: that is
    returned as ever, so that it still reaches the torrent client.
    """
    current = _current.get()
    if current is None:
        return work()
    raise_if_cancelled()
    upload = _Upload(current)
    done = threading.Event()
    results: list[T] = []
    errors: list[BaseException] = []

    def go() -> None:
        _upload.set(upload)
        try:
            results.append(work())
        except BaseException as error:
            errors.append(error)
        finally:
            done.set()

    threading.Thread(
        target=copy_context().run, args=(go,), name="nfoforge-upload", daemon=True
    ).start()
    while not done.wait(_POLL):
        if not current.cancelled:
            continue
        # one that sent nothing has nothing to wait for
        end = time.monotonic() + (grace if upload.sent else 0)
        while not done.is_set() and (upload.accepted or time.monotonic() < end):
            done.wait(_POLL)
        break
    if done.is_set():
        if results:
            return results[0]
        if not current.cancelled:
            raise errors[0]
        # what the tracker answered says more than that something was sent
        landed = getattr(errors[0], "server_accepted", None)
        may_have = upload.close()
        raise UploadCancelled(
            upload.accepted or (may_have if landed is None else bool(landed))
        ) from errors[0]
    raise UploadCancelled(upload.close())
