"""A newer NfoForge: whether there is one, and putting it in place.

Only the web UI's Windows release replaces itself. The new release is fetched,
compared with the checksum GitHub has for it, unpacked beside the running one and
started once to see that it runs. Then NfoForge ends and NfoForge.exe swaps the
folders before it starts again (scripts/launcher/NfoForge.cs): nothing can be
swapped while it runs. Everywhere else the page links to the release.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
import hashlib
from pathlib import Path
import shutil
import subprocess
import threading
import time
from typing import Any
import zipfile

from nfoforge.backend.update_checker import (
    REQUEST_TIMEOUT_SECONDS,
    Asset,
    Release,
    fetch_release,
    is_newer,
)
from nfoforge.backend.utils.http_client import new_http_session
from nfoforge.logger.nfo_forge_logger import LOG
from nfoforge.version import __version__

CHECK_SECONDS = 12 * 60 * 60
RETRY_SECONDS = 60 * 60
"""After a check that failed."""

ARCHIVE_ROOT = "NfoForge-Web"
UPDATE_DIR = "update"
READY = "ready"
UNDOING = "undoing"
FAILED = "failed.txt"
"""Files in `UPDATE_DIR`, shared with the launcher: `ready` tells it to swap, it
has `undoing` while it takes a swap back, and says why in the last."""

NEEDED = ("NfoForge.exe", "app/portable-release", "runtime/pythonw.exe")


class UpdateError(Exception):
    """The update was not installed; the message says why."""


@dataclass(slots=True)
class Progress:
    step: str = ""
    """What is being done: `downloading`, `checking`, `waiting`, `restarting`."""
    percent: float | None = None
    error: str = ""


def update_ready(root: Path | None) -> bool:
    """Whether the launcher has something to do, or was cut short undoing it."""
    return root is not None and any(
        (root / UPDATE_DIR / name).is_file() for name in (READY, UNDOING)
    )


def web_asset(release: Release) -> Asset | None:
    """The file of `release` that this NfoForge can replace itself with."""
    name = f"{ARCHIVE_ROOT}-{release.version}-windows.zip"
    return next(
        (a for a in release.assets if a.name == name and a.sha256 and a.size), None
    )


def download(asset: Asset, target: Path, said: Callable[[float], None]) -> None:
    digest = hashlib.sha256()
    size = 0
    session = new_http_session()
    try:
        with (
            session.get(
                asset.url, stream=True, timeout=REQUEST_TIMEOUT_SECONDS
            ) as reply,
            open(target, "wb") as sink,
        ):
            if not reply.ok:
                raise UpdateError(f"GitHub answered {reply.status_code}")
            for chunk in reply.iter_content(1024 * 256):
                size += len(chunk)
                if size > asset.size:
                    break
                digest.update(chunk)
                sink.write(chunk)
                said(100 * size / asset.size)
    finally:
        session.close()
    if size != asset.size or digest.hexdigest() != asset.sha256:
        raise UpdateError("The download is not the file that was released")


def unpack(archive: Path, folder: Path) -> None:
    """Make `folder` the new release, tried once. `archive` was checked."""
    beside = folder.parent
    with zipfile.ZipFile(archive) as packed:
        packed.extractall(beside)
    (beside / ARCHIVE_ROOT).rename(folder)
    for name in NEEDED:
        if not (folder / name).is_file():
            raise UpdateError(f"The new release has no {name}")
    tried = subprocess.run(  # noqa: S603
        [folder / "runtime" / "python.exe", "-I", "-m", "nfoforge.cli", "--version"],
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    if tried.returncode:
        said = (tried.stderr or tried.stdout).strip()[-300:]
        raise UpdateError(f"The new release does not run here: {said}")


class Updates:
    """What is known of the latest release, and the one installation going on."""

    def __init__(self, root: Path | None = None) -> None:
        self.root = root
        """The folder to replace the contents of; None where nothing can be."""
        self.restart: Callable[[], None] | None = None
        """Ends NfoForge and starts the launcher."""
        self.busy: Callable[[], bool] = lambda: False
        """Whether a release is being uploaded."""
        self.release: Release | None = None
        self.progress = Progress()
        self._next_check: float | None = None
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None

    def tidy(self) -> None:
        """Remove what an update left, and take over what the launcher said."""
        if self.root is None or update_ready(self.root):
            return
        folder = self.root / UPDATE_DIR
        try:
            self.progress.error = (folder / FAILED).read_text("utf-8-sig").strip()
        except OSError:
            pass
        shutil.rmtree(folder, ignore_errors=True)

    def check(self, *, fresh: bool = False) -> Release | None:
        """The latest release when it is newer than this one. Asks GitHub at
        most twice a day, unless `fresh`."""
        with self._lock:
            now = time.monotonic()
            if fresh or self._next_check is None or now >= self._next_check:
                found = fetch_release()
                if found is not None:
                    self.release = found
                self._next_check = now + (CHECK_SECONDS if found else RETRY_SECONDS)
            release = self.release
        return release if release and is_newer(release.version) else None

    @property
    def installing(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def installable(self, release: Release) -> bool:
        return (
            self.root is not None
            and self.restart is not None
            and web_asset(release) is not None
        )

    def install(self, version: str) -> None:
        """Start installing `version`, which has to be the one `check` gave."""
        release = self.release
        with self._lock:
            if self.installing:
                return
            if (
                release is None
                or release.version != version
                or not is_newer(version)
                or not self.installable(release)
            ):
                raise UpdateError(f"NfoForge {version} cannot be installed from here")
            self.progress = Progress("downloading", 0.0)
            self._thread = threading.Thread(
                target=self._install, args=(release,), name="nfoforge-update"
            )
            self._thread.daemon = True
            self._thread.start()

    def _install(self, release: Release) -> None:
        root, asset, restart = self.root, web_asset(release), self.restart
        assert root is not None and asset is not None and restart is not None  # noqa: S101
        folder = root / UPDATE_DIR
        try:
            if folder.exists():
                shutil.rmtree(folder)
            folder.mkdir()
            archive = folder / "download.zip"
            download(asset, archive, self._percent)
            self.progress = Progress("checking")
            unpack(archive, folder / "new")
            archive.unlink()
            self.progress = Progress("waiting")
            while self.busy():
                time.sleep(2)
            (folder / READY).write_text(release.version, encoding="utf-8")
        except Exception as error:
            LOG.warning(
                LOG.LOG_SOURCE.BE, f"Update to {release.version} failed: {error}"
            )
            shutil.rmtree(folder, ignore_errors=True)
            self.progress = Progress(error=str(error) or type(error).__name__)
            return
        self.progress = Progress("restarting")
        restart()

    def _percent(self, percent: float) -> None:
        self.progress.percent = percent


def as_public(updates: Updates, *, wanted: bool, may_change: bool) -> dict[str, Any]:
    """For the page. `wanted` is whether the profile looks for updates."""
    release = updates.check() if wanted else None
    return {
        "current": str(__version__),
        "latest": release.version if release else None,
        "url": release.url if release else "",
        "notes": release.notes if release else "",
        "can_install": bool(release and may_change and updates.installable(release)),
        "step": updates.progress.step,
        "percent": updates.progress.percent,
        "error": updates.progress.error,
    }
