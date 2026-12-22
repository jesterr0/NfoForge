"""The API key, the logs, a backup and clearing up, over HTTP."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any
import zipfile

from fastapi.testclient import TestClient
import pytest

from nfoforge.config.paths import default_paths
from nfoforge.server.app import create_app
from nfoforge.server.settings import ServerSettings
from tests.test_core.test_draft import NamedProcess
from tests.test_core.test_workflow_engine import movie
from tests.test_server.test_server import _set_login, fast_login
from tests.test_server.test_server_drafts import (
    DRAFTS,
    _settled,
    client,
    process,
    profile,
)

__all__ = ["client", "fast_login", "movie", "process", "profile"]  # fixtures

ZIP = {"content-type": "application/zip"}


def _here(tmp_path: Path) -> TestClient:
    """A browser on the server's own machine."""
    settings = ServerSettings(
        data_dir=default_paths().state_root, frontend_dir=tmp_path / "no-dist"
    )
    return TestClient(
        create_app(settings),
        base_url="http://localhost",
        client=("127.0.0.1", 50000),
    )


def test_a_key_starts_drafts_and_nothing_else(tmp_path: Path) -> None:
    here = _here(tmp_path)
    old = here.post("/api/auth/key").json()["key"]
    key = here.post("/api/auth/key").json()["key"]
    assert here.get("/api/auth/key").json() == {"set": True}
    assert key not in (default_paths().state_root / "api-key.json").read_text()
    _set_login(here)

    script = TestClient(here.app, base_url="http://localhost")
    assert script.get(DRAFTS).status_code == 401
    assert script.get(DRAFTS, headers={"X-Api-Key": old}).status_code == 401
    script.headers["X-Api-Key"] = key
    assert script.get(DRAFTS).json() == []
    assert script.get("/api/profiles").status_code == 200
    for method, path in (
        ("GET", "/api/profiles/config/settings"),
        ("PUT", "/api/profiles/config/settings"),
        ("POST", f"{DRAFTS}/approved/upload"),
        ("POST", f"{DRAFTS}/x/upload"),
        ("POST", "/api/profiles/config/upload"),
        ("POST", "/api/backup"),
        ("GET", "/api/logs"),
        ("POST", "/api/auth/key"),
    ):
        assert script.request(method, path, json={}).status_code == 403, path

    assert here.delete("/api/auth/key").status_code == 200
    assert script.get(DRAFTS).status_code == 401


def test_a_draft_of_a_key_waits_whatever_it_asks_for(
    client: TestClient, process: NamedProcess, movie: Path
) -> None:
    key = client.app.state.api_key.make()  # type: ignore[attr-defined]
    body: dict[str, Any] = {
        "path": str(movie),
        "trackers": ["ATH"],
        "rename": False,
        "no_screenshots": True,
        "tmdb_id": "2",
        "prompt_tokens": {"prompt_notes": "x"},
        "review": False,
    }
    made = client.post(DRAFTS, json=body, headers={"X-Api-Key": key})
    assert made.status_code == 200, made.text
    draft = _settled(client, made.json()["id"])
    assert (draft["state"], draft["by_itself"]) == ("ready", False)


def test_another_device_needs_a_login_for_the_key_and_a_backup(
    client: TestClient,
) -> None:
    assert client.post("/api/auth/key").status_code == 403
    assert client.post("/api/backup", json={}).status_code == 403
    assert client.post("/api/backup/restore", content=b"").status_code == 403
    _set_login(client)
    assert client.post("/api/auth/key").status_code == 200
    assert client.post("/api/backup", json={}).status_code == 200


def test_logs_and_the_report_have_no_credentials(
    client: TestClient, profile: Path
) -> None:
    text = profile.read_text(encoding="utf-8")
    profile.write_text(
        text.replace('api_key = ""', 'api_key = "very-secret"', 1), encoding="utf-8"
    )
    logs = default_paths().logs
    logs.mkdir(parents=True, exist_ok=True)
    (logs / "crash.log").write_text("it said very-secret\n", encoding="utf-8")

    names = [log["name"] for log in client.get("/api/logs").json()["files"]]
    assert "crash.log" in names
    assert client.get("/api/logs/crash.log").text == "it said [redacted]\n"
    whole = client.get("/api/logs/crash.log?whole=true")
    assert "attachment" in whole.headers["content-disposition"]
    assert client.get("/api/logs/..%2Fauth.json").status_code == 404
    report = client.get("/api/profiles/config/report").json()["text"]
    assert "Profile check:" in report and "login off" in report
    assert "very-secret" not in report


def test_a_backup_is_looked_at_before_it_is_brought_back(tmp_path: Path) -> None:
    here = _here(tmp_path)
    data = here.post("/api/backup", json={"credentials": True}).content
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        assert "profiles/config.toml" in archive.namelist()

    url = "/api/backup/restore"
    found = here.post(url, content=data, headers=ZIP).json()
    (entry,) = [e for e in found["entries"] if e["kind"] == "Profile"]
    assert (entry["becomes"], entry["what"]) == ("config (2)", "renamed")
    assert here.get("/api/profiles").json()["profiles"] == ["config"]

    done = here.post(f"{url}?apply=true", content=data, headers=ZIP)
    assert "config (2)" in done.json()["said"]
    assert here.get("/api/profiles").json()["profiles"] == ["config", "config (2)"]
    assert here.post(url, content=b"nonsense", headers=ZIP).status_code == 422
    assert here.post(f"{url}?conflict=maybe", content=data).status_code == 422


def test_clearing_waits_for_an_upload(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    url = "/api/profiles/config/storage"
    assert client.get(url).json()["generated"] == {"count": 0, "size": 0}
    assert client.get(f"{url}?days=0").status_code == 422
    assert client.post(f"{url}/clear", json={"days": 0}).status_code == 422
    assert client.post(f"{url}/clear", json={"days": 5}).json()["items"] == 0
    monkeypatch.setattr(client.app.state.runs, "busy", lambda: True)  # type: ignore[attr-defined]
    assert client.post(f"{url}/clear", json={"days": 5}).status_code == 409
