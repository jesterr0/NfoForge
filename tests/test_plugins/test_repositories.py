"""Plugin repositories: reading an index, choosing a file, fetching it safely, and
the changes that wait for the next start."""

from __future__ import annotations

from collections.abc import Iterator
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
from pathlib import Path
import sys
import threading
import time
from typing import Any
import zipfile

import pytest

from nfoforge.cli.main import main
from nfoforge.config.paths import default_paths
from nfoforge.plugins.api import PLUGIN_API_VERSION
from nfoforge.plugins.index import (
    IndexProblem,
    System,
    check_url,
    choose,
    is_newer,
    read_index,
    this_platform,
)
from nfoforge.plugins.index_writer import check_index, write_index
from nfoforge.plugins.install import PluginInstallError
from nfoforge.plugins.loader import PluginLoader
from nfoforge.plugins.manager import PluginManager
from nfoforge.plugins.repositories import (
    PluginSettingsFile,
    Repositories,
    as_public,
    disabled_plugins,
)
from nfoforge.plugins.store import PluginStore

SHA = "a" * 64


def _entry(**changes: Any) -> dict[str, Any]:
    return {
        "app": "nfoforge",
        "id": "example.one",
        "name": "One",
        "versions": [_version("1.0")],
    } | changes


def _version(version: str, **changes: Any) -> dict[str, Any]:
    file = {"url": f"one-{version}.zip", "sha256": SHA, "size": 10}
    return {"version": version, "api": 3, "files": [file]} | changes


def _read(*plugins: Any, **changes: Any) -> Any:
    document = {"schema": 1, "name": "Mine", "plugins": list(plugins)} | changes
    return read_index(
        json.dumps(document).encode(), "https://example.com/p/plugins.json", "nfoforge"
    )


@pytest.fixture(autouse=True)
def _nothing_loaded() -> Iterator[None]:
    yield
    sys.modules.pop("example_one", None)


# --- the index ---------------------------------------------------------------


def test_an_index_is_read_with_relative_addresses_and_newest_first() -> None:
    index = _read(_entry(versions=[_version("1.9"), _version("1.10")]))

    assert index.name == "Mine"
    plugin = index.plugins[0]
    assert [version.version for version in plugin.versions] == ["1.10", "1.9"]
    assert plugin.versions[0].files[0].url == "https://example.com/p/one-1.10.zip"


def test_other_programs_plugins_are_passed_over_in_silence() -> None:
    index = _read(_entry(app="videoforge"), _entry())

    assert [plugin.plugin_id for plugin in index.plugins] == ["example.one"]
    assert index.problems == ()


def test_what_is_not_described_properly_is_left_out_and_said() -> None:
    index = _read(
        _entry(id="../up"),
        _entry(versions=[_version("1.0"), _version("2.0", api="3")]),
        _entry(),
        "nonsense",
        _entry(id="example.two", versions=[_version("1.0", files=[{"url": "x"}])]),
    )

    assert [plugin.plugin_id for plugin in index.plugins] == ["example.one"]
    said = " | ".join(index.problems)
    for part in ("../up", "2.0 does not say", "listed twice", "Plugin 4", "no sha256"):
        assert part in said


def test_a_homepage_is_only_ever_a_web_address() -> None:
    assert _read(_entry(homepage="javascript:alert(1)")).plugins[0].homepage == ""


@pytest.mark.parametrize("raw", [b"<html>", b"[]", b'{"schema": 1}'])
def test_something_else_is_not_a_repository(raw: bytes) -> None:
    with pytest.raises(IndexProblem, match="not a plugin repository"):
        read_index(raw, "https://example.com/", "nfoforge")


def test_a_later_format_is_refused() -> None:
    with pytest.raises(IndexProblem, match="newer version"):
        _read(schema=2)


@pytest.mark.parametrize(
    ("newer", "older"),
    [("1.10", "1.9"), ("1.0", "1.0rc1"), ("1.0rc10", "1.0rc2"), ("v2", "1.9.9")],
)
def test_versions_are_compared_by_their_numbers(newer: str, older: str) -> None:
    assert is_newer(newer, older)
    assert not is_newer(older, newer)


def test_trailing_zeros_are_the_same_version() -> None:
    assert not is_newer("1.0.0", "1.0")
    assert not is_newer("1.0", "1.0.0")


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com/plugins.json",
        "ftp://example.com/plugins.json",
        "file:///etc/passwd",
        "https://user:pass@example.com/plugins.json",
        "plugins.json",
        "https://[broken",
    ],
)
def test_addresses_that_are_refused(url: str) -> None:
    with pytest.raises(IndexProblem):
        check_url(url)


@pytest.mark.parametrize(
    "url", ["https://example.com/x", "http://127.0.0.1:1/x", "http://192.168.1.4/x"]
)
def test_addresses_that_are_taken(url: str) -> None:
    assert check_url(url) == url


# --- what fits here ------------------------------------------------------------

SYSTEM = System(app_version="2.0.1", api=3, python="3.13", platform="win_amd64")


def _choice(*versions: dict[str, Any]) -> Any:
    return choose(_read(_entry(versions=list(versions))).plugins[0], SYSTEM)


def test_a_newer_version_that_does_not_fit_is_named_beside_the_one_that_does() -> None:
    choice = _choice(_version("1.0"), _version("2.0", api=4))

    assert choice.version.version == "1.0"
    assert "2.0" in choice.newer


def test_a_program_too_old_for_it_does_not_get_it() -> None:
    choice = _choice(_version("1.0", min_app="3.0"))

    assert choice.version is None
    assert "3.0" in choice.newer


def test_the_file_for_this_system_is_chosen() -> None:
    def file(name: str, **made_for: str) -> dict[str, Any]:
        return {"url": name, "sha256": SHA, "size": 1, **made_for}

    files = [
        file("any.zip"),
        file("old.zip", python="3.12", platform="win_amd64"),
        file("mine.zip", python="3.13", platform="win_amd64"),
    ]
    assert _choice(_version("1.0", files=files)).file.url.endswith("/mine.zip")
    assert _choice(_version("1.0", files=files[:2])).file.url.endswith("/any.zip")
    none = _choice(_version("1.0", files=files[1:2]))
    assert none.file is None and "no file for this system" in none.newer


def test_a_version_that_is_not_final_waits_behind_one_that_is() -> None:
    assert _choice(_version("1.0"), _version("2.0b1")).version.version == "1.0"
    assert _choice(_version("2.0b1")).version.version == "2.0b1"


def test_this_platform_names_no_macos_version(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("sysconfig.get_platform", lambda: "macosx-11.0-arm64")
    assert this_platform() == "macosx_arm64"


# --- a repository on this machine ------------------------------------------------


class Site:
    """A web server with what the tests put on it, and what it was asked."""

    def __init__(self) -> None:
        self.pages: dict[str, bytes] = {}
        self.moved: dict[str, str] = {}
        self.token = ""
        self.asked: list[tuple[str, str | None]] = []
        site = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                sent = self.headers.get("Authorization")
                site.asked.append((self.path, sent))
                if to := site.moved.get(self.path):
                    self.send_response(302)
                    self.send_header("Location", to)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                body = site.pages.get(self.path)
                status = 200 if body is not None else 404
                if site.token and sent != f"Bearer {site.token}":
                    status, body = 401, b""
                self.send_response(status)
                self.send_header("Content-Length", str(len(body or b"")))
                self.end_headers()
                self.wfile.write(body or b"")

            def log_message(self, format: str, *args: Any) -> None:
                pass

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self._server.server_port}"
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()


@pytest.fixture
def site() -> Iterator[Site]:
    site = Site()
    yield site
    site.close()


def plugin_zip(
    version: str = "1.0", plugin_id: str = "example.one", api: int = PLUGIN_API_VERSION
) -> bytes:
    module = plugin_id.replace(".", "_")
    manifest = (
        f'schema_version = 1\nid = "{plugin_id}"\nmodule = "{module}"\n'
        f'name = "One"\nversion = "{version}"\napi_version = {api}\n'
    )
    files = {
        "one/nfoforge-plugin.toml": manifest,
        f"one/{module}/__init__.py": f"VERSION = {version!r}\n",
    }
    made = io.BytesIO()
    with zipfile.ZipFile(made, "w") as archive:
        for name, content in files.items():
            # a ZipInfo has a fixed date, so the same plugin has the same SHA-256
            archive.writestr(zipfile.ZipInfo(name), content)
    return made.getvalue()


def publish(site: Site, *versions: str, path: str = "") -> str:
    """Put `versions` of a plugin on `site`; returns the index's address."""
    listed = []
    for version in versions:
        data = plugin_zip(version)
        site.pages[f"{path}/one-{version}.zip"] = data
        file = {
            "url": f"one-{version}.zip",
            "sha256": hashlib.sha256(data).hexdigest(),
            "size": len(data),
        }
        listed.append(
            {
                "version": version,
                "api": PLUGIN_API_VERSION,
                "changes": f"What {version} changed",
                "files": [file],
            }
        )
    index = {"schema": 1, "name": "Mine", "plugins": [_entry(versions=listed)]}
    site.pages[f"{path}/plugins.json"] = json.dumps(index).encode()
    return f"{site.url}{path}/plugins.json"


@pytest.fixture
def store() -> PluginStore:
    return PluginStore(default_paths())


def _version_on_disk(store: PluginStore) -> str:
    return next(row.version for row in store.installed() if row.plugin_id == ID)


ID = "example.one"


def test_there_is_no_repository_until_one_is_added(store: PluginStore) -> None:
    assert store.catalog() == ([], [])


def test_a_repository_is_only_added_once_it_can_be_read(
    store: PluginStore, site: Site
) -> None:
    with pytest.raises(IndexProblem, match="404"):
        store.repositories.add(f"{site.url}/none.json")
    assert store.file.read().repositories == []

    store.repositories.add(publish(site, "1.0"))
    assert [r.name for r in store.file.read().repositories] == ["Mine"]


def test_install_update_and_remove(store: PluginStore, site: Site) -> None:
    url = publish(site, "1.0")
    store.repositories.add(url)
    row = store.catalog()[1][0]
    assert (row.state, row.version and row.version.version) == ("new", "1.0")

    store.install_from_catalog(url, ID, "1.0")
    waiting = next(row for row in store.installed() if row.plugin_id == ID)
    assert waiting.folder == "" and waiting.change is not None
    assert not (store.paths.plugins / "one").exists()

    assert store.apply_changes() == []
    assert (store.paths.plugins / "one").is_dir()
    assert store.changes() == []
    assert not (store.paths.plugins / ".pending").exists()
    assert store.catalog()[1][0].state == "current"

    publish(site, "1.0", "1.1")
    assert store.catalog()[1][0].state == "current"  # read within the hour
    assert store.catalog(fresh=True)[1][0].state == "update"
    store.install_from_catalog(url, ID, "1.1")
    assert _version_on_disk(store) == "1.0"
    assert store.apply_changes() == []
    assert _version_on_disk(store) == "1.1"
    kept = list((store.paths.plugins / "old_plugins").iterdir())
    assert len(kept) == 1

    store.remove(ID)
    assert store.apply_changes() == []
    assert all(row.plugin_id != ID for row in store.installed())
    assert len(list((store.paths.plugins / "old_plugins").iterdir())) == 2
    assert store.file.read().sources == {}


def test_updates_are_looked_for_once_a_day(
    store: PluginStore, site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    url = publish(site, "1.0")
    store.repositories.add(url)
    store.install_from_catalog(url, ID, "1.0")
    store.apply_changes()
    publish(site, "1.0", "1.1")
    now = time.monotonic()

    monkeypatch.setattr(time, "monotonic", lambda: now + 23 * 3600)
    assert store.updates() == []
    monkeypatch.setattr(time, "monotonic", lambda: now + 25 * 3600)
    assert [row.version and row.version.version for row in store.updates()] == ["1.1"]

    # one that only waits for the next start is not told of again
    store.install_from_catalog(url, ID, "1.1")
    assert store.updates() == []


def test_a_repository_that_is_down_is_not_asked_each_time(
    store: PluginStore, site: Site, monkeypatch: pytest.MonkeyPatch
) -> None:
    store.repositories.add(publish(site, "1.0"))
    del site.pages["/plugins.json"]
    store.catalog(fresh=True)
    asked = len(site.asked)
    assert store.updates() == []
    assert len(site.asked) == asked
    now = time.monotonic()
    monkeypatch.setattr(time, "monotonic", lambda: now + 3601)
    store.updates()
    assert len(site.asked) == asked + 1


def test_only_the_repository_it_came_from_updates_a_plugin(
    store: PluginStore, site: Site
) -> None:
    first, second = publish(site, "1.0", path="/a"), publish(site, "9.0", path="/b")
    store.repositories.add(first)
    store.repositories.add(second)
    store.install_from_catalog(first, ID, "1.0")
    store.apply_changes()

    states = {row.repository: row.state for row in store.catalog()[1]}
    assert states == {first: "current", second: "elsewhere"}
    with pytest.raises(IndexProblem, match="another repository"):
        store.install_from_catalog(second, ID, "9.0")


def test_one_installed_by_hand_is_offered_as_a_replacement(
    store: PluginStore, site: Site, tmp_path: Path
) -> None:
    archive = tmp_path / "one.zip"
    archive.write_bytes(plugin_zip("5.0"))
    store.install_zip(archive, store.inspect_zip(archive).sha256)
    store.apply_changes()
    store.repositories.add(publish(site, "1.0"))

    assert store.catalog()[1][0].state == "replace"


def test_a_file_that_was_changed_is_not_opened(store: PluginStore, site: Site) -> None:
    url = publish(site, "1.0")
    store.repositories.add(url)
    data = bytearray(site.pages["/one-1.0.zip"])
    data[-1] ^= 1
    for changed in (bytes(data), bytes(data) + b"more", b""):
        site.pages["/one-1.0.zip"] = changed
        with pytest.raises(IndexProblem, match="not the file"):
            store.install_from_catalog(url, ID, "1.0")
    assert store.changes() == []


def test_a_file_with_another_plugin_in_it_is_refused(
    store: PluginStore, site: Site
) -> None:
    url = publish(site, "1.0")
    data = plugin_zip("1.0", "example.two")
    site.pages["/one-1.0.zip"] = data
    index = json.loads(site.pages["/plugins.json"])
    index["plugins"][0]["versions"][0]["files"][0] |= {
        "sha256": hashlib.sha256(data).hexdigest(),
        "size": len(data),
    }
    site.pages["/plugins.json"] = json.dumps(index).encode()
    store.repositories.add(url)

    with pytest.raises(IndexProblem, match="another plugin"):
        store.install_from_catalog(url, ID, "1.0")


def test_a_version_nobody_agreed_to_is_not_installed(
    store: PluginStore, site: Site
) -> None:
    url = publish(site, "1.0", "1.1")
    store.repositories.add(url)
    with pytest.raises(IndexProblem, match=r"now has 1\.1"):
        store.install_from_catalog(url, ID, "1.0")


def test_the_token_goes_to_the_repository_and_nowhere_else(
    store: PluginStore, site: Site
) -> None:
    other = Site()
    try:
        url = publish(site, "1.0")
        site.token = "hush"  # noqa: S105
        with pytest.raises(IndexProblem, match="token"):
            store.repositories.add(url)
        read = store.repositories.add(url, "hush")
        assert "hush" not in repr(read) + json.dumps(as_public(read))

        # its file is kept somewhere else, as release files often are
        other.pages["/file"] = site.pages["/one-1.0.zip"]
        site.moved["/one-1.0.zip"] = f"{other.url}/file"
        store.install_from_catalog(url, ID, "1.0")
        assert other.asked == [("/file", None)]
        assert ("/one-1.0.zip", "Bearer hush") in site.asked
    finally:
        other.close()


def test_a_redirect_without_end_is_given_up(store: PluginStore, site: Site) -> None:
    site.moved["/plugins.json"] = "/plugins.json"
    with pytest.raises(IndexProblem, match="without end"):
        store.repositories.add(f"{site.url}/plugins.json")


def test_a_repository_that_is_down_does_not_hide_the_others(
    store: PluginStore, site: Site
) -> None:
    store.repositories.add(publish(site, "1.0", path="/a"))
    gone = publish(site, "1.0", path="/b")
    store.repositories.add(gone)
    del site.pages["/b/plugins.json"]

    reads, rows = store.catalog(fresh=True)
    assert [bool(read.problem) for read in reads] == [False, True]
    assert len(rows) == 1


# --- changes that wait -------------------------------------------------------------


def _install_zip(store: PluginStore, folder: Path, version: str = "1.0") -> None:
    archive = folder / f"{version}.zip"
    archive.write_bytes(plugin_zip(version))
    store.install_zip(archive, store.inspect_zip(archive).sha256)


def test_a_zip_is_installed_as_it_was_looked_at(
    store: PluginStore, tmp_path: Path
) -> None:
    archive = tmp_path / "one.zip"
    archive.write_bytes(plugin_zip("1.0"))
    details = store.inspect_zip(archive)
    assert (details.plugin_id, details.version, details.replaces) == (ID, "1.0", None)
    archive.write_bytes(plugin_zip("1.1"))
    with pytest.raises(PluginInstallError, match="looked at"):
        store.install_zip(archive, details.sha256)


def test_a_plugin_for_another_api_is_refused(
    store: PluginStore, tmp_path: Path
) -> None:
    archive = tmp_path / "one.zip"
    archive.write_bytes(plugin_zip(api=PLUGIN_API_VERSION + 1))
    with pytest.raises(PluginInstallError, match="plugin API"):
        store.install_zip(archive, store.inspect_zip(archive).sha256)


def test_a_change_can_be_taken_back(store: PluginStore, tmp_path: Path) -> None:
    _install_zip(store, tmp_path)
    store.take_back(ID)
    assert store.changes() == []
    assert store.apply_changes() == []
    with pytest.raises(PluginInstallError):
        store.take_back(ID)


def test_a_later_change_takes_the_place_of_an_earlier_one(
    store: PluginStore, tmp_path: Path
) -> None:
    _install_zip(store, tmp_path, "1.0")
    _install_zip(store, tmp_path, "1.1")
    assert [change.version for change in store.changes()] == ["1.1"]


def test_a_change_that_fails_leaves_the_old_plugin_and_is_tried_again(
    store: PluginStore, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _install_zip(store, tmp_path, "1.0")
    store.apply_changes()
    _install_zip(store, tmp_path, "1.1")

    def fail(*_args: object) -> None:
        raise PluginInstallError("in use")

    with monkeypatch.context() as patched:
        patched.setattr("nfoforge.plugins.store.install", fail)
        assert store.apply_changes() == ["One: in use"]
    assert _version_on_disk(store) == "1.0"
    assert store.apply_changes() == []
    assert _version_on_disk(store) == "1.1"


def test_a_plugin_that_is_off_is_not_imported(
    store: PluginStore, tmp_path: Path
) -> None:
    _install_zip(store, tmp_path)
    store.apply_changes()
    store.enable(ID, False)
    assert disabled_plugins(store.paths) == {ID}

    def failures() -> list[str]:
        loader = PluginLoader(
            PluginManager(),
            lambda _message: None,
            plugin_dir=store.paths.plugins,
            disabled=disabled_plugins(store.paths),
        )
        return [str(failure) for failure in loader.load_plugins().failures]

    assert not any("one" in failure for failure in failures())
    store.enable(ID, True)
    # it has no `plugin` in it: loading it is what fails
    assert any("one" in failure for failure in failures())


def test_a_development_folder_is_left_alone(
    store: PluginStore, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("NFOFORGE_DEV_PLUGINS", str(tmp_path))
    with pytest.raises(PluginInstallError, match="development folder"):
        store.remove(ID)


def test_settings_that_cannot_be_read_are_not_written_over(store: PluginStore) -> None:
    file = PluginSettingsFile(store.paths)
    file.path.parent.mkdir(parents=True, exist_ok=True)
    file.path.write_text("{broken", encoding="utf-8")
    with pytest.raises(IndexProblem), file.change():
        pass
    assert file.path.read_text(encoding="utf-8") == "{broken"
    assert disabled_plugins(store.paths) == frozenset()


# --- writing an index -----------------------------------------------------------------


def test_an_index_is_written_from_a_folder_of_zips(
    store: PluginStore, site: Site, tmp_path: Path
) -> None:
    for version in ("1.0", "1.1"):
        (tmp_path / f"one {version}.zip").write_bytes(plugin_zip(version))
    (tmp_path / "one 1.1.md").write_text("Better", encoding="utf-8")
    index = write_index(tmp_path, "Mine")
    raw = json.dumps(index).encode()
    assert check_index(raw) == []
    assert [v["version"] for v in index["plugins"][0]["versions"]] == ["1.1", "1.0"]
    assert index["plugins"][0]["versions"][0]["changes"] == "Better"

    site.pages["/plugins.json"] = raw
    for path in tmp_path.glob("*.zip"):
        site.pages["/" + path.name.replace(" ", "%20")] = path.read_bytes()
    store.repositories.add(f"{site.url}/plugins.json")
    store.install_from_catalog(f"{site.url}/plugins.json", ID, "1.1")
    assert store.apply_changes() == []


def _compiled(path: Path, inside: str) -> None:
    path.write_bytes(plugin_zip())
    with zipfile.ZipFile(path, "a") as archive:
        archive.writestr(inside, b"")


@pytest.mark.parametrize(
    ("name", "inside", "python", "platform"),
    [
        ("one.zip", "one/a.cp313-win_amd64.pyd", "3.13", "win_amd64"),
        ("one.zip", "one/a.cpython-313-x86_64-linux-gnu.so", "3.13", "linux_x86_64"),
        ("one-1.0-cp312-macosx_arm64.zip", "one/a.so", "3.12", "macosx_arm64"),
    ],
)
def test_a_compiled_plugin_says_what_it_is_for(
    tmp_path: Path, name: str, inside: str, python: str, platform: str
) -> None:
    _compiled(tmp_path / name, inside)
    file = write_index(tmp_path, "Mine")["plugins"][0]["versions"][0]["files"][0]
    assert (file["python"], file["platform"]) == (python, platform)


def test_a_compiled_plugin_that_does_not_say_is_refused(tmp_path: Path) -> None:
    _compiled(tmp_path / "one.zip", "one/a.pyd")
    with pytest.raises(IndexProblem, match="Say so in its name"):
        write_index(tmp_path, "Mine")


# --- the command line -------------------------------------------------------------------


def _run(*args: str) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    return (
        main(["--no-input", "plugins", *args], out, err),
        out.getvalue(),
        err.getvalue(),
    )


def test_the_command_line_installs_updates_and_removes(
    site: Site, tmp_path: Path
) -> None:
    url = publish(site, "1.0")
    assert "Add one with" in _run("available")[2]
    assert _run("repo", "add", url)[0] == 0
    assert "not installed" in _run("available")[1]

    code, _out, err = _run("install", ID)
    assert code != 0 and "--yes" in err
    code, out, _err = _run("install", ID, "--yes")
    assert code == 0 and "What 1.0 changed" in out and "Done." in out
    assert "1.0" in _run("list")[1]

    assert "Nothing to update" in _run("update")[1]
    publish(site, "1.0", "1.1")
    assert _run("update", "--yes")[0] == 0
    assert "1.1" in _run("list")[1]

    assert _run("disable", ID)[0] == 0
    assert "off" in _run("list")[1]
    assert _run("remove", ID, "--yes")[0] == 0
    assert ID not in _run("list")[1]
    assert _run("repo", "remove", url)[0] == 0
    assert "No repositories" in _run("repo", "list")[1]


def test_an_update_fails_when_a_repository_cannot_be_read(
    site: Site, tmp_path: Path
) -> None:
    url = publish(site, "1.0")
    _run("repo", "add", url)
    _run("install", ID, "--yes")
    assert _run("update")[0] == 0

    site.token = "another"  # noqa: S105
    for named in ((), (ID,)):
        code, out, err = _run("update", "--yes", *named)
        assert code == 1 and "HTTP 401" in err
        assert "Nothing to update" not in out


def test_the_command_line_installs_a_zip_and_writes_an_index(tmp_path: Path) -> None:
    (tmp_path / "one.zip").write_bytes(plugin_zip())
    assert _run("index", str(tmp_path), "--name", "Mine")[0] == 0
    assert (tmp_path / "plugins.json").is_file()
    assert _run("install", str(tmp_path / "one.zip"), "--yes")[0] == 0
    assert "by hand" in _run("list")[1]


def test_a_running_web_ui_makes_the_change_wait(tmp_path: Path) -> None:
    from nfoforge.server.instance import Instance

    (tmp_path / "one.zip").write_bytes(plugin_zip())
    instance = Instance(default_paths().state_root)
    assert instance.acquire()
    try:
        out = _run("install", str(tmp_path / "one.zip"), "--yes")[1]
    finally:
        instance.release()
    assert "started again" in out
    assert "at next start" in _run("list")[1]


def test_reading_all_reads_each_once(store: PluginStore, site: Site) -> None:
    store.repositories.add(publish(site, "1.0"))
    repositories = Repositories(store.paths)
    repositories.read_all()
    asked = len(site.asked)
    repositories.read_all()
    assert len(site.asked) == asked


# --- NFO templates --------------------------------------------------------------


def _template(name: str = "Plain", **changes: Any) -> dict[str, Any]:
    file = {"url": "plain.txt", "sha256": SHA, "size": 10}
    return {"app": "nfoforge", "name": name} | file | changes


def test_a_repository_can_hold_templates_alone() -> None:
    document = {"schema": 1, "name": "Mine", "templates": [
        _template(summary="Short", author="Me"),
        _template("plain"),
        _template("Other", app="videoforge"),
        _template("Odd", sha256="x"),
        "nonsense",
    ]}  # fmt: skip
    index = read_index(
        json.dumps(document).encode(), "https://example.com/p/x.json", "nfoforge"
    )
    assert [(t.name, t.summary, t.author) for t in index.templates] == [
        ("Plain", "Short", "Me")
    ]
    assert index.templates[0].file.url == "https://example.com/p/plain.txt"
    said = " | ".join(index.problems)
    for part in ("plain: it is listed twice", "Odd: ", "Template 5"):
        assert part in said


def test_templates_are_indexed_and_read_as_they_are_described(
    tmp_path: Path, site: Site
) -> None:
    folder = tmp_path / "templates"
    folder.mkdir()
    (folder / "My NFO.txt").write_bytes("\ufeffHé {{ title }}\r\n".encode())
    (folder / "My NFO.md").write_text("Says\nthe title\n")
    index = write_index(tmp_path, "Mine")
    assert check_index(json.dumps(index).encode()) == []
    entry = index["templates"][0]
    assert entry["name"] == "My NFO" and entry["summary"] == "Says the title"
    assert entry["url"] == "templates/My%20NFO.txt"

    url = f"{site.url}/plugins.json"
    site.pages["/plugins.json"] = json.dumps(index).encode()
    site.pages["/templates/My%20NFO.txt"] = (folder / "My NFO.txt").read_bytes()
    repositories = Repositories(default_paths())
    assert as_public(repositories.add(url))["templates"] == 1
    assert repositories.template(url, "My NFO") == "Hé {{ title }}\n"
    with pytest.raises(IndexProblem, match="does not have"):
        repositories.template(url, "Another")
    site.pages["/templates/My%20NFO.txt"] += b"more"
    with pytest.raises(IndexProblem, match="not the file"):
        repositories.template(url, "My NFO")
