"""The plugin repositories somebody added, and fetching from them.

Kept in one file in the data folder, outside every profile: a repository's
token is a credential, and a shared profile must not carry it. None is there
until somebody adds one, since adding one is trusting whoever runs it.
"""

from __future__ import annotations

from collections.abc import Callable, Generator, Iterator, Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import asdict, dataclass, field, replace
import hashlib
import json
import os
from pathlib import Path
import threading
import time
from typing import Any
from urllib.parse import urljoin

import niquests

from nfoforge.backend.utils.http_client import new_http_session
from nfoforge.config.paths import AppPaths
from nfoforge.config.persistence import atomic_write_text
from nfoforge.plugins.index import (
    MAX_INDEX_BYTES,
    IndexProblem,
    PluginFile,
    RepositoryIndex,
    check_url,
    origin,
    read_index,
)
from nfoforge.plugins.install import MAX_PLUGIN_BYTES

APP = "nfoforge"
"""What an index calls this program."""
FILE = "plugin-repositories.json"
FRESH_SECONDS = 60 * 60
BACKGROUND_SECONDS = 24 * 60 * 60
"""Between two looks for updates that nobody asked for."""
_TIMEOUT = 20
MAX_TEMPLATE_BYTES = 1024 * 1024
_MAX_REDIRECTS = 5
_CHUNK = 64 * 1024


@dataclass(frozen=True, slots=True)
class Repository:
    url: str
    name: str = ""
    """What its index called itself when it was last read."""
    token: str = field(default="", repr=False)


@dataclass(frozen=True, slots=True)
class Source:
    """Where an installed plugin came from. Only that repository updates it."""

    repository: str
    version: str


@dataclass(slots=True)
class PluginSettings:
    repositories: list[Repository] = field(default_factory=list)
    sources: dict[str, Source] = field(default_factory=dict)
    disabled: set[str] = field(default_factory=set)
    """Plugins that are left alone at the next start, by id."""


class PluginSettingsFile:
    """`plugin-repositories.json`, read each time it is asked for."""

    _lock = threading.RLock()

    def __init__(self, paths: AppPaths) -> None:
        self.path = paths.config_dir / FILE

    def read(self) -> PluginSettings:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            return PluginSettings(
                [Repository(**item) for item in data.get("repositories", [])],
                {key: Source(**item) for key, item in data.get("sources", {}).items()},
                set(data.get("disabled", [])),
            )
        except FileNotFoundError:
            return PluginSettings()
        except (OSError, ValueError, TypeError, AttributeError) as error:
            # not taken for empty: the next change would then write over it
            raise IndexProblem(f"{self.path} cannot be read: {error}") from error

    @contextmanager
    def change(self) -> Generator[PluginSettings]:
        """The settings to change; written when the block ends without an error."""
        with self._lock:
            settings = self.read()
            yield settings
            atomic_write_text(
                self.path,
                json.dumps(
                    {
                        "repositories": [asdict(r) for r in settings.repositories],
                        "sources": {
                            key: asdict(source)
                            for key, source in sorted(settings.sources.items())
                        },
                        "disabled": sorted(settings.disabled),
                    },
                    indent=2,
                ),
            )
            if os.name != "nt":
                self.path.chmod(0o600)


def disabled_plugins(paths: AppPaths) -> frozenset[str]:
    """The plugins that are turned off. None when that cannot be read: a broken
    file must not keep NfoForge from starting."""
    try:
        return frozenset(PluginSettingsFile(paths).read().disabled)
    except IndexProblem:
        return frozenset()


type SessionFactory = Callable[[], niquests.Session]


@dataclass(frozen=True, slots=True)
class Read:
    """One repository, as it was last read."""

    repository: Repository
    index: RepositoryIndex | None = None
    problem: str = ""
    at: float = 0.0


class Repositories:
    def __init__(
        self, paths: AppPaths, new_session: SessionFactory = new_http_session
    ) -> None:
        self.file = PluginSettingsFile(paths)
        self._new_session = new_session
        self._cache: dict[Repository, Read] = {}

    def add(self, url: str, token: str = "") -> Read:
        """Add a repository, or change one's token, once it could be read."""
        url = check_url(url.strip())
        found = self._fetch_index(Repository(url, token=token.strip()))
        if found.index is None:
            raise IndexProblem(found.problem)
        repository = replace(found.repository, name=found.index.name)
        with self.file.change() as settings:
            at = next(
                (i for i, r in enumerate(settings.repositories) if r.url == url), None
            )
            if at is None:
                settings.repositories.append(repository)
            else:
                settings.repositories[at] = repository
        found = replace(found, repository=repository)
        self._cache[repository] = found
        return found

    def remove(self, url: str) -> None:
        """Its plugins stay; they are just not updated any more."""
        with self.file.change() as settings:
            kept = [r for r in settings.repositories if r.url != url]
            if len(kept) == len(settings.repositories):
                raise IndexProblem("There is no such repository")
            settings.repositories = kept

    def read_all(self, *, fresh: bool = False, background: bool = False) -> list[Read]:
        """Every repository's index, in the order they were added. One read in
        the last hour is not read again unless `fresh`. In the `background` it is
        once a day, and once an hour for one that could not be read."""
        repositories = self.file.read().repositories
        now = time.monotonic()

        def current(repository: Repository) -> Read:
            known = self._cache.get(repository)
            if known and not fresh:
                if known.index:
                    lasts = BACKGROUND_SECONDS if background else FRESH_SECONDS
                else:
                    lasts = FRESH_SECONDS if background else 0
                if now - known.at < lasts:
                    return known
            read = self._fetch_index(repository)
            self._cache[repository] = read
            return read

        if not repositories:
            return []
        with ThreadPoolExecutor(max_workers=min(8, len(repositories))) as pool:
            return list(pool.map(current, repositories))

    def download(self, repository: Repository, file: PluginFile, to: Path) -> None:
        """Fetch a plugin's ZIP and check that it is the one the index means."""
        if file.size > MAX_PLUGIN_BYTES:
            raise IndexProblem("The file is larger than a plugin may be")
        with open(to, "wb") as sink:
            for chunk in self._checked(repository, file):
                sink.write(chunk)

    def template(self, url: str, name: str) -> str:
        """The text of a template that the repository at `url` has."""
        read = next((r for r in self.read_all() if r.repository.url == url), None)
        found = next(
            (
                t
                for t in (read.index.templates if read and read.index else ())
                if t.name == name
            ),
            None,
        )
        if read is None or found is None:
            raise IndexProblem("The repository does not have this template any more")
        if found.file.size > MAX_TEMPLATE_BYTES:
            raise IndexProblem("The file is larger than a template may be")
        raw = b"".join(self._checked(read.repository, found.file))
        try:
            return raw.decode("utf-8-sig").replace("\r\n", "\n")
        except UnicodeError:
            raise IndexProblem("The file is not a text in UTF-8") from None

    def _checked(self, repository: Repository, file: PluginFile) -> Iterator[bytes]:
        """The file's bytes. Raises at their end unless they are the file the
        index means, so they are not to be used before that."""
        digest = hashlib.sha256()
        written = 0
        for chunk in self._stream(repository, file.url):
            written += len(chunk)
            if written > file.size:
                break
            digest.update(chunk)
            yield chunk
        if written != file.size or digest.hexdigest() != file.sha256:
            raise IndexProblem(
                "What was downloaded is not the file the repository describes "
                "(its size or sha256 differs), so it was not opened"
            )

    def _fetch_index(self, repository: Repository) -> Read:
        try:
            raw = bytearray()
            for chunk in self._stream(repository, repository.url):
                raw += chunk
                if len(raw) > MAX_INDEX_BYTES:
                    raise IndexProblem("The file is too large for a repository's index")
            index = read_index(bytes(raw), repository.url, APP)
        except IndexProblem as error:
            return Read(repository, problem=str(error), at=time.monotonic())
        return Read(repository, index, at=time.monotonic())

    def _stream(self, repository: Repository, url: str) -> Iterator[bytes]:
        """What is at `url`. Redirects are followed by hand: the token goes to
        the repository's own host and no other, and HTTPS is never left."""
        home = origin(repository.url)
        secure = home[0] == "https"
        try:
            with self._new_session() as session:
                for _ in range(_MAX_REDIRECTS + 1):
                    check_url(url)
                    if secure and origin(url)[0] != "https":
                        raise IndexProblem("The repository leads away from https://")
                    headers = {"Accept-Encoding": "identity"}
                    if repository.token and origin(url) == home:
                        headers["Authorization"] = f"Bearer {repository.token}"
                    response = session.get(
                        url,
                        headers=headers,
                        timeout=_TIMEOUT,
                        allow_redirects=False,
                        stream=True,
                    )
                    with response:
                        if response.is_redirect:
                            target = response.headers.get("location") or ""
                            url = urljoin(url, str(target))
                            continue
                        if response.status_code != 200:
                            raise IndexProblem(_refusal(response.status_code))
                        yield from response.iter_content(_CHUNK)
                        return
        except niquests.exceptions.RequestException as error:
            # its text may hold a signed address
            raise IndexProblem(
                f"It could not be reached ({type(error).__name__})"
            ) from None
        raise IndexProblem("It leads from one address to another without end")


def _refusal(status: int | None) -> str:
    if status in (401, 403):
        return f"It asks for a token, or refuses the one given (HTTP {status})"
    if status == 404:
        return "There is nothing at its address (HTTP 404); a private one needs a token"
    return f"It answered with HTTP {status}"


def as_public(read: Read) -> dict[str, Any]:
    """A repository for showing: whether it has a token, never the token."""
    index = read.index
    return {
        "url": read.repository.url,
        "name": (index and index.name) or read.repository.name or read.repository.url,
        "token_set": bool(read.repository.token),
        "problem": read.problem,
        "left_out": list(index.problems) if index else [],
        "plugins": len(index.plugins) if index else 0,
        "templates": len(index.templates) if index else 0,
    }


def named(repositories: Sequence[Repository], url: str) -> str:
    """A repository's name by its address, for one that may be gone."""
    return next((r.name for r in repositories if r.url == url and r.name), url)
