"""The plugins in the data folder: what is there, and changing it.

A change is prepared here and carried out by `apply_changes` at the next start,
before any plugin is imported: Windows cannot replace a compiled plugin while
it is loaded, and a new one is only loaded by a start anyway. Until then it can
be taken back. Installing itself, and keeping the copy that is replaced, is
`install.py`'s, which the desktop app uses too.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import shutil
import tempfile
import threading

from nfoforge.config.layout_migration import CopyPolicy, copy_ignored_names
from nfoforge.config.paths import AppPaths, dev_plugin_dirs
from nfoforge.exceptions import PluginError
from nfoforge.logger.nfo_forge_logger import LOG
from nfoforge.plugins.api import PLUGIN_API_VERSION
from nfoforge.plugins.index import (
    IndexedPlugin,
    IndexProblem,
    PluginVersion,
    System,
    choose,
    is_newer,
)
from nfoforge.plugins.install import (
    MAX_PLUGIN_BYTES,
    PluginCandidate,
    PluginInstallError,
    archive_plugin,
    extracted_archive,
    inspect_folder,
    install,
    resolve_conflict,
)
from nfoforge.plugins.loader import (
    LOCAL_MANIFEST,
    declared_plugins,
    read_local_manifest,
)
from nfoforge.plugins.repositories import (
    PluginSettingsFile,
    Read,
    Repositories,
    Source,
    named,
)
from nfoforge.version import __version__

PENDING_DIR_NAME = ".pending"
"""Inside the plugins folder, to be on the same drive. The loader looks for a
manifest one level down and finds none here."""
_CHANGE = "change.json"


def this_system() -> System:
    return System(app_version=str(__version__), api=PLUGIN_API_VERSION)


@dataclass(frozen=True, slots=True)
class Change:
    """Something that happens at the next start."""

    plugin_id: str
    kind: str
    """"install" or "remove"."""
    name: str = ""
    version: str = ""
    repository: str = ""


@dataclass(frozen=True, slots=True)
class InstalledRow:
    plugin_id: str
    name: str
    version: str
    folder: str
    """Its folder's name; blank for one that is only going to be installed."""
    enabled: bool = True
    shipped: bool = False
    """An example that comes with NfoForge: it cannot be removed."""
    source: str = ""
    """The name of the repository it came from, or blank."""
    change: Change | None = None
    problem: str = ""


@dataclass(frozen=True, slots=True)
class CatalogRow:
    plugin: IndexedPlugin
    repository: str
    repository_name: str
    version: PluginVersion | None
    """The newest that fits, or None."""
    newer: str
    """A version that does not fit, and why."""
    installed: str | None
    """The version that is installed ("" when it does not say), or None."""
    state: str
    """"new", "current", "update", "replace" (installed by hand), "elsewhere"
    (installed from another repository) or "unfit"."""


@dataclass(frozen=True, slots=True)
class ZipDetails:
    """What is in a ZIP that somebody is about to install."""

    plugin_id: str
    name: str
    version: str
    sha256: str
    replaces: str | None
    """The version it replaces ("" when that does not say), or None."""


class PluginStore:
    _lock = threading.RLock()

    def __init__(
        self, paths: AppPaths, repositories: Repositories | None = None
    ) -> None:
        self.paths = paths
        self.file = PluginSettingsFile(paths)
        self.repositories = repositories or Repositories(paths)
        self._pending = paths.plugins / PENDING_DIR_NAME

    # --- what is there -----------------------------------------------------

    def installed(self) -> list[InstalledRow]:
        settings = self.file.read()
        changes = {change.plugin_id: change for change in self.changes()}
        rows: list[InstalledRow] = []
        for folder, shipped in (
            (self.paths.plugins, False),
            (self.paths.plugin_examples, True),
        ):
            for found in declared_plugins(folder):
                if any(row.plugin_id == found.plugin_id for row in rows):
                    continue
                source = settings.sources.get(found.plugin_id)
                name, version, problem = found.plugin_id, "", ""
                try:
                    manifest = read_local_manifest(
                        found.root, found.root / LOCAL_MANIFEST
                    )
                    name, version = manifest.name or name, manifest.version
                except PluginError as error:
                    problem = str(error)
                rows.append(
                    InstalledRow(
                        plugin_id=found.plugin_id,
                        name=name,
                        version=version or (source.version if source else ""),
                        folder=found.root.name,
                        enabled=found.plugin_id not in settings.disabled,
                        shipped=shipped,
                        source=named(settings.repositories, source.repository)
                        if source and not shipped
                        else "",
                        change=changes.pop(found.plugin_id, None),
                        problem=problem,
                    )
                )
        rows.extend(
            InstalledRow(
                plugin_id=change.plugin_id,
                name=change.name or change.plugin_id,
                version=change.version,
                folder="",
                change=change,
            )
            for change in changes.values()
            if change.kind == "install"
        )
        return sorted(rows, key=lambda row: (row.shipped, row.name.casefold()))

    def updates(self) -> list[CatalogRow]:
        """The updates there are, but for those that only wait for the next
        start. Reads each repository at most once a day."""
        if dev_plugin_dirs():
            return []
        waiting = {change.plugin_id for change in self.changes()}
        return [
            row
            for row in self.catalog(background=True)[1]
            if row.state == "update" and row.plugin.plugin_id not in waiting
        ]

    def catalog(
        self, *, fresh: bool = False, background: bool = False
    ) -> tuple[list[Read], list[CatalogRow]]:
        """What the repositories have, and what each would do here."""
        reads = self.repositories.read_all(fresh=fresh, background=background)
        sources = self.file.read().sources
        installed = {row.plugin_id: row for row in self.installed()}
        system = this_system()
        rows: list[CatalogRow] = []
        for read in reads:
            for plugin in read.index.plugins if read.index else ():
                choice = choose(plugin, system)
                row = installed.get(plugin.plugin_id)
                rows.append(
                    CatalogRow(
                        plugin=plugin,
                        repository=read.repository.url,
                        repository_name=read.repository.name,
                        version=choice.version,
                        newer=choice.newer,
                        installed=row.version if row else None,
                        state=_state(
                            choice.version,
                            row,
                            sources.get(plugin.plugin_id),
                            read.repository.url,
                        ),
                    )
                )
        rows.sort(key=lambda row: row.plugin.name.casefold())
        return reads, rows

    def changes(self) -> list[Change]:
        found: list[Change] = []
        for folder in sorted(self._pending.glob(f"*/{_CHANGE}")):
            if folder.parent.name.startswith("."):
                continue  # one that was still being prepared
            try:
                found.append(Change(**json.loads(folder.read_text(encoding="utf-8"))))
            except (OSError, ValueError, TypeError) as error:
                LOG.warning(LOG.LOG_SOURCE.BE, f"Plugin change {folder}: {error}")
        return found

    # --- preparing changes ---------------------------------------------------

    def install_from_catalog(
        self, repository: str, plugin_id: str, version: str
    ) -> Change:
        """Fetch what `catalog` offered, for the next start. `version` is the
        one somebody agreed to; a newer one since then is asked about again."""
        self._require_own_folder()
        row = next(
            (
                row
                for row in self.catalog()[1]
                if row.repository == repository and row.plugin.plugin_id == plugin_id
            ),
            None,
        )
        if row is None:
            raise IndexProblem("The repository does not have this plugin any more")
        if row.state == "elsewhere":
            raise IndexProblem(
                "It was installed from another repository, and only that one can "
                "update it. Remove it first to install it from here"
            )
        if row.version is None:
            raise IndexProblem(f"It does not fit: {row.newer}")
        if row.version.version != version:
            raise IndexProblem(
                f"The repository now has {row.version.version}; look at it again"
            )
        source = next(
            r for r in self.file.read().repositories if r.url == row.repository
        )
        file = choose(row.plugin, this_system()).file
        assert file is not None  # noqa: S101 - it goes with the version
        with tempfile.TemporaryDirectory(prefix="nfoforge-plugin-") as folder:
            archive = Path(folder) / f"{plugin_id}.zip"
            self.repositories.download(source, file, archive)
            with extracted_archive(archive) as candidate:
                if candidate.plugin_id != plugin_id:
                    raise IndexProblem(
                        f"The file holds another plugin, {candidate.plugin_id!r}"
                    )
                return self._stage(
                    candidate,
                    Change(plugin_id, "install", row.plugin.name, version, repository),
                )

    def inspect_zip(self, archive: Path) -> ZipDetails:
        with extracted_archive(archive) as candidate:
            replaces = resolve_conflict(candidate, self.paths)
            return ZipDetails(
                plugin_id=candidate.plugin_id,
                name=candidate.name or candidate.plugin_id,
                version=candidate.version,
                sha256=_sha256(archive),
                replaces=None if replaces is None else _version_at(replaces),
            )

    def install_zip(self, archive: Path, sha256: str) -> Change:
        """Install a ZIP for the next start; `sha256` is of the one that was
        looked at."""
        self._require_own_folder()
        if _sha256(archive) != sha256:
            raise PluginInstallError("This is not the ZIP that was looked at")
        with extracted_archive(archive) as candidate:
            return self._stage(
                candidate,
                Change(
                    candidate.plugin_id, "install", candidate.name, candidate.version
                ),
            )

    def remove(self, plugin_id: str) -> Change:
        self._require_own_folder()
        row = next(
            (r for r in self.installed() if r.plugin_id == plugin_id and r.folder), None
        )
        if row is None:
            raise PluginInstallError(f"There is no plugin {plugin_id!r} here")
        if row.shipped:
            raise PluginInstallError(
                "It comes with NfoForge and cannot be removed. Turn it off instead"
            )
        change = Change(plugin_id, "remove", row.name, row.version)
        with self._staging(change):
            pass
        return change

    def enable(self, plugin_id: str, enabled: bool) -> None:
        """Whether it is loaded, from the next start on."""
        if not any(row.plugin_id == plugin_id for row in self.installed()):
            raise PluginInstallError(f"There is no plugin {plugin_id!r} here")
        with self.file.change() as settings:
            (settings.disabled.discard if enabled else settings.disabled.add)(plugin_id)

    def take_back(self, plugin_id: str) -> None:
        """Forget a change that was not carried out yet."""
        with self._lock:
            if all(change.plugin_id != plugin_id for change in self.changes()):
                raise PluginInstallError("There is no change to take back")
            shutil.rmtree(self._pending / plugin_id)

    def _require_own_folder(self) -> None:
        if dev_plugin_dirs():
            raise PluginInstallError(
                "Plugins are loaded from a development folder "
                "(NFOFORGE_DEV_PLUGINS), which is left alone"
            )

    def _stage(self, candidate: PluginCandidate, change: Change) -> Change:
        if candidate.api_version not in (None, PLUGIN_API_VERSION):
            raise PluginInstallError(
                f"It is made for plugin API {candidate.api_version}, and this "
                f"NfoForge has {PLUGIN_API_VERSION}"
            )
        # refused now, not at the next start
        resolve_conflict(candidate, self.paths)
        with self._staging(change) as folder:
            shutil.copytree(
                candidate.root,
                folder / candidate.directory_name,
                ignore=lambda directory, names: copy_ignored_names(
                    CopyPolicy.PLUGIN, candidate.root, Path(directory), names
                ),
            )
        return change

    @contextmanager
    def _staging(self, change: Change) -> Iterator[Path]:
        """A folder to prepare `change` in. It takes the place of an earlier
        change to the same plugin once it is whole."""
        with self._lock:
            self._pending.mkdir(parents=True, exist_ok=True)
            work = Path(tempfile.mkdtemp(prefix=".new-", dir=self._pending))
            try:
                yield work
                (work / _CHANGE).write_text(
                    json.dumps(
                        {name: getattr(change, name) for name in Change.__slots__}
                    ),
                    encoding="utf-8",
                )
                target = self._pending / change.plugin_id
                if target.exists():
                    shutil.rmtree(target)
                work.rename(target)
            finally:
                shutil.rmtree(work, ignore_errors=True)

    # --- carrying them out -----------------------------------------------------

    def apply_changes(self) -> list[str]:
        """Carry out what was prepared. Only while no plugin is loaded. Returns
        what went wrong; a change that failed is tried again at the next start."""
        problems: list[str] = []
        with self._lock:
            for change in self.changes():
                folder = self._pending / change.plugin_id
                try:
                    self._apply(change, folder)
                    shutil.rmtree(folder)
                except (PluginInstallError, IndexProblem, OSError) as error:
                    problem = f"{change.name or change.plugin_id}: {error}"
                    problems.append(problem)
                    LOG.error(LOG.LOG_SOURCE.BE, f"Plugin change: {problem}")
            if not problems and self._pending.is_dir():
                shutil.rmtree(self._pending, ignore_errors=True)
        return problems

    def _apply(self, change: Change, folder: Path) -> None:
        if change.kind == "remove":
            for found in declared_plugins(self.paths.plugins):
                if found.plugin_id == change.plugin_id:
                    archive_plugin(found.root)
        else:
            install(inspect_folder(folder), self.paths)
        with self.file.change() as settings:
            settings.sources.pop(change.plugin_id, None)
            if change.kind == "remove":
                settings.disabled.discard(change.plugin_id)
            elif change.repository:
                settings.sources[change.plugin_id] = Source(
                    change.repository, change.version
                )


def _state(
    offered: PluginVersion | None,
    row: InstalledRow | None,
    source: Source | None,
    repository: str,
) -> str:
    if row is not None and row.shipped:
        return "elsewhere"
    if row is not None and row.folder and source and source.repository != repository:
        return "elsewhere"
    if offered is None:
        return "unfit"
    if row is None or not row.folder:
        return "new"
    if source is None:
        return "replace"
    return "update" if is_newer(offered.version, source.version) else "current"


def _version_at(root: Path) -> str:
    try:
        return read_local_manifest(root, root / LOCAL_MANIFEST).version
    except PluginError:
        return ""


def _sha256(path: Path) -> str:
    if path.stat().st_size > MAX_PLUGIN_BYTES:
        raise PluginInstallError("The file is larger than a plugin may be")
    with open(path, "rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()
