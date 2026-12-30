"""Starting the web UI: one server per data folder, the tray, and the first run."""

from __future__ import annotations

import argparse
import errno
import io
from pathlib import Path
import socket
import sys
from types import SimpleNamespace
from typing import Any, cast

from fastapi.testclient import TestClient
import pytest

from nfoforge import launcher
from nfoforge.cli import serve
from nfoforge.cli.app import CliError
from nfoforge.cli.main import build_parser
from nfoforge.config import paths
from nfoforge.config.paths import use_data_dir
from nfoforge.server import instance as instance_module, tray
from nfoforge.server.app import create_app
from nfoforge.server.instance import Instance, find_free_port
from nfoforge.server.routes import setup as setup_route
from nfoforge.server.runs import Runs
from nfoforge.server.settings import ServerSettings


@pytest.fixture
def data(tmp_path: Path) -> Any:
    folder = tmp_path / "data"
    use_data_dir(folder)
    yield folder.resolve()
    use_data_dir(None)


@pytest.fixture
def started(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, Any]]:
    """What the tray was started with, without starting it."""
    calls: list[dict[str, Any]] = []

    def run_tray(app: Any, server: Any, url: str, **options: Any) -> None:
        calls.append({"app": app, "url": url, "host": server.config.host} | options)

    monkeypatch.setattr(tray, "run_tray", run_tray)
    monkeypatch.setitem(sys.modules, "pystray", SimpleNamespace())
    for name in (
        serve.HOST_ENV_VAR,
        serve.PORT_ENV_VAR,
        serve.ALLOW_HOST_ENV_VAR,
        serve.ALLOW_ORIGIN_ENV_VAR,
    ):
        monkeypatch.delenv(name, raising=False)
    return calls


def _serve(*options: str) -> str:
    out = io.StringIO()
    serve.cmd_serve(build_parser().parse_args(["serve", *options]), out)
    return out.getvalue()


def test_allowed_names_from_the_environment(
    started: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(
        serve.ALLOW_ORIGIN_ENV_VAR, "https://a.example, https://b.example"
    )
    monkeypatch.setenv(serve.ALLOW_HOST_ENV_VAR, "nas.local")
    _serve("--tray", "--no-open", "--allow-origin", "https://c.example")

    settings = started[0]["app"].state.settings
    assert settings.allowed_hosts == ["nas.local"]
    assert settings.allowed_origins == [
        "https://a.example",
        "https://b.example",
        "https://c.example",
    ]


def test_a_data_folder_is_held_once(tmp_path: Path) -> None:
    first, second = Instance(tmp_path), Instance(tmp_path)
    assert first.acquire()
    assert not second.acquire()
    first.release()
    assert second.acquire()
    second.release()


def test_a_port_that_is_taken_is_passed_over() -> None:
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        port = taken.getsockname()[1]
        assert find_free_port("127.0.0.1", port) != port


def test_a_second_start_opens_the_first_ones_page(
    data: Path, started: list[dict[str, Any]], monkeypatch: pytest.MonkeyPatch
) -> None:
    first = Instance(data)
    assert first.acquire()
    first.serve_at("http://127.0.0.1:8769")
    monkeypatch.setattr(instance_module, "answers", lambda url: True)
    opened: list[str] = []
    monkeypatch.setattr(serve.webbrowser, "open", opened.append)
    try:
        assert "already running" in _serve("--tray")
        with pytest.raises(CliError, match="8769"):
            _serve()
    finally:
        first.release()
    assert opened == ["http://127.0.0.1:8769"] and not started


def test_only_this_machines_nfoforge_is_opened() -> None:
    assert not instance_module.answers("https://example.com")
    assert not instance_module.answers("file:///etc/passwd")


@pytest.mark.skipif(sys.platform != "win32", reason="saved by the Windows tray")
def test_the_tray_serves_other_devices_once_told_to(
    data: Path, started: list[dict[str, Any]]
) -> None:
    _serve("--tray", "--no-open")
    data.mkdir(exist_ok=True)
    (data / serve.NETWORK_PREFERENCE).touch()
    _serve("--tray", "--no-open")
    _serve("--tray", "--no-open", "--host", "127.0.0.1")
    alone, shared, told = started
    assert alone["host"] == "127.0.0.1" and alone["network_url"] is None
    assert shared["host"] == "0.0.0.0" and shared["network_url"]  # noqa: S104
    assert told["host"] == "127.0.0.1" and told["network_preference"] is None
    assert alone["open_browser"] is False


def test_network_access_is_saved_only_after_a_yes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    preference = tmp_path / "on"
    monkeypatch.setattr(tray, "_message_box", lambda *_args, **_options: False)
    tray.toggle_network_access(preference)
    assert not preference.exists()
    monkeypatch.setattr(tray, "_message_box", lambda *_args, **_options: True)
    tray.toggle_network_access(preference)
    assert preference.exists()
    tray.toggle_network_access(preference)
    assert not preference.exists()


def test_quitting_during_an_upload_is_asked_about() -> None:
    runs = Runs()
    for run, busy in (
        (None, False),
        (SimpleNamespace(ended=True), False),
        (SimpleNamespace(ended=False), True),
    ):
        runs._current = cast(Any, run)
        assert runs.busy() is busy


def test_the_portable_release_is_a_release(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Its own data folder, not the checkout's; `data` beside it is portable;
    and no development variable moves it."""
    for module in (paths, launcher):
        monkeypatch.setattr(module, "PORTABLE_ROOT", tmp_path)
    monkeypatch.setenv(paths.DATA_DIR_ENV_VAR, str(tmp_path / "elsewhere"))
    assert not paths.overrides_allowed()
    assert paths.default_data_root().name == "nfoforge"
    (tmp_path / "data").mkdir()
    assert paths.resolve_data_root() == tmp_path / "data"

    (tmp_path / "tools" / "ffmpeg").mkdir(parents=True)
    monkeypatch.setenv("PATH", "before")
    launcher._use_bundled_tools()
    first, *_rest = launcher.os.environ["PATH"].split(launcher.os.pathsep)
    assert first == str(tmp_path / "tools" / "ffmpeg")


def test_without_a_console_what_stops_it_is_shown(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    said: list[str] = []
    monkeypatch.setattr(launcher, "_report", said.append)
    monkeypatch.setattr(sys, "argv", ["nfoforge", "serve", "--port", "web"])
    monkeypatch.setattr(sys, "stdout", None)
    monkeypatch.setattr(sys, "stderr", None)
    assert launcher._cli_without_console() == 2
    assert len(said) == 1 and "--port" in said[0]


def test_the_page_sets_nfoforge_up(data: Path) -> None:
    client = TestClient(
        create_app(ServerSettings(data_dir=data)), base_url="http://localhost"
    )
    assert client.get("/api/profiles").json()["setup"] == "new"
    nothing = client.post("/api/setup", json={"import_from": str(data / "nothing")})
    assert nothing.status_code == 422 and "No previous" in nothing.json()["detail"]

    made = client.post("/api/setup", json={})
    assert made.status_code == 200, made.text
    assert made.json()["needed"] == ""
    after = client.get("/api/profiles").json()
    assert after["profiles"] == ["config"] and after["setup"] == ""
    assert client.post("/api/setup", json={}).status_code == 409

    profile = data / "config" / "user" / "config.toml"
    profile = next(data.rglob("config.toml")) if not profile.exists() else profile
    text = profile.read_text("utf-8")
    profile.write_text(
        text.replace("schema_version = 15", "schema_version = 14"), "utf-8"
    )
    assert client.get("/api/profiles").json()["setup"] == "upgrade"
    assert client.post("/api/setup", json={}).json()["needed"] == ""


@pytest.mark.parametrize("failure", ["denied", "wrapped", "read-only"])
def test_setup_reports_filesystem_permissions(
    data: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    failure: str,
) -> None:
    target = data / "config" / "profiles" / "config.toml"

    def denied(*_args: object) -> None:
        if failure == "read-only":
            raise OSError(errno.EROFS, "Read-only filesystem", str(target))
        try:
            raise PermissionError(errno.EACCES, "Permission denied", str(target))
        except PermissionError as error:
            if failure == "wrapped":
                raise CliError("A profile could not be created") from error
            raise

    client = TestClient(
        create_app(ServerSettings(data_dir=data)), base_url="http://localhost"
    )
    with monkeypatch.context() as patch:
        patch.setattr(setup_route, "run_setup", denied)
        response = client.post("/api/setup", json={})

    assert response.status_code == 409
    assert str(target) in response.json()["detail"]
    assert "retry setup" in response.json()["detail"]
    assert str(target) in caplog.text
    assert (
        "Read-only filesystem" if failure == "read-only" else "Permission denied"
    ) in caplog.text
    assert client.post("/api/setup", json={}).json()["needed"] == ""


@pytest.mark.parametrize("platform", ["linux", "win32"])
def test_a_restart_runs_the_same_command_without_opening_the_page(
    monkeypatch: pytest.MonkeyPatch, platform: str
) -> None:
    ran: list[list[str]] = []

    class Replaced(Exception):
        """What `execv` is to the code after it: there is none."""

    def execv(_path: str, command: list[str]) -> None:
        ran.append(command)
        raise Replaced

    monkeypatch.setattr(sys, "platform", platform)
    monkeypatch.setattr(
        sys, "orig_argv", ["python", "-m", "nfoforge.cli", "serve", "--open"]
    )
    monkeypatch.setattr("os.execv", execv)
    monkeypatch.setattr("subprocess.call", lambda command: ran.append(command) or 0)
    args = argparse.Namespace(tray=False)
    if platform == "win32":
        assert serve._start_again(args) == 0
    else:
        with pytest.raises(Replaced):
            serve._start_again(args)
    assert ran == [[sys.executable, "-m", "nfoforge.cli", "serve"]]
