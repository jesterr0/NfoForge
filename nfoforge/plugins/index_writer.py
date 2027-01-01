"""Writing a plugin repository's index from a folder of plugin ZIPs and NFO
templates, for those who publish them: `nfoforge plugins index`.

Everything is read from the ZIPs, never imported or unpacked. What the plugin
says of itself comes from its manifest; a `NAME.md` beside `NAME.zip` is what
changed in that version.
"""

from __future__ import annotations

from datetime import UTC, datetime
import hashlib
from pathlib import Path
import re
import tomllib
from typing import Any
from urllib.parse import quote
import zipfile

from nfoforge.backend.template_selector import TEMPLATE_SUFFIX
from nfoforge.plugins.index import SCHEMA, IndexProblem, read_index, version_key
from nfoforge.plugins.install import MAX_PLUGIN_BYTES
from nfoforge.plugins.loader import LOCAL_MANIFEST
from nfoforge.plugins.repositories import APP

TEMPLATES = "templates"
_MAX_MANIFEST = 64 * 1024
# plugin-1.0-cp313-win_amd64.zip, for what the names inside do not say
_NAME_TAG = re.compile(r"-cp3(\d+)-([a-z0-9]+_[a-z0-9_]+)$")
_WINDOWS = re.compile(r"\.cp3(\d+)-(win_[a-z0-9]+|win32)\.pyd$")
_LINUX = re.compile(r"\.cpython-3(\d+)-([a-z0-9_]+)-linux-(?:gnu|musl)\w*\.so$")


def write_index(folder: Path, name: str, base_url: str = "") -> dict[str, Any]:
    """The index of the ZIPs in `folder` and the NFO templates in its
    `templates` folder. Without `base_url` their addresses are their file
    names, for an index kept beside them."""
    archives = sorted(folder.glob("*.zip"))
    templates = sorted((folder / TEMPLATES).glob(f"*{TEMPLATE_SUFFIX}"))
    if not archives and not templates:
        raise IndexProblem(f"There is no ZIP in {folder}, and no template")
    plugins: dict[str, dict[str, Any]] = {}
    versions: dict[tuple[str, str], dict[str, Any]] = {}
    for archive in archives:
        try:
            _add(archive, base_url, plugins, versions)
        except (IndexProblem, OSError, zipfile.BadZipFile) as error:
            raise IndexProblem(f"{archive.name}: {error}") from error
    for plugin in plugins.values():
        plugin["versions"].sort(key=lambda v: version_key(v["version"]), reverse=True)
        newest = plugin["versions"][0].pop("about")
        for older in plugin["versions"][1:]:
            del older["about"]
        plugin |= {key: value for key, value in newest.items() if value}
        plugin["versions"] = plugin.pop("versions")  # last, below what it is
    index = {"schema": SCHEMA, "name": name, "plugins": list(plugins.values())}
    if templates:
        index["templates"] = [_template(path, base_url) for path in templates]
    return index


def _template(path: Path, base_url: str) -> dict[str, Any]:
    entry: dict[str, Any] = {"app": APP, "name": path.stem}
    about = path.with_suffix(".md")
    if about.is_file():
        entry["summary"] = " ".join(about.read_text(encoding="utf-8").split())
    return entry | _file(path, f"{TEMPLATES}/{path.name}", base_url)


def _file(path: Path, name: str, base_url: str) -> dict[str, Any]:
    return {
        "url": f"{base_url.rstrip('/')}/{quote(name)}" if base_url else quote(name),
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "size": path.stat().st_size,
    }


def _add(
    archive: Path,
    base_url: str,
    plugins: dict[str, dict[str, Any]],
    versions: dict[tuple[str, str], dict[str, Any]],
) -> None:
    if archive.stat().st_size > MAX_PLUGIN_BYTES:
        raise IndexProblem("it is larger than a plugin may be")
    with zipfile.ZipFile(archive) as opened:
        manifest = _manifest(opened)
        python, platform = _made_for(archive.stem, opened.namelist())
    texts = {
        key: value.strip()
        for key in ("id", "name", "version", "summary", "author", "homepage", "min_app")
        if isinstance(value := manifest.get(key, ""), str)
    }
    plugin_id, version = texts.get("id", ""), texts.get("version", "")
    api = manifest.get("api_version")
    if not plugin_id or not version or not isinstance(api, int):
        raise IndexProblem(
            f"its {LOCAL_MANIFEST} must have an id, a version and an api_version"
        )
    file = _file(archive, archive.name, base_url)
    if python:
        file |= {"python": python, "platform": platform}
    known: dict[str, Any] | None = versions.get((plugin_id, version))
    if known is None:
        known = {"version": version, "api": api}
        if texts["min_app"]:
            known["min_app"] = texts["min_app"]
        stamp = datetime.fromtimestamp(archive.stat().st_mtime, UTC)
        known["date"] = f"{stamp:%Y-%m-%d}"
        known["files"] = []
        known["about"] = {k: texts[k] for k in ("summary", "author", "homepage")}
        known["about"]["name"] = texts["name"]
        versions[plugin_id, version] = known
        plugins.setdefault(
            plugin_id, {"app": APP, "id": plugin_id, "name": plugin_id, "versions": []}
        )["versions"].append(known)
    if any(
        (other.get("python"), other.get("platform"))
        == (file.get("python"), file.get("platform"))
        for other in known["files"]
    ):
        raise IndexProblem(f"another ZIP is {plugin_id} {version} for the same system")
    known["files"].append(file)
    changes = archive.with_suffix(".md")
    if changes.is_file():
        known["changes"] = changes.read_text(encoding="utf-8").strip()


def _manifest(opened: zipfile.ZipFile) -> dict[str, Any]:
    """The manifest, at the ZIP's root or in its one folder, as an install
    looks for it."""
    found = [
        info
        for info in opened.infolist()
        if info.filename.split("/")[-1] == LOCAL_MANIFEST
        and info.filename.count("/") <= 1
    ]
    found.sort(key=lambda info: info.filename.count("/"))
    if not found:
        raise IndexProblem(f"there is no {LOCAL_MANIFEST} in it")
    if len(found) > 1 and "/" in found[0].filename:
        raise IndexProblem("it holds more than one plugin")
    if found[0].file_size > _MAX_MANIFEST:
        raise IndexProblem(f"its {LOCAL_MANIFEST} is too large")
    try:
        return tomllib.loads(opened.read(found[0]).decode("utf-8"))
    except ValueError as error:
        raise IndexProblem(f"its {LOCAL_MANIFEST} cannot be read: {error}") from error


def _made_for(stem: str, names: list[str]) -> tuple[str, str]:
    """The Python and system a compiled plugin was made for, blank for any."""
    if tag := _NAME_TAG.search(stem):
        return f"3.{tag[1]}", tag[2]
    compiled = [name for name in names if name.endswith((".pyd", ".so"))]
    found: set[tuple[str, str]] = set()
    for name in compiled:
        if tag := _WINDOWS.search(name):
            found.add((f"3.{tag[1]}", tag[2]))
        elif tag := _LINUX.search(name):
            found.add((f"3.{tag[1]}", f"linux_{tag[2]}"))
        else:
            found.add(("", ""))
    if not found:
        return "", ""
    if len(found) > 1 or ("", "") in found:
        raise IndexProblem(
            "it is compiled, and its files do not say for which one system. Say so "
            "in its name, e.g. my-plugin-1.0-cp313-win_amd64.zip"
        )
    return found.pop()


def check_index(document: bytes) -> list[str]:
    """What NfoForge itself would leave out of the index."""
    return list(read_index(document, "https://example.com/plugins.json", APP).problems)
