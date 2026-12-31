"""The web UI's read-only API: profiles, check, trackers, presets, jobs, search."""

from __future__ import annotations

import io
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from fastapi.testclient import TestClient
import pytest
import tomlkit

from nfoforge.backend.jobs import build_job, save_job
from nfoforge.backend.jobs.models import JobSummary
from nfoforge.backend.media_search import MediaSearchBackEnd
from nfoforge.backend.utils.arr_client import Library
from nfoforge.cli.main import main
from nfoforge.config.paths import default_paths
from nfoforge.core.metadata.resolve import MediaSearchJobResult
from nfoforge.core.workflow.decisions import Decision, DecisionKind
from nfoforge.enums.automation import JobState
from nfoforge.exceptions import MediaSearchError
from nfoforge.logger.nfo_forge_logger import LOG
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
    given = {"settings": {"rename": "true"}, "values": {"rename": True}}
    assert presets == [{"name": "encode", **given}]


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


def test_runtimes_leave_out_what_tmdb_does_not_say(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def runtime(_self: object, tmdb_id: str) -> int | None:
        if tmdb_id == "3":
            raise MediaSearchError("No such movie")
        return {"1": 91}.get(tmdb_id)

    monkeypatch.setattr(MediaSearchBackEnd, "movie_runtime", runtime)
    url = "/api/profiles/config/runtimes"
    assert client.get(url, params={"movie": ["1", "2", "3"]}).json() == {"1": 91}
    assert client.get(url, params={"movie": ["../3"]}).status_code == 422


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


def test_each_profile_keeps_its_own_look(client: TestClient, profile: Path) -> None:
    url = "/api/profiles/{}/appearance"
    look = {
        "mode": "dark",
        "palette": "ocean",
        "density": "compact",
        "corners": "default",
        "accent": "#ffee00",
        "black": True,
    }
    before = profile.read_text(encoding="utf-8")
    client.post("/api/profiles", json={"name": "clean"})
    assert client.get(url.format("config")).json() == {"look": None}

    assert client.put(url.format("config"), json=look).status_code == 200
    assert client.get(url.format("config")).json() == {"look": look}
    assert client.get(url.format("clean")).json() == {"look": None}
    client.post("/api/profiles", json={"name": "copy", "copy_of": "config"})
    assert client.get(url.format("copy")).json() == {"look": look}

    # the rest of the file is as it was, however often one is picked
    plain = look | {"accent": None}
    for _ in range(3):
        client.put(url.format("config"), json=plain)
    after = profile.read_text(encoding="utf-8")
    assert after.startswith(before.rstrip()) and after.count("[appearance]") == 1
    kept = client.get(url.format("config")).json()["look"]
    assert kept == {key: value for key, value in plain.items() if value is not None}
    assert client.get("/api/profiles/config/trackers").status_code == 200

    # saving a setting leaves it alone
    form = client.get("/api/profiles/config/settings").json()
    client.put(
        "/api/profiles/config/settings",
        json={"version": form["version"], "changes": {"general.timeout": 90}},
    )
    assert client.get(url.format("config")).json() == {"look": kept}


@pytest.mark.parametrize(
    "change", [{"mode": "pink"}, {"accent": "red"}, {"palette": "a'] b"}, {"more": 1}]
)
def test_a_look_that_is_none_is_422(
    client: TestClient, profile: Path, change: dict[str, object]
) -> None:
    before = profile.read_bytes()
    look: dict[str, object] = {
        "mode": "system",
        "palette": "forge",
        "density": "default",
        "corners": "default",
        "accent": None,
        "black": False,
    }
    response = client.put("/api/profiles/config/appearance", json=look | change)
    assert response.status_code == 422
    assert profile.read_bytes() == before


def test_settings_for_an_unknown_profile_is_404(client: TestClient) -> None:
    assert client.get("/api/profiles/nope/settings").status_code == 404


def test_settings_of_a_broken_profile_still_open(
    client: TestClient, profile: Path
) -> None:
    _edit(profile, {"general.timeout": "soon"})
    assert client.get("/api/profiles/config/trackers").status_code == 409
    body = client.get("/api/profiles/config/settings").json()
    assert body["problem"]


_PLUGIN = """
from nfoforge.plugins.api import PluginDefinition, PluginOption, PluginOptionKind

plugin = PluginDefinition(
    display_name="Demo",
    version="1.2",
    input_preparer=lambda request: None,
    input_options=(
        PluginOption("encodes_dir", "Encodes", PluginOptionKind.FOLDER, "Where."),
        PluginOption("recursive", "Subfolders too", PluginOptionKind.FLAG),
    ),
)
"""


def _install_plugin(module: str, code: str = _PLUGIN) -> None:
    folder = default_paths().plugins / module
    folder.mkdir(parents=True)
    (folder / "nfoforge-plugin.toml").write_text(
        f'schema_version = 1\nid = "{module.replace("_", "-")}"\nmodule = "{module}"\nobject = "plugin"\n',
        encoding="utf-8",
    )
    (folder / f"{module}.py").write_text(code, encoding="utf-8")


def _field(body: dict[str, Any], path: str) -> dict[str, Any]:
    def walk(group: dict[str, Any]) -> list[dict[str, Any]]:
        return group["fields"] + [f for g in group["groups"] for f in walk(g)]

    fields = [f for section in body["sections"] for f in walk(section)]
    return next(f for f in fields if f["path"] == path)


def test_plugins_off_are_not_loaded(client: TestClient, profile: Path) -> None:
    _edit(profile, {"general.enable_plugins": False})
    body = client.get("/api/profiles/config/plugins").json()
    assert body["enabled"] is False
    assert body["plugins"] == [] and body["input"] is None
    # their ids stay editable as text
    settings = client.get("/api/profiles/config/settings").json()
    assert _field(settings, "plugins.wizard_page")["kind"] == "text"


def test_plugins_and_the_input_options(client: TestClient, profile: Path) -> None:
    _install_plugin("web_demo_input")
    _install_plugin("web_demo_broken", "raise RuntimeError('broken on purpose')")
    _edit(
        profile,
        {
            "general.enable_plugins": True,
            "plugins.wizard_page": "web-demo-input",
            "plugins.pre_upload": "gone",
        },
    )
    body = client.get("/api/profiles/config/plugins").json()
    rows = {row["id"]: row for row in body["plugins"] if row["id"]}
    assert rows["web-demo-input"]["status"] == "loaded"
    assert rows["web-demo-input"]["picked_for"] == ["Input"]
    assert rows["gone"]["status"] == "missing"
    failed = [row for row in body["plugins"] if row["status"] == "failed"]
    assert any("broken on purpose" in row["problem"] for row in failed)
    assert body["input"]["name"] == "Demo" and body["input"]["problem"] is None
    assert body["input"]["options"][0] == {
        "name": "encodes_dir",
        "label": "Encodes",
        "kind": "folder",
        "help": "Where.",
    }


def test_an_input_plugin_that_is_not_there_says_so(
    client: TestClient, profile: Path
) -> None:
    _edit(profile, {"general.enable_plugins": True, "plugins.wizard_page": "not-there"})
    body = client.get("/api/profiles/config/plugins").json()
    assert "not-there" in body["input"]["problem"]


def test_plugin_settings_are_a_pick_of_the_loaded_plugins(
    client: TestClient, profile: Path
) -> None:
    _install_plugin("web_demo_pick")
    _edit(profile, {"general.enable_plugins": True, "plugins.wizard_page": "gone"})
    body = client.get("/api/profiles/config/settings").json()
    found = _field(body, "plugins.wizard_page")
    assert found["kind"] == "choice" and found["value"] == "gone"
    values = [choice["value"] for choice in found["choices"]]
    assert values[0] == "" and {"web-demo-pick", "gone"} <= set(values)

    saved = client.put(
        "/api/profiles/config/settings",
        json={
            "version": body["version"],
            "changes": {"plugins.wizard_page": "web-demo-pick"},
        },
    )
    assert saved.status_code == 200, saved.text
    found = _field(saved.json(), "plugins.wizard_page")
    assert found["kind"] == "choice" and found["value"] == "web-demo-pick"
    assert "gone" not in [choice["value"] for choice in found["choices"]]


def test_examples_follow_unsaved_changes(client: TestClient, profile: Path) -> None:
    before = profile.read_bytes()
    url = "/api/profiles/config/settings/examples"
    path = "movie_management.mvr_title_token"
    body = client.post(
        url, json={"changes": {path: "{title_clean} here"}, "title": "It's & more"}
    ).json()
    assert body["names"][path] == "Movie Name here"
    assert body["clean_title"] == "Its and more"
    assert profile.read_bytes() == before
    refused = client.post(
        url, json={"changes": {"series_management.tvr_standard_episode_token": ""}}
    )
    assert refused.status_code == 422 and refused.json()["detail"]


def test_templates_are_edited_and_picked(client: TestClient, profile: Path) -> None:
    made = client.post("/api/templates", json={"name": "mine", "kind": "series"})
    assert made.status_code == 200 and "episode_title" in made.json()["text"]
    assert client.post("/api/templates", json={"name": "mine"}).status_code == 409
    assert client.post("/api/templates", json={"name": "../x"}).status_code == 422
    assert client.get("/api/templates/nope").status_code == 404

    form = client.get("/api/profiles/config/settings").json()
    picked = _field(form, "tracker.aither.nfo_template")
    assert [c["value"] for c in picked["choices"]] == ["", "mine"]
    _edit(profile, {"tracker.aither.nfo_template": "mine"})
    listed = client.get("/api/templates").json()["templates"]
    assert listed == [
        {"name": "mine", "used_by": [{"profile": "config", "tracker": "Aither"}]}
    ]

    text = {"text": "{{ title }}", "version": made.json()["version"]}
    assert client.put("/api/templates/mine", json=text).json()["text"] == "{{ title }}"
    assert client.put("/api/templates/mine", json=text).status_code == 409

    shown = client.post(
        "/api/profiles/config/templates/preview",
        json={
            "text": "{{ usr_me }}",
            "changes": {
                "user_tokens.tokens": [
                    {"name": "usr_me", "value": "hi", "type": "NfoToken"}
                ]
            },
        },
    ).json()
    assert shown["output"] == "hi" and shown["error"] is None


def test_a_deleted_template_leaves_no_tracker_with_it(
    client: TestClient, profile: Path
) -> None:
    client.post("/api/templates", json={"name": "mine"})
    _edit(profile, {"tracker.aither.nfo_template": "mine"})
    other = profile.with_name("other.toml")
    other.write_bytes(profile.read_bytes())
    url = "/api/profiles/config/templates/mine"
    refused = client.delete(url)
    assert refused.status_code == 409 and "other" in refused.json()["detail"]
    other.unlink()
    gone = client.delete(url)
    assert gone.status_code == 200 and Path(gone.json()["kept"]).is_file()
    form = client.get("/api/profiles/config/settings").json()
    assert _field(form, "tracker.aither.nfo_template")["value"] == ""
    assert client.delete(url).status_code == 404


def test_a_renamed_template_is_followed_by_every_profile(
    client: TestClient, profile: Path
) -> None:
    for name in ("mine", "taken"):
        client.post("/api/templates", json={"name": name})
    _edit(profile, {"tracker.aither.nfo_template": "mine"})
    other = profile.with_name("other.toml")
    other.write_bytes(profile.read_bytes())

    def rename(old: str, new: str) -> tuple[int, dict[str, Any]]:
        done = client.post(f"/api/templates/{old}/rename", json={"name": new})
        return done.status_code, done.json()

    def users() -> dict[str, list[str]]:
        listed = client.get("/api/templates").json()["templates"]
        return {t["name"]: [use["profile"] for use in t["used_by"]] for t in listed}

    assert rename("mine", "taken")[0] == 409
    assert rename("mine", "a/b")[0] == 422
    assert rename("nope", "x")[0] == 404
    assert rename("mine", "ours") == (
        200,
        {"name": "ours", "profiles": ["config", "other"]},
    )
    assert users() == {"ours": ["config", "other"], "taken": []}
    # only its case
    assert rename("ours", "Ours")[0] == 200
    assert users() == {"Ours": ["config", "other"], "taken": []}

    # one that can't be saved keeps all of it as it was
    text = other.read_text(encoding="utf-8")
    broken = text.replace("\ntimeout = 60", '\ntimeout = "soon"')
    assert broken != text
    other.write_text(broken, "utf-8")
    before = profile.read_bytes()
    code, said = rename("Ours", "theirs")
    assert code == 422 and said["detail"].startswith("Not renamed: ")
    assert users() == {"Ours": ["config", "other"], "taken": []}
    assert profile.read_bytes() == before


def test_presets_are_made_changed_renamed_and_deleted(
    client: TestClient, profile: Path
) -> None:
    url = "/api/profiles/config/presets"
    before = profile.read_text(encoding="utf-8")

    def put(name: str, values: dict[str, Any], **body: Any) -> int:
        return client.put(f"{url}/{name}", json={"values": values, **body}).status_code

    values = {
        "trackers": ["BHD", "aither"],
        "screenshot_count": 6,
        "rename": False,
        "image_host": "",
        "token_overrides": {"edition": "Directors Cut"},
    }
    assert put("a b", values) == 200
    [made] = client.get(url).json()
    assert made["name"] == "a b"
    assert made["values"] == {
        "trackers": ["BHD", "ATH"],
        "screenshot_count": 6,
        "rename": False,
        "token_overrides": {"edition": "Directors Cut"},
    }

    assert put("a b", {}) == 422  # another with its name
    assert put("c", {"screenshot_count": 0}) == 422
    assert put("c", {"mode": "sometimes"}) == 422
    assert put("c", {"surprise": 1}) == 422
    assert put("c", {"review": False}, was="a b") == 200
    assert [preset["name"] for preset in client.get(url).json()] == ["c"]
    assert put("d", {}) == 200
    assert put("d", {"rename": True}, was="c", replace=True) == 200
    assert client.get(url).json()[0]["values"] == {"rename": True}
    assert client.delete(f"{url}/d").status_code == 200
    assert client.get(url).json() == []
    assert profile.read_text(encoding="utf-8").strip() == before.strip()


def test_what_plugins_add_to_templates_is_listed_as_it_is_written(
    tmp_path: Path,
) -> None:
    from nfoforge.config.config import ConfigManager
    from nfoforge.core.templates import plugin_helpers
    from nfoforge.plugins.api import PluginDefinition
    from nfoforge.plugins.manager import PluginManager
    from tests.repo_paths import build_app_paths

    def shout(text: str, times: int = 1) -> str:
        """Say it louder.

        More about it."""
        return text.upper() + "!" * times

    plugins = PluginManager()
    plugins.register(
        "example.shout",
        PluginDefinition(
            display_name="Shout",
            version="1",
            jinja2_filters={"shout": shout, "upper_it": str.upper},
            jinja2_functions={"shouted": shout},
        ),
        "test",
    )
    settings = ConfigManager("test", build_app_paths(tmp_path / "paths")).settings
    settings.general.enable_plugins = True
    rows = {row["name"]: row for row in plugin_helpers(settings, plugins)}
    assert rows["shouted"]["arguments"] == "(text, times=1)"
    assert rows["shouted"]["description"] == "Say it louder."
    assert rows["shout"]["arguments"] == "(times=1)"
    assert rows["upper_it"]["kind"] == "filter"
    settings.general.enable_plugins = False
    assert plugin_helpers(settings, plugins) == []


def test_a_saved_library_key_goes_nowhere_but_its_own_address(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[tuple[str, str]] = []

    def answer(self: Library, _timeout: int) -> str:
        asked.append((self.url, self.api_key))
        return self.app

    monkeypatch.setattr(Library, "test", answer)
    path, url = "/api/profiles/config/settings", "http://radarr.test"
    row = {
        "label": "Radarr",
        "enabled": True,
        "app": "radarr",
        "base_url": url,
        "api_key": "saved-key",
    }
    saved = client.put(
        path,
        json={
            "version": client.get(path).json()["version"],
            "changes": {"libraries.instances": [row]},
        },
    )
    assert saved.status_code == 200, saved.text
    section = next(s for s in saved.json()["sections"] if s["path"] == "libraries")
    known = {"app": "radarr", "id": section["fields"][0]["value"][0]["id"]}
    test = "/api/profiles/config/libraries/test"
    assert client.post(test, json={**known, "url": url}).json() == {"found": "Radarr"}
    assert asked == [(url, "saved-key")]
    for other in (
        {**known, "url": "http://elsewhere.test"},
        {**known, "url": url, "app": "sonarr"},
        {**known, "url": url, "id": ""},
    ):
        assert client.post(test, json=other).status_code == 409
    assert client.post(test, json={"app": "plex", "url": url}).status_code == 404
    assert len(asked) == 1


def test_profiles_are_made_copied_and_deleted(
    client: TestClient, profile: Path
) -> None:
    _edit(profile, {"tracker.aither.api_key": "very-secret", "general.timeout": 91})
    made = client.post("/api/profiles", json={"name": " second ", "copy_of": "config"})
    assert made.json() == {"name": "second"}
    copy = profile.with_name("second.toml")
    assert "very-secret" in copy.read_text(encoding="utf-8")
    assert client.post("/api/profiles", json={"name": "third"}).is_success
    assert client.get("/api/profiles").json()["profiles"] == [
        "config",
        "second",
        "third",
    ]
    assert client.get("/api/profiles/third/trackers").is_success

    for name in ("config", "../x", "", ".hidden"):
        assert client.post("/api/profiles", json={"name": name}).status_code == 422
    unknown = client.post("/api/profiles", json={"name": "x", "copy_of": "nope"})
    assert unknown.status_code == 404

    kept = client.delete("/api/profiles/second").json()["kept"]
    assert "very-secret" in Path(kept).read_text(encoding="utf-8")
    assert not copy.exists()
    assert client.delete("/api/profiles/second").status_code == 404
    assert client.delete("/api/profiles/third").is_success
    last = client.delete("/api/profiles/config")
    assert (last.status_code, "only profile" in last.json()["detail"]) == (409, True)
    assert profile.exists()


def test_a_torrent_client_is_tested_with_what_is_on_the_form(
    client: TestClient, profile: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    asked: list[Any] = []

    def answer(config: Any, timeout: int) -> tuple[bool, str]:
        asked.append(config)
        return config.user != "wrong", "It says so"

    monkeypatch.setattr("nfoforge.server.routes.settings.try_client", answer)
    table = "torrent_client.qbittorrent"
    _edit(profile, {f"{table}.host": "http://box", f"{table}.password": "saved-one"})
    before = profile.read_bytes()

    def test(changes: dict[str, object]) -> Any:
        return client.post(
            "/api/profiles/config/clients/qbittorrent/test",
            json={
                "changes": {f"{table}.{key}": value for key, value in changes.items()}
            },
        )

    assert test({"user": "me"}).json() == {"found": "It says so"}
    assert (asked[-1].host, asked[-1].user, asked[-1].password) == (
        "http://box",
        "me",
        "saved-one",
    )
    refused = test({"user": "wrong"})
    assert (refused.status_code, refused.json()["detail"]) == (502, "It says so")
    # the saved password goes to no address but its own
    seen = len(asked)
    assert test({"host": "http://elsewhere"}).status_code == 409
    assert test({"port": 9}).status_code == 409
    assert len(asked) == seen
    assert test({"host": "http://elsewhere", "password": "typed"}).is_success
    assert (asked[-1].host, asked[-1].password) == ("http://elsewhere", "typed")
    assert profile.read_bytes() == before
    # the login of these two is in the address
    moved = {"torrent_client.rtorrent.host": "http://me:pw@elsewhere/rpc"}
    _edit(profile, {"torrent_client.rtorrent.password": "left-over"})
    rtorrent = "/api/profiles/config/clients/rtorrent/test"
    assert client.post(rtorrent, json={"changes": moved}).is_success
    for unknown in ("nope", "watch_folder"):
        assert (
            client.post(f"/api/profiles/config/clients/{unknown}/test", json={})
        ).status_code == 404


def test_the_profile_that_wants_the_most_detail_sets_the_log_level(
    client: TestClient, profile: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(LOG, "to_console", False)
    other = profile.with_name("other.toml")
    other.write_bytes(profile.read_bytes())
    _edit(profile, {"general.log_level": "ERROR"})
    _edit(other, {"general.log_level": "WARNING"})
    for name in ("other", "config"):
        assert client.get(f"/api/profiles/{name}/trackers").status_code == 200
    assert LOG.logger.level == 30


def test_a_saved_log_level_counts_right_away(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(LOG, "to_console", False)
    form = client.get("/api/profiles/config/settings").json()
    assert LOG.logger.level == 20
    saved = client.put(
        "/api/profiles/config/settings",
        json={"version": form["version"], "changes": {"general.log_level": "DEBUG"}},
    )
    assert saved.status_code == 200, saved.text
    assert LOG.logger.level == 10


_WITH_ACTIONS = """
from nfoforge.plugins.api import PluginAction, PluginDefinition

def fail(config):
    raise OSError("no such file")

plugin = PluginDefinition(
    display_name="Demo", version="1.0", token_replacer=lambda request: None,
    actions=(
        PluginAction("sign-out", "Sign out", lambda config: "Signed out.", "Sure?"),
        PluginAction("fail", "Fail", fail),
    ),
)
"""


def test_a_plugins_own_buttons(client: TestClient, profile: Path) -> None:
    _install_plugin("web_demo_actions", _WITH_ACTIONS)
    _edit(profile, {"general.enable_plugins": True})
    url = "/api/profiles/config/plugins"
    [row] = [
        r for r in client.get(url).json()["plugins"] if r["id"] == "web-demo-actions"
    ]
    assert [action["name"] for action in row["actions"]] == ["sign-out", "fail"]
    assert row["actions"][0]["confirm"] == "Sure?"
    actions = f"{url}/web-demo-actions/actions"
    assert client.post(f"{actions}/sign-out").json() == {"message": "Signed out."}
    failed = client.post(f"{actions}/fail")
    assert failed.status_code == 409 and "no such file" in failed.json()["detail"]
    assert client.post(f"{actions}/gone").status_code == 404
    assert client.post(f"{url}/gone/actions/sign-out").status_code == 404


def test_the_folder_releases_are_sent_to_is_tested_as_typed(
    client: TestClient, profile: Path, tmp_path: Path
) -> None:
    before = profile.read_bytes()

    def test(folder: str) -> Any:
        return client.post(
            "/api/profiles/config/send-folder/test", json={"folder": folder}
        )

    assert "is there" in test(f"{tmp_path}/{{title|initial}}").json()["found"]
    refused = test(f"{tmp_path}/gone/{{title|initial}}")
    assert refused.status_code == 502
    assert "cannot be reached" in refused.json()["detail"]
    assert not (tmp_path / "gone").exists()
    assert (
        client.post("/api/profiles/nope/send-folder/test", json={"folder": "x"})
    ).status_code == 404
    assert profile.read_bytes() == before
