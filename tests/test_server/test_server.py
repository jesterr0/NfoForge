"""The web UI's server: health, the optional login, the host check, the page."""

from __future__ import annotations

import argparse
import builtins
from pathlib import Path

from fastapi.testclient import TestClient
import pytest

from nfoforge.cli import serve
from nfoforge.cli.app import CliError
from nfoforge.cli.main import build_parser
from nfoforge.server import auth as auth_module
from nfoforge.server.app import create_app
from nfoforge.server.routes import auth as auth_routes
from nfoforge.server.settings import DEFAULT_PORT, ServerSettings
from nfoforge.version import __version__


@pytest.fixture(autouse=True)
def fast_login(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(auth_module, "ITERATIONS", 1000)
    monkeypatch.setattr(auth_routes, "FAILED_LOGIN_DELAY", 0)


def _client(tmp_path: Path, dist: Path | None = None) -> TestClient:
    settings = ServerSettings(
        data_dir=tmp_path / "data", frontend_dir=dist or tmp_path / "no-dist"
    )
    # TestClient's client is "testclient", not an address: never local, so a
    # set login is always asked for
    return TestClient(create_app(settings), base_url="http://localhost")


def _set_login(client: TestClient, required: str = "enabled") -> None:
    response = client.put(
        "/api/auth/settings",
        json={
            "enabled": True,
            "username": "me",
            "password": "secret1",
            "required": required,
        },
    )
    assert response.status_code == 200, response.text


def test_health_names_the_version(tmp_path: Path) -> None:
    response = _client(tmp_path).get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body.pop("started")
    assert body == {
        "status": "ok",
        "name": "NfoForge",
        "version": str(__version__),
    }


def test_no_login_by_default(tmp_path: Path) -> None:
    status = _client(tmp_path).get("/api/auth/status").json()
    assert status["enabled"] is False
    assert status["required"] is False
    assert not (tmp_path / "data" / auth_module.FILE).exists()


def test_a_set_login_is_asked_of_a_new_browser(tmp_path: Path) -> None:
    client = _client(tmp_path)
    _set_login(client)
    assert (tmp_path / "data" / auth_module.FILE).is_file()

    stranger = _client(tmp_path)
    assert stranger.get("/api/auth/status").json()["required"] is True
    assert stranger.get("/api/health").status_code == 200  # open
    refused = stranger.put("/api/auth/settings", json={"enabled": False})
    assert refused.status_code == 401
    assert (tmp_path / "data" / auth_module.FILE).is_file()


def test_logging_in(tmp_path: Path) -> None:
    _set_login(_client(tmp_path))
    browser = _client(tmp_path)

    wrong = browser.post("/api/auth/login", json={"username": "me", "password": "nope"})
    assert wrong.status_code == 401
    right = browser.post(
        "/api/auth/login", json={"username": "ME", "password": "secret1"}
    )
    assert right.status_code == 200
    status = browser.get("/api/auth/status").json()
    assert status["logged_in"] is True
    assert status["username"] == "me"

    browser.post("/api/auth/logout")
    browser.cookies.clear()
    assert browser.get("/api/auth/status").json()["required"] is True


def test_too_many_wrong_passwords_wait(tmp_path: Path) -> None:
    _set_login(_client(tmp_path))
    browser = _client(tmp_path)
    wrong = {"username": "me", "password": "nope"}
    for _ in range(auth_module.MAX_FAILURES):
        browser.post("/api/auth/login", json=wrong)
    right = {"username": "me", "password": "secret1"}
    assert browser.post("/api/auth/login", json=right).status_code == 429


def test_turning_the_login_off(tmp_path: Path) -> None:
    client = _client(tmp_path)
    _set_login(client)  # this browser stays logged in
    assert client.put("/api/auth/settings", json={"enabled": False}).is_success
    assert not (tmp_path / "data" / auth_module.FILE).exists()


def test_a_short_password_is_refused(tmp_path: Path) -> None:
    response = _client(tmp_path).put(
        "/api/auth/settings",
        json={"enabled": True, "username": "me", "password": "123"},
    )
    assert response.status_code == 422


def test_an_unreadable_login_file_refuses_everyone(tmp_path: Path) -> None:
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / auth_module.FILE).write_text("{not json", encoding="utf-8")
    client = _client(tmp_path)
    assert client.get("/api/auth/status").json()["required"] is True


def test_an_unknown_host_is_refused(tmp_path: Path) -> None:
    client = _client(tmp_path)
    assert (
        client.get("/api/health", headers={"host": "evil.example"}).status_code == 400
    )
    by_address = client.get("/api/health", headers={"host": "192.168.1.5:8766"})
    assert by_address.status_code == 200


def test_a_cross_site_post_is_refused(tmp_path: Path) -> None:
    response = _client(tmp_path).post(
        "/api/auth/logout", headers={"origin": "https://evil.example"}
    )
    assert response.status_code == 403


def test_without_a_build_the_page_says_how_to_build(tmp_path: Path) -> None:
    response = _client(tmp_path).get("/")
    assert response.status_code == 200
    assert "npm run build" in response.text


def test_the_built_page_and_its_routes(tmp_path: Path) -> None:
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<p>shell</p>", encoding="utf-8")
    (dist / "assets" / "app.js").write_text("js", encoding="utf-8")
    (dist / "favicon.svg").write_text("<svg/>", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("no", encoding="utf-8")
    client = _client(tmp_path, dist)

    assert client.get("/").text == "<p>shell</p>"
    assert client.get("/jobs/abc").text == "<p>shell</p>"  # the page's own route
    assert client.get("/assets/app.js").text == "js"
    assert client.get("/favicon.svg").text == "<svg/>"
    assert client.get("/../secret.txt").text != "no"
    assert client.get("/api/nothing").status_code == 404


# --- the command ------------------------------------------------------------


def test_serve_is_a_command() -> None:
    args = build_parser().parse_args(
        ["serve", "--host", "0.0.0.0", "--port", "9000", "--allow-host", "nas"]  # noqa: S104
    )
    assert args.command == "serve"
    assert (args.host, args.port, args.allow_host) == ("0.0.0.0", 9000, ["nas"])  # noqa: S104


def test_port_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    args = argparse.Namespace(port=None)
    assert serve._port(args) == DEFAULT_PORT
    monkeypatch.setenv(serve.PORT_ENV_VAR, "9001")
    assert serve._port(args) == 9001
    monkeypatch.setenv(serve.PORT_ENV_VAR, "web")
    with pytest.raises(CliError, match=serve.PORT_ENV_VAR):
        serve._port(args)


def test_the_url_printed() -> None:
    assert serve._url("0.0.0.0", 8766) == "http://127.0.0.1:8766"  # noqa: S104
    assert serve._url("::", 8766) == "http://[::1]:8766"
    assert serve._url("nas.local", 80) == "http://nas.local:80"


def test_without_the_server_extra(monkeypatch: pytest.MonkeyPatch) -> None:
    real_import = builtins.__import__

    def no_uvicorn(name: str, *args: object, **kwargs: object) -> object:
        if name == "uvicorn":
            raise ImportError(name)
        return real_import(name, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(builtins, "__import__", no_uvicorn)
    args = build_parser().parse_args(["serve"])
    with pytest.raises(CliError, match="server` extra"):
        serve.cmd_serve(args, None)  # type: ignore[arg-type]
