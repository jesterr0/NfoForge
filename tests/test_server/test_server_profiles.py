"""The web UI's read-only API: profiles, check, trackers, presets, jobs, search."""

from __future__ import annotations

import io
from pathlib import Path
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest
import tomlkit

from nfoforge.backend.jobs import build_job, save_job
from nfoforge.backend.jobs.models import JobSummary
from nfoforge.cli.main import main
from nfoforge.config.paths import default_paths
from nfoforge.core.metadata.resolve import MediaSearchJobResult
from nfoforge.core.workflow.decisions import Decision, DecisionKind
from nfoforge.enums.automation import JobState
from nfoforge.server.app import create_app
from nfoforge.server.routes import profiles as profile_routes
from nfoforge.server.settings import ServerSettings


@pytest.fixture(autouse=True)
def profile(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    monkeypatch.setattr(
        "nfoforge.config.config.FindDependencies.update_dependencies",
        lambda self, dependencies: None,
    )
    beside = tmp_path / "beside_the_executable"
    beside.mkdir()
    monkeypatch.setattr("nfoforge.config.layout_apply.CURRENT_DIR", beside)
    assert main(["--no-input", "setup", "--no-import"], io.StringIO()) == 0
    return default_paths().user_configs / "config.toml"


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    settings = ServerSettings(data_dir=tmp_path / "data", frontend_dir=tmp_path / "x")
    return TestClient(create_app(settings), base_url="http://localhost")


def _edit(path: Path, change: dict[str, object]) -> None:
    document = tomlkit.parse(path.read_text(encoding="utf-8"))
    for dotted, value in change.items():
        *tables, key = dotted.split(".")
        table = document
        for name in tables:
            table = table.setdefault(name, tomlkit.table())
        table[key] = value
    path.write_text(tomlkit.dumps(document), encoding="utf-8")


def test_profiles_and_paths(client: TestClient) -> None:
    body = client.get("/api/profiles").json()
    assert body["profiles"] == ["config"]
    assert body["default"] == "config"
    assert body["paths"]["profiles"] == str(default_paths().user_configs)


def test_an_unknown_profile_is_404(client: TestClient) -> None:
    assert client.get("/api/profiles/nope/trackers").status_code == 404


def test_a_profile_that_does_not_load_says_why(
    client: TestClient, profile: Path
) -> None:
    profile.write_text("not = [toml", encoding="utf-8")
    response = client.get("/api/profiles/config/trackers")
    assert response.status_code == 409
    assert response.json()["detail"]


def test_trackers_never_carry_a_credential(client: TestClient, profile: Path) -> None:
    _edit(
        profile,
        {
            "tracker.aither.api_key": "secret",
            "tracker.aither.announce_url": "https://aither.cc/announce/secret",
            "tracker.torrent_leech.upload_enabled": False,
        },
    )
    response = client.get("/api/profiles/config/trackers")
    rows = {row["code"]: row for row in response.json()}
    assert rows["ATH"]["credentials"] == "set"
    assert rows["ATH"]["uploads"] is True
    assert rows["TL"]["uploads"] is False
    assert "secret" not in response.text


def test_a_changed_profile_is_read_again(client: TestClient, profile: Path) -> None:
    assert client.get("/api/profiles/config/presets").json() == []
    _edit(profile, {"presets.encode.rename": True})
    presets = client.get("/api/profiles/config/presets").json()
    assert presets == [{"name": "encode", "settings": {"rename": "true"}}]


def test_check_names_problems_first(client: TestClient, profile: Path) -> None:
    _edit(profile, {"tracker.aither.api_key": "secret"})
    body = client.get("/api/profiles/config/check", params={"trackers": "ATH"}).json()
    assert body["trackers_checked"] == ["ATH"]
    severities = [finding["severity"] for finding in body["findings"]]
    assert severities == sorted(severities, key=["problem", "warning"].index)
    assert body["problems"] == severities.count("problem")


def _working_dir(client: TestClient) -> Path:
    from nfoforge.config.config import ConfigManager

    config: ConfigManager = client.app.state.profiles.load("config")  # type: ignore[attr-defined]
    return Path(config.settings.general.working_dir)


def test_jobs_list_and_show(client: TestClient) -> None:
    waiting = build_job(name="Waiting", summary=JobSummary(title="Film"), context={})
    waiting.state = JobState.WAITING_FOR_INPUT
    waiting.pending_decision = Decision(
        DecisionKind.SEARCH_RESULT,
        "Which result is this release?",
        options=("1", "2"),
        context={"labels": {"1": "Film (2024)", "2": "Film (1999)"}},
    ).to_dict()
    path = save_job(waiting, _working_dir(client))
    done = build_job(name="Done", summary=JobSummary(), context={})
    done.state = JobState.COMPLETE
    save_job(done, _working_dir(client))

    listed = client.get("/api/profiles/config/jobs").json()
    assert {job["name"] for job in listed} == {"Waiting", "Done"}
    only_waiting = client.get("/api/profiles/config/jobs?waiting=true").json()
    assert [job["id"] for job in only_waiting] == [path.name]

    shown = client.get(f"/api/profiles/config/jobs/{path.name[:6]}").json()
    assert shown["summary"]["title"] == "Film"
    assert shown["pending"]["id"] == "search_result"
    assert shown["pending"]["waiting"] is True
    assert shown["pending"]["options"][1] == {"value": "2", "label": "Film (1999)"}
    assert client.get("/api/profiles/config/jobs/zzz").status_code == 404


def test_search(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    seen = SimpleNamespace(path=None, query=None)

    def fake(config: object, path: Path, query: str | None) -> MediaSearchJobResult:
        seen.path, seen.query = path, query
        return MediaSearchJobResult(
            query="Film",
            results={  # type: ignore[arg-type]
                "a": {
                    "tmdb_id": 1,
                    "title": "Film",
                    "year": 2024,
                    "media_type": "movie",
                },
                "b": {
                    "tmdb_id": 2,
                    "title": "Film",
                    "year": 1999,
                    "media_type": "movie",
                },
            },
            preferred_result_key="a",
        )

    monkeypatch.setattr(profile_routes, "search_release", fake)
    body = client.get(
        "/api/profiles/config/search", params={"path": "/m/Film.2024.mkv"}
    ).json()
    assert seen.query is None
    assert body["query"] == "Film"
    assert [r["preferred"] for r in body["results"]] == [True, False]
    assert body["results"][0]["tmdb_id"] == "1"


def test_search_a_path_with_no_media(client: TestClient, tmp_path: Path) -> None:
    response = client.get(
        "/api/profiles/config/search", params={"path": str(tmp_path / "nothing")}
    )
    assert response.status_code == 422


def test_settings_form_hides_credentials(client: TestClient, profile: Path) -> None:
    _edit(profile, {"tracker.aither.api_key": "very-secret"})
    response = client.get("/api/profiles/config/settings")
    assert response.status_code == 200
    body = response.json()
    assert body["problem"] is None and body["version"]
    assert body["sections"][0]["title"] == "General"
    assert "very-secret" not in response.text


def test_settings_save_and_conflict(client: TestClient, profile: Path) -> None:
    version = client.get("/api/profiles/config/settings").json()["version"]
    response = client.put(
        "/api/profiles/config/settings",
        json={"version": version, "changes": {"general.timeout": 75}},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["changed"] == ["general.timeout"] and body["backup"]
    assert "timeout = 75" in profile.read_text(encoding="utf-8")
    # the old version is stale now
    stale = client.put(
        "/api/profiles/config/settings",
        json={"version": version, "changes": {"general.timeout": 80}},
    )
    assert stale.status_code == 409
    # the read-only pages see the change
    assert client.get("/api/profiles/config/check").status_code == 200


def test_settings_wrong_value_is_422(client: TestClient) -> None:
    version = client.get("/api/profiles/config/settings").json()["version"]
    response = client.put(
        "/api/profiles/config/settings",
        json={"version": version, "changes": {"general.timeout": "soon"}},
    )
    assert response.status_code == 422
    assert "whole number" in response.json()["detail"]


def test_settings_for_an_unknown_profile_is_404(client: TestClient) -> None:
    assert client.get("/api/profiles/nope/settings").status_code == 404


def test_settings_of_a_broken_profile_still_open(
    client: TestClient, profile: Path
) -> None:
    _edit(profile, {"general.timeout": "soon"})
    assert client.get("/api/profiles/config/trackers").status_code == 409
    body = client.get("/api/profiles/config/settings").json()
    assert body["problem"]
