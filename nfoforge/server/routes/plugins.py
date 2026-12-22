"""The plugins in the data folder and the repositories they come from. What a
profile does with them is `routes/profiles.py`'s.

A plugin is code that runs as NfoForge, so changing them asks for more than
looking does: this machine's own browser, or a login.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict
from pathlib import Path
import tempfile
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel

from nfoforge.config.paths import dev_plugin_dirs
from nfoforge.plugins.index import IndexProblem
from nfoforge.plugins.install import MAX_PLUGIN_BYTES, PluginInstallError
from nfoforge.plugins.repositories import as_public
from nfoforge.plugins.store import CatalogRow, PluginStore
from nfoforge.server.auth import FORWARDED, client_ip
from nfoforge.server.profiles import ProfileNotFound, ProfileUnavailable

router = APIRouter(prefix="/api")

NOT_FROM_HERE = (
    "Plugins are code that runs as NfoForge. To change them from another device, "
    "set a login first (Settings > Login)"
)


def may_change(request: Request) -> bool:
    """AuthGate has already asked for the login where one is set."""
    if request.app.state.auth.enabled:
        return True
    ip = client_ip(request)
    # through a proxy on this machine, anybody looks like this machine
    proxied = any(name in request.headers for name in FORWARDED)
    return ip is not None and ip.is_loopback and not proxied


def _changing(request: Request) -> None:
    if not may_change(request):
        raise HTTPException(403, NOT_FROM_HERE)


Changing = Depends(_changing)


def _store(request: Request) -> PluginStore:
    return request.app.state.plugins


Store = Annotated[PluginStore, Depends(_store)]


@contextmanager
def _refusals() -> Iterator[None]:
    try:
        yield
    except (IndexProblem, PluginInstallError) as error:
        raise HTTPException(409, str(error)) from None
    except OSError as error:
        raise HTTPException(500, f"The plugins folder: {error}") from None


def _installed(request: Request, store: PluginStore) -> dict[str, Any]:
    with _refusals():
        rows = store.installed()
    return {
        "plugins": [asdict(row) for row in rows],
        "problems": request.app.state.plugin_problems,
        "may_change": may_change(request),
        "dev_folders": [str(path) for path in dev_plugin_dirs()],
        "can_restart": request.app.state.restart is not None,
        # turned on or off since this server loaded them
        "restart_needed": any(row.change for row in rows)
        or {row.plugin_id for row in rows if not row.enabled}
        != request.app.state.plugins_off,
    }


def _catalog_row(row: CatalogRow) -> dict[str, Any]:
    version = row.version
    return {
        "id": row.plugin.plugin_id,
        "name": row.plugin.name,
        "summary": row.plugin.summary,
        "author": row.plugin.author,
        "homepage": row.plugin.homepage,
        "repository": row.repository,
        "repository_name": row.repository_name,
        "version": version.version if version else None,
        "date": version.date if version else "",
        "changes": version.changes if version else "",
        "newer": row.newer,
        "installed": row.installed,
        "state": row.state,
    }


@router.get("/plugins")
def installed(request: Request, store: Store) -> dict[str, Any]:
    return _installed(request, store)


@router.get("/plugins/catalog")
def catalog(store: Store, fresh: bool = False) -> dict[str, Any]:
    """What the repositories have. Reads them, unless that was just done."""
    with _refusals():
        reads, rows = store.catalog(fresh=fresh)
    return {
        "repositories": [as_public(read) for read in reads],
        "plugins": [_catalog_row(row) for row in rows],
    }


@router.get("/plugins/updates")
def updates(request: Request, store: Store, profile: str = "") -> list[dict[str, Any]]:
    """The plugins with a newer version, for the page's notice. Reads the
    repositories at most once a day, and only when `profile` looks for new
    versions."""
    try:
        loaded = request.app.state.profiles.load(profile)
    except (ProfileNotFound, ProfileUnavailable):
        return []
    if not loaded.settings.general.check_for_updates:
        return []
    with _refusals():
        return [_catalog_row(row) for row in store.updates()]


class Wanted(BaseModel):
    repository: str
    id: str
    version: str


@router.post("/plugins/install", dependencies=[Changing])
def install(request: Request, store: Store, wanted: Wanted) -> dict[str, Any]:
    with _refusals():
        store.install_from_catalog(wanted.repository, wanted.id, wanted.version)
    return _installed(request, store)


@router.post("/plugins/zip", dependencies=[Changing])
async def install_zip(
    request: Request, store: Store, sha256: str = ""
) -> dict[str, Any]:
    """The request's body is the ZIP. Says what is in it; with the `sha256`
    that gave, installs it."""
    with tempfile.TemporaryDirectory(prefix="nfoforge-upload-") as folder:
        archive = Path(folder) / "plugin.zip"
        size = 0
        with open(archive, "wb") as sink:
            async for chunk in request.stream():
                size += len(chunk)
                if size > MAX_PLUGIN_BYTES:
                    raise HTTPException(413, "The file is larger than a plugin may be")
                sink.write(chunk)
        with _refusals():
            if not sha256:
                return asdict(await asyncio.to_thread(store.inspect_zip, archive))
            await asyncio.to_thread(store.install_zip, archive, sha256)
    return await asyncio.to_thread(_installed, request, store)


class Enabled(BaseModel):
    enabled: bool


@router.put("/plugins/installed/{plugin_id}", dependencies=[Changing])
def enable(
    request: Request, store: Store, plugin_id: str, body: Enabled
) -> dict[str, Any]:
    with _refusals():
        store.enable(plugin_id, body.enabled)
    return _installed(request, store)


@router.delete("/plugins/installed/{plugin_id}", dependencies=[Changing])
def remove(request: Request, store: Store, plugin_id: str) -> dict[str, Any]:
    with _refusals():
        store.remove(plugin_id)
    return _installed(request, store)


@router.delete("/plugins/changes/{plugin_id}", dependencies=[Changing])
def take_back(request: Request, store: Store, plugin_id: str) -> dict[str, Any]:
    with _refusals():
        store.take_back(plugin_id)
    return _installed(request, store)


class Added(BaseModel):
    url: str
    token: str = ""


@router.post("/plugins/repositories", dependencies=[Changing])
def add_repository(store: Store, body: Added) -> dict[str, Any]:
    with _refusals():
        store.repositories.add(body.url, body.token)
    return catalog(store)


@router.delete("/plugins/repositories", dependencies=[Changing])
def remove_repository(store: Store, url: str) -> dict[str, Any]:
    with _refusals():
        store.repositories.remove(url)
    return catalog(store)


@router.post("/restart", dependencies=[Changing])
def restart(request: Request) -> dict[str, Any]:
    """Start NfoForge again, for what only a start does."""
    state = request.app.state
    if state.restart is None:
        raise HTTPException(409, "Restart NfoForge where it was started")
    if state.runs.busy():
        raise HTTPException(409, "A release is being uploaded; restart once it is done")
    state.restart()
    return {"restarting": True}
