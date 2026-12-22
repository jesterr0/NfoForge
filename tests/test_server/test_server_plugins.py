"""Changing plugins over the API: who may, and what is answered."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
import sys
from types import SimpleNamespace
from typing import Any

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from nfoforge.server.app import create_app
from nfoforge.server.settings import ServerSettings
from tests.test_plugins.test_repositories import ID, Site, plugin_zip, publish

HERE = ("127.0.0.1", 50000)
ELSEWHERE = ("192.168.1.20", 50000)


@pytest.fixture
def app(tmp_path: Path) -> FastAPI:
    return create_app(
        ServerSettings(data_dir=tmp_path / "data", frontend_dir=tmp_path / "x")
    )


@pytest.fixture
def site() -> Iterator[Site]:
    site = Site()
    yield site
    site.close()
    sys.modules.pop("example_one", None)


def _client(app: FastAPI, address: tuple[str, int] = HERE) -> TestClient:
    return TestClient(app, base_url="http://localhost", client=address)


def _row(body: dict[str, Any]) -> dict[str, Any] | None:
    return next((row for row in body["plugins"] if row["plugin_id"] == ID), None)


def test_a_repository_is_added_and_its_plugin_installed(
    app: FastAPI, site: Site
) -> None:
    client = _client(app)
    url = publish(site, "1.0")
    site.token = "hush"  # noqa: S105
    refused = client.post("/api/plugins/repositories", json={"url": url})
    assert refused.status_code == 409 and "token" in refused.json()["detail"]
    added = client.post("/api/plugins/repositories", json={"url": url, "token": "hush"})
    assert "hush" not in added.text
    body = added.json()
    assert body["repositories"][0]["token_set"] is True
    assert body["plugins"][0]["state"] == "new"

    wanted = {"repository": url, "id": ID, "version": "1.0"}
    installed = client.post("/api/plugins/install", json=wanted).json()
    row = _row(installed)
    assert row and row["change"]["kind"] == "install"
    assert installed["restart_needed"] is True

    back = client.delete(f"/api/plugins/changes/{ID}").json()
    assert _row(back) is None and back["restart_needed"] is False
    gone = client.delete("/api/plugins/repositories", params={"url": url}).json()
    assert gone == {"repositories": [], "plugins": []}


@pytest.mark.parametrize("wanted", [True, False])
def test_updates_are_told_when_the_profile_looks_for_them(
    app: FastAPI, site: Site, wanted: bool
) -> None:
    store = app.state.plugins
    url = publish(site, "1.0")
    store.repositories.add(url)
    store.install_from_catalog(url, ID, "1.0")
    store.apply_changes()
    publish(site, "1.0", "1.1")
    store.catalog(fresh=True)
    general = SimpleNamespace(check_for_updates=wanted)
    loaded = SimpleNamespace(settings=SimpleNamespace(general=general))
    app.state.profiles = SimpleNamespace(load=lambda _name: loaded)

    found = _client(app).get("/api/plugins/updates", params={"profile": "main"}).json()
    assert [(row["id"], row["version"]) for row in found] == (
        [(ID, "1.1")] if wanted else []
    )


def test_no_updates_are_told_without_a_profile(app: FastAPI) -> None:
    assert _client(app).get("/api/plugins/updates?profile=none").json() == []


def test_a_zip_is_looked_at_then_installed(app: FastAPI) -> None:
    client = _client(app)
    data = plugin_zip()
    details = client.post("/api/plugins/zip", content=data).json()
    assert details["plugin_id"] == ID
    other = client.post("/api/plugins/zip", params={"sha256": "0" * 64}, content=data)
    assert other.status_code == 409
    body = client.post(
        "/api/plugins/zip", params={"sha256": details["sha256"]}, content=data
    ).json()
    assert _row(body)


def test_turning_one_off_waits_for_the_next_start(app: FastAPI) -> None:
    client = _client(app)
    shipped = next(
        row for row in client.get("/api/plugins").json()["plugins"] if row["shipped"]
    )
    path = f"/api/plugins/installed/{shipped['plugin_id']}"
    assert client.put(path, json={"enabled": False}).json()["restart_needed"] is True
    assert client.put(path, json={"enabled": True}).json()["restart_needed"] is False
    assert client.delete(path).status_code == 409


CHANGES: list[tuple[str, str, dict[str, Any]]] = [
    ("POST", "/api/plugins/install", {"repository": "x", "id": "x", "version": "1"}),
    ("POST", "/api/plugins/zip", {}),
    ("PUT", "/api/plugins/installed/x", {"enabled": False}),
    ("DELETE", "/api/plugins/installed/x", {}),
    ("DELETE", "/api/plugins/changes/x", {}),
    ("POST", "/api/plugins/repositories", {"url": "x"}),
    ("DELETE", "/api/plugins/repositories?url=x", {}),
    ("POST", "/api/restart", {}),
]


@pytest.mark.parametrize(("method", "path", "body"), CHANGES)
def test_another_device_changes_nothing_without_a_login(
    app: FastAPI, method: str, path: str, body: dict[str, Any]
) -> None:
    stranger = _client(app, ELSEWHERE)
    assert stranger.get("/api/plugins").json()["may_change"] is False
    refused = stranger.request(method, path, json=body)
    assert refused.status_code == 403 and "login" in refused.json()["detail"]
    # through a proxy here, everybody seems to be here
    proxied = _client(app).request(
        method, path, json=body, headers={"x-forwarded-for": "203.0.113.9"}
    )
    assert proxied.status_code == 403


def test_every_change_is_guarded(app: FastAPI) -> None:
    from nfoforge.server.routes import plugins

    routes = [
        (method, route.path)  # pyright: ignore[reportAttributeAccessIssue]
        for route in plugins.router.routes
        for method in route.methods  # pyright: ignore[reportAttributeAccessIssue]
        if method != "GET"
    ]
    assert len(routes) == len(CHANGES)


def test_with_a_login_another_device_may(app: FastAPI) -> None:
    login = {"enabled": True, "username": "me", "password": "secret-enough"}
    _client(app).put("/api/auth/settings", json=login | {"required": "local"})
    assert _client(app, ELSEWHERE).get("/api/plugins").json()["may_change"] is True


def test_a_restart_is_asked_of_what_started_it(app: FastAPI) -> None:
    client = _client(app)
    assert client.post("/api/restart").status_code == 409
    asked: list[bool] = []
    app.state.restart = lambda: asked.append(True)
    assert client.post("/api/restart").json() == {"restarting": True}
    assert asked == [True]


def test_no_restart_during_an_upload(
    app: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    app.state.restart = lambda: pytest.fail("restarted during an upload")
    monkeypatch.setattr(app.state.runs, "busy", lambda: True)
    assert _client(app).post("/api/restart").status_code == 409
