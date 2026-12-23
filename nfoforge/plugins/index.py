"""Reading a plugin repository's index: one JSON file saying which plugins it
has, in which versions, and where each version's ZIP is.

Nothing of NfoForge is imported here, so that another program that takes
plugins the same way can use this file as it is. An index is somebody else's
text: whatever does not have the shape described in
docs/view/plugins/repositories.md is left out, or refused, before it is used.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
import ipaddress
import json
import re
import sys
import sysconfig
from typing import Any, cast
from urllib.parse import urljoin, urlsplit

SCHEMA = 1
MAX_INDEX_BYTES = 4 * 1024 * 1024

_ID = re.compile(r"[a-z0-9]+(?:[._-][a-z0-9]+)*")
_SHA256 = re.compile(r"[0-9a-f]{64}")
_VERSION = re.compile(r"v?(\d+(?:\.\d+)*)[-._+]?(.*)", re.IGNORECASE)


class IndexProblem(Exception):
    """A repository, or something in it, cannot be used; the message says why."""


@dataclass(frozen=True, slots=True)
class PluginFile:
    url: str
    sha256: str
    size: int
    python: str = ""
    """"3.13" for a compiled plugin; blank for any."""
    platform: str = ""
    """As `this_platform()` gives it; blank for any."""


@dataclass(frozen=True, slots=True)
class PluginVersion:
    version: str
    api: int
    files: tuple[PluginFile, ...]
    min_app: str = ""
    date: str = ""
    changes: str = ""


@dataclass(frozen=True, slots=True)
class IndexedPlugin:
    plugin_id: str
    name: str
    versions: tuple[PluginVersion, ...]
    """Newest first."""
    summary: str = ""
    author: str = ""
    homepage: str = ""


@dataclass(frozen=True, slots=True)
class IndexedTemplate:
    """An NFO template: a text, copied by whoever wants it."""

    name: str
    file: PluginFile
    summary: str = ""
    author: str = ""


@dataclass(frozen=True, slots=True)
class RepositoryIndex:
    name: str
    plugins: tuple[IndexedPlugin, ...]
    problems: tuple[str, ...] = ()
    """What was left out, and why."""
    templates: tuple[IndexedTemplate, ...] = ()


@dataclass(frozen=True, slots=True)
class System:
    """What a plugin has to fit."""

    app_version: str
    api: int
    python: str = f"{sys.version_info.major}.{sys.version_info.minor}"
    platform: str = field(default_factory=lambda: this_platform())


@dataclass(frozen=True, slots=True)
class Choice:
    """The newest version of a plugin that fits, or why none does."""

    version: PluginVersion | None = None
    file: PluginFile | None = None
    newer: str = ""
    """A newer version there is that does not fit, and why: "2.0 needs ..."."""


def this_platform() -> str:
    """win_amd64, linux_x86_64, macosx_arm64, ...: no version of macOS."""
    name = sysconfig.get_platform().replace("-", "_").replace(".", "_")
    return re.sub(r"^macosx_\d+(?:_\d+)*_", "macosx_", name)


def version_key(version: str) -> tuple[tuple[int, ...], bool, tuple[Any, ...]]:
    """Sorts versions: 1.10 after 1.9, and 1.0rc1 before 1.0."""
    match = _VERSION.fullmatch(version.strip())
    if match is None:
        return (), False, ()
    numbers = [int(part) for part in match[1].split(".")]
    while numbers and not numbers[-1]:
        numbers.pop()
    # numbers in what follows by their value, and never beside a word
    rest = tuple(
        (1, int(part), "") if part.isdigit() else (0, 0, part.lower())
        for part in re.findall(r"\d+|[a-z]+", match[2], re.IGNORECASE)
    )
    return tuple(numbers), not rest, rest


def is_newer(version: str, than: str) -> bool:
    return version_key(version) > version_key(than)


def check_url(url: str) -> str:
    """HTTPS, or plain HTTP for this machine and the local network."""
    try:
        parts = urlsplit(url)
        host = parts.hostname or ""
        _ = parts.port
    except ValueError:
        raise IndexProblem(f"{url!r} is not an address") from None
    if parts.scheme not in ("http", "https") or not host:
        raise IndexProblem("The address must start with https://")
    if parts.username or parts.password:
        raise IndexProblem("The address holds a password; give a token instead")
    if parts.scheme == "http" and not _is_nearby(host):
        raise IndexProblem(f"{host} must be reached with https://")
    return url


def _is_nearby(host: str) -> bool:
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        # a name with no dot is only ever looked up on the local network
        return "." not in host or host.endswith((".local", ".lan", ".home.arpa"))
    return address.is_loopback or address.is_private or address.is_link_local


def origin(url: str) -> tuple[str, str, int]:
    parts = urlsplit(url)
    port = parts.port or (443 if parts.scheme == "https" else 80)
    return parts.scheme, (parts.hostname or "").lower(), port


def read_index(raw: bytes, url: str, app: str) -> RepositoryIndex:
    """The plugins for `app` in the index that was read from `url`. A plugin or
    version that is not described properly is left out and said so."""
    try:
        document = json.loads(raw)
    except ValueError as error:
        raise IndexProblem("This is not a plugin repository (no JSON)") from error
    if not isinstance(document, dict) or not any(
        isinstance(document.get(kind), list) for kind in ("plugins", "templates")
    ):
        raise IndexProblem("This is not a plugin repository (it lists no plugins)")
    data = cast("dict[str, Any]", document)
    if data.get("schema") != SCHEMA:
        raise IndexProblem(
            f"Its format is {data.get('schema')!r}, which is not known here; "
            "a newer version may read it"
        )
    plugins: dict[str, IndexedPlugin] = {}
    problems: list[str] = []
    for number, entry in enumerate(_list(data, "plugins"), 1):
        if isinstance(entry, dict) and entry.get("app") != app:
            continue
        try:
            plugin = _plugin(entry, url, problems)
            if plugin.plugin_id in plugins:
                raise IndexProblem("it is listed twice")
        except IndexProblem as error:
            named = entry.get("id") if isinstance(entry, dict) else None
            problems.append(f"{named or f'Plugin {number}'}: {error}")
        else:
            plugins[plugin.plugin_id] = plugin
    templates: dict[str, IndexedTemplate] = {}
    for number, entry in enumerate(_list(data, "templates"), 1):
        if isinstance(entry, dict) and entry.get("app") != app:
            continue
        try:
            template = _template(entry, url)
            if template.name.casefold() in templates:
                raise IndexProblem("it is listed twice")
        except IndexProblem as error:
            named = entry.get("name") if isinstance(entry, dict) else None
            problems.append(f"{named or f'Template {number}'}: {error}")
        else:
            templates[template.name.casefold()] = template
    return RepositoryIndex(
        name=_text(data, "name", 100) or urlsplit(url).hostname or url,
        plugins=tuple(plugins.values()),
        problems=tuple(problems),
        templates=tuple(templates.values()),
    )


def _template(entry: object, url: str) -> IndexedTemplate:
    if not isinstance(entry, dict):
        raise IndexProblem("it is not described")
    data = cast("dict[str, Any]", entry)
    name = _text(data, "name", 100)
    if not name:
        raise IndexProblem("it has no name")
    return IndexedTemplate(
        name=name,
        file=_file(entry, url, name),
        summary=_text(data, "summary", 500),
        author=_text(data, "author", 100),
    )


def _plugin(entry: object, url: str, problems: list[str]) -> IndexedPlugin:
    if not isinstance(entry, dict):
        raise IndexProblem("it is not described")
    data = cast("dict[str, Any]", entry)
    plugin_id = _text(data, "id", 200)
    if not _ID.fullmatch(plugin_id):
        raise IndexProblem("its id is not one")
    versions: list[PluginVersion] = []
    for given in _list(data, "versions"):
        try:
            versions.append(_version(given, url))
        except IndexProblem as error:
            problems.append(f"{plugin_id}: {error}")
    if not versions:
        raise IndexProblem("it has no version that can be used")
    versions.sort(key=lambda version: version_key(version.version), reverse=True)
    homepage = _text(data, "homepage", 500)
    return IndexedPlugin(
        plugin_id=plugin_id,
        name=_text(data, "name", 100) or plugin_id,
        versions=tuple(versions),
        summary=_text(data, "summary", 500),
        author=_text(data, "author", 100),
        # it becomes a link, so nothing but a web address
        homepage=homepage if homepage.startswith(("https://", "http://")) else "",
    )


def _version(entry: object, url: str) -> PluginVersion:
    if not isinstance(entry, dict):
        raise IndexProblem("one of its versions is not described")
    data = cast("dict[str, Any]", entry)
    version = _text(data, "version", 50)
    if not version_key(version)[0] and not _VERSION.fullmatch(version):
        raise IndexProblem(f"{version!r} is not a version")
    api = data.get("api")
    if not isinstance(api, int) or isinstance(api, bool):
        raise IndexProblem(f"{version} does not say its plugin API")
    files = tuple(_file(given, url, version) for given in _list(data, "files"))
    if not files:
        raise IndexProblem(f"{version} has no file")
    return PluginVersion(
        version=version,
        api=api,
        files=files,
        min_app=_text(data, "min_app", 50),
        date=_text(data, "date", 40),
        changes=_text(data, "changes", 20_000),
    )


def _file(entry: object, url: str, version: str) -> PluginFile:
    if not isinstance(entry, dict):
        raise IndexProblem(f"a file of {version} is not described")
    data = cast("dict[str, Any]", entry)
    address = _text(data, "url", 2000)
    sha256 = _text(data, "sha256", 64).lower()
    size = data.get("size")
    if not address:
        raise IndexProblem(f"a file of {version} has no address")
    if not _SHA256.fullmatch(sha256):
        raise IndexProblem(f"a file of {version} has no sha256")
    if not isinstance(size, int) or isinstance(size, bool) or size <= 0:
        raise IndexProblem(f"a file of {version} has no size")
    return PluginFile(
        url=check_url(urljoin(url, address)),
        sha256=sha256,
        size=size,
        python=_text(data, "python", 10),
        platform=_text(data, "platform", 50),
    )


def _text(data: Mapping[str, Any], key: str, longest: int) -> str:
    value = data.get(key)
    return value.strip()[:longest] if isinstance(value, str) else ""


def _list(data: Mapping[str, Any], key: str) -> Sequence[object]:
    value = data.get(key)
    return value if isinstance(value, list) else ()


def choose(plugin: IndexedPlugin, system: System) -> Choice:
    """The newest version that fits. A version that is not final is only chosen
    when there is no other."""
    newer = ""
    ordered = sorted(plugin.versions, key=lambda v: not version_key(v.version)[1])
    for version in ordered:
        problem, file = _fit(version, system)
        if file is not None:
            return Choice(version, file, newer)
        newer = newer or f"{version.version} {problem}"
    return Choice(newer=newer)


def _fit(version: PluginVersion, system: System) -> tuple[str, PluginFile | None]:
    """The file for this system, or why there is none."""
    if version.api != system.api:
        age = "an older" if version.api < system.api else "a newer"
        return f"is made for {age} version of the program", None
    if version.min_app and is_newer(version.min_app, system.app_version):
        return f"needs version {version.min_app} of the program", None
    fitting = [
        file
        for file in version.files
        if file.python in ("", system.python) and file.platform in ("", system.platform)
    ]
    if not fitting:
        return (
            f"has no file for this system (Python {system.python}, {system.platform})",
            None,
        )
    # one made for this system before one for any
    return "", max(fitting, key=lambda file: bool(file.python) + bool(file.platform))
