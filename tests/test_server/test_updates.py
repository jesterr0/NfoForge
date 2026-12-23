"""A newer NfoForge: found, fetched, checked, and swapped in by its launcher."""

from __future__ import annotations

from collections.abc import Callable
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import shutil
import subprocess
import sys
import threading
from typing import Any
import zipfile

from fastapi.testclient import TestClient
import pytest

from nfoforge.backend import update_checker
from nfoforge.backend.update_checker import Asset, Release
from nfoforge.server import updates as module
from nfoforge.server.app import create_app
from nfoforge.server.settings import ServerSettings
from nfoforge.server.updates import UpdateError, Updates, as_public

CSC = Path(r"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe")
LAUNCHER = Path(__file__).parents[2] / "scripts" / "launcher" / "NfoForge.cs"
NEW = "999.0.0"
PYTHONW = "pythonw.exe"


def _zip(tmp_path: Path) -> Path:
    archive = tmp_path / "release.zip"
    with zipfile.ZipFile(archive, "w") as packed:
        for name in (*module.NEEDED, "tools/ffmpeg/ffmpeg.exe"):
            packed.writestr(f"{module.ARCHIVE_ROOT}/{name}", "new")
    return archive


@pytest.fixture
def served(tmp_path: Path) -> Any:
    data = _zip(tmp_path).read_bytes()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *_args: Any) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    asset = Asset(
        f"NfoForge-Web-{NEW}-windows.zip",
        f"http://127.0.0.1:{server.server_port}/release.zip",
        len(data),
        hashlib.sha256(data).hexdigest(),
    )
    yield asset
    server.shutdown()
    server.server_close()


def _updates(root: Path, asset: Asset, restart: Callable[[], None]) -> Updates:
    updates = Updates(root)
    updates.release = Release(NEW, "https://example.com", assets=(asset,))
    updates.restart = restart
    return updates


def _install(updates: Updates) -> None:
    updates.install(NEW)
    assert updates._thread is not None
    updates._thread.join(30)


def test_a_release_is_read_with_its_files(monkeypatch: pytest.MonkeyPatch) -> None:
    base = "https://github.com/jesterr0/NfoForge/releases/download/"
    files = [
        {"name": "a.zip", "browser_download_url": f"{base}a.zip", "size": 3,
         "digest": "sha256:ab"},
        {"name": "b.zip", "browser_download_url": f"{base}b.zip", "size": 3,
         "digest": None},
        {"name": "c.zip", "browser_download_url": "https://elsewhere/c.zip", "size": 3},
    ]  # fmt: skip
    assert update_checker._assets({"assets": files}) == (
        Asset("a.zip", f"{base}a.zip", 3, "ab"),
        Asset("b.zip", f"{base}b.zip", 3, ""),
    )
    assert update_checker.is_newer("v999.0.0")
    assert not update_checker.is_newer("0.1.0")
    assert not update_checker.is_newer("nonsense")


def test_github_is_not_asked_at_every_look(monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[int] = []

    def fetch() -> Release:
        asked.append(1)
        return Release(NEW, "https://example.com")

    monkeypatch.setattr(module, "fetch_release", fetch)
    updates = Updates()
    assert updates.check() == updates.check() != None
    assert len(asked) == 1
    updates.check(fresh=True)
    assert len(asked) == 2


def test_the_new_release_is_made_ready_once_nothing_uploads(
    tmp_path: Path, served: Asset, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "root"
    root.mkdir()
    tried: list[Path] = []

    def run(command: list[Any], **_options: Any) -> Any:
        tried.append(command[0])
        return subprocess.CompletedProcess(command, 0, "", "")

    monkeypatch.setattr(module.subprocess, "run", run)
    monkeypatch.setattr(module.time, "sleep", lambda _seconds: None)
    uploading = [True, True, False]
    restarted: list[bool] = []
    updates = _updates(root, served, lambda: restarted.append(True))
    updates.busy = lambda: uploading.pop(0)
    _install(updates)
    assert updates.progress.error == ""
    assert restarted and not uploading and tried
    assert module.update_ready(root)
    assert (root / "update" / "new" / "app" / "portable-release").is_file()
    # it is the launcher's now
    updates.tidy()
    assert module.update_ready(root)


@pytest.mark.parametrize("wrong", ["sha256", "size", "broken"])
def test_what_is_not_the_release_is_not_installed(
    tmp_path: Path, served: Asset, monkeypatch: pytest.MonkeyPatch, wrong: str
) -> None:
    root = tmp_path / "root"
    root.mkdir()
    asset = Asset(
        served.name,
        served.url,
        served.size - (wrong == "size"),
        "0" * 64 if wrong == "sha256" else served.sha256,
    )
    monkeypatch.setattr(
        module.subprocess,
        "run",
        lambda command, **_options: subprocess.CompletedProcess(command, 1, "", "no"),
    )
    updates = _updates(root, asset, lambda: pytest.fail("restarted"))
    _install(updates)
    assert updates.progress.error and not updates.progress.step
    assert list(root.iterdir()) == []


def test_only_the_release_shown_is_installed(tmp_path: Path, served: Asset) -> None:
    updates = _updates(tmp_path, served, lambda: None)
    with pytest.raises(UpdateError):
        updates.install("1000.0.0")
    updates.root = None
    with pytest.raises(UpdateError):
        updates.install(NEW)
    updates._next_check = float("inf")
    shown = as_public(updates, wanted=True, may_change=True)
    assert shown["latest"] == NEW and shown["can_install"] is False
    assert as_public(updates, wanted=False, may_change=True)["latest"] is None


def test_another_device_does_not_install_without_a_login(tmp_path: Path) -> None:
    app = create_app(ServerSettings(data_dir=tmp_path, frontend_dir=tmp_path / "x"))
    for address, status in (("192.168.1.20", 403), ("127.0.0.1", 409)):
        client = TestClient(app, base_url="http://localhost", client=(address, 5000))
        answer = client.post("/api/update/install", json={"version": NEW})
        assert answer.status_code == status


# --------------------------------------------------------------------------
# the launcher
# --------------------------------------------------------------------------
@pytest.fixture(scope="module")
def launcher(tmp_path_factory: pytest.TempPathFactory) -> Path:
    if sys.platform != "win32" or not CSC.is_file():
        pytest.skip("the launcher is built and run on Windows")
    exe = tmp_path_factory.mktemp("launcher") / "NfoForge.exe"
    # a second to give up in, not most of a minute
    source = LAUNCHER.read_text("utf-8")
    assert source.count("WaitSeconds = 45;") == 1
    quick = exe.with_suffix(".cs")
    quick.write_text(source.replace("WaitSeconds = 45;", "WaitSeconds = 1;"), "utf-8")
    subprocess.run(  # noqa: S603
        [CSC, "/nologo", "/target:winexe", f"/out:{exe}", quick], check=True
    )
    # like the real one it has no console, which would flash up at each start
    ends = exe.with_name("ends.cs")
    ends.write_text("static class Ends { static void Main() { } }", "utf-8")
    subprocess.run(  # noqa: S603
        [CSC, "/nologo", "/target:winexe", f"/out:{exe.with_name(PYTHONW)}", ends],
        check=True,
    )
    return exe


def _release(folder: Path, launcher: Path, text: str) -> None:
    """Has everything a release does; its Python is a program that just ends."""
    for name in ("app/one.py", "runtime/python313.dll", "tools/ffmpeg/ffmpeg.exe"):
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text)
    shutil.copy2(launcher.with_name(PYTHONW), folder / "runtime" / PYTHONW)
    shutil.copy2(launcher, folder / "NfoForge.exe")


@pytest.fixture
def root(tmp_path: Path, launcher: Path) -> Path:
    root = tmp_path / "NfoForge Web"
    _release(root, launcher, "old")
    _release(root / "update" / "new", launcher, "new")
    (root / "update" / "new" / "app" / "two.py").write_text("new")
    (root / "update" / "ready").write_text(NEW)
    # of the user's own
    (root / "data").mkdir()
    (root / "data" / "profile.toml").write_text("mine")
    (root / "tools" / "mine").mkdir()
    (root / "tools" / "mine" / "my.exe").write_text("mine")
    return root


def _start(root: Path) -> None:
    subprocess.run([root / "NfoForge.exe", "--version"], check=True, timeout=30)  # noqa: S603


def _texts(root: Path) -> set[str]:
    names = ("app/one.py", "runtime/python313.dll", "tools/ffmpeg/ffmpeg.exe")
    return {(root / name).read_text() for name in names}


def _mine(root: Path) -> bool:
    kept = ("data/profile.toml", "tools/mine/my.exe")
    return all((root / name).read_text() == "mine" for name in kept)


def test_the_launcher_swaps_the_release_and_keeps_the_rest(root: Path) -> None:
    _start(root)
    assert _texts(root) == {"new"} and (root / "app" / "two.py").is_file()
    assert _mine(root) and (root / "NfoForge.exe").is_file()
    assert not module.update_ready(root)
    updates = Updates(root)
    updates.tidy()
    assert updates.progress.error == ""
    assert not (root / "update" / "new").exists()


@pytest.mark.parametrize("held", ["runtime/python313.dll", "tools/ffmpeg/ffmpeg.exe"])
def test_a_file_in_use_leaves_the_release_as_it_was(root: Path, held: str) -> None:
    with open(root / held):
        _start(root)
    assert _texts(root) == {"old"} and _mine(root)
    assert (root / "NfoForge.exe").is_file()
    updates = Updates(root)
    updates.tidy()
    assert "in use" in updates.progress.error
    assert not (root / "update").exists()


def test_a_swap_cut_short_is_finished_at_the_next_start(root: Path) -> None:
    old = root / "update" / "old"
    old.mkdir()
    (root / "runtime").rename(old / "runtime")  # and the power went
    _start(root)
    assert _texts(root) == {"new"} and _mine(root)


def test_one_taken_back_halfway_is_taken_back(root: Path) -> None:
    update = root / "update"
    (update / "old").mkdir()
    (root / "runtime").rename(update / "old" / "runtime")
    (update / "new" / "runtime").rename(root / "runtime")
    (update / "ready").rename(update / "undoing")
    _start(root)
    assert _texts(root) == {"old"} and not module.update_ready(root)
