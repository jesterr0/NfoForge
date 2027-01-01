"""The FastAPI app: the API under /api, the built web UI everywhere else."""

from __future__ import annotations

from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
import threading

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles

from nfoforge.config.paths import default_paths
from nfoforge.plugins.repositories import disabled_plugins
from nfoforge.plugins.store import PluginStore
from nfoforge.server.auth import ApiKey, Auth, AuthGate
from nfoforge.server.boundary import BrowserBoundary
from nfoforge.server.drafts import Drafts
from nfoforge.server.profiles import Profiles
from nfoforge.server.routes import (
    auth as auth_routes,
    browse,
    claims,
    drafts,
    jobs as jobs_routes,
    logs,
    plugins,
    profiles,
    runs,
    settings as settings_routes,
    setup,
    storage,
    system,
    templates,
    transfer,
)
from nfoforge.server.runs import Runs
from nfoforge.server.settings import ServerSettings
from nfoforge.server.updates import Updates
from nfoforge.server.watcher import Watcher
from nfoforge.version import __version__, program_name

WILDCARD_HOSTS = frozenset({"0.0.0.0", "::"})  # noqa: S104 (compared, not bound)

NOT_BUILT = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>NfoForge</title></head>
<body style="font-family: system-ui, sans-serif; max-width: 40rem; margin: 3rem auto">
<h1>NfoForge</h1>
<p>The server is running, but the web UI has not been built. In the source
checkout run:</p>
<pre>cd web
npm ci
npm run build</pre>
<p>then reload this page. The API is at <a href="/api/health">/api/health</a>.</p>
</body></html>
"""


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncGenerator[None]:
    app.state.watcher.start()
    yield
    app.state.watcher.stop()


def create_app(settings: ServerSettings) -> FastAPI:
    app = FastAPI(title=program_name, version=str(__version__), lifespan=_lifespan)
    hosts = ["localhost", "127.0.0.1", "::1", *settings.allowed_hosts]
    if settings.host not in WILDCARD_HOSTS:
        hosts.append(settings.host)
    auth = Auth(settings.data_dir, settings.port)
    # added first, so it runs after the host and origin checks
    api_key = ApiKey(settings.data_dir)
    app.add_middleware(AuthGate, auth=auth, api_key=api_key)
    app.add_middleware(BrowserBoundary, hosts=hosts, origins=settings.allowed_origins)
    app.state.auth = auth
    app.state.api_key = api_key
    app.state.settings = settings
    app.state.profiles = Profiles()
    app.state.runs = Runs()
    app.state.drafts = Drafts(app.state.runs)
    app.state.watcher = Watcher(app.state.profiles, app.state.drafts, app.state.runs)
    app.state.plugins = PluginStore(default_paths())
    app.state.plugins_off = disabled_plugins(app.state.plugins.paths)
    """Those turned off as this server started: what it goes by until the next."""
    app.state.plugin_problems = []
    """Changes to plugins that failed as this server started."""
    app.state.updates = Updates()
    app.state.updates.busy = app.state.runs.busy
    app.state.stopping = threading.Event()
    """Set as the server stops, for the streams that pages keep open to end."""
    app.state.restart = None
    """Starts NfoForge again; None where nothing can."""
    for module in (
        system,
        setup,
        auth_routes,
        jobs_routes,
        profiles,
        settings_routes,
        templates,
        plugins,
        runs,
        drafts,
        claims,
        browse,
        logs,
        storage,
        transfer,
    ):
        app.include_router(module.router)
    _mount_frontend(app, settings)
    return app


def _mount_frontend(app: FastAPI, settings: ServerSettings) -> None:
    """Serve the built web UI; any other non-API path gets index.html (the
    page's own routes)."""
    dist = settings.frontend_dir.resolve()
    index = dist / "index.html"
    built = index.is_file()
    if built and (dist / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False, response_model=None)
    def spa(path: str) -> FileResponse | HTMLResponse:
        if path.startswith("api/"):
            raise HTTPException(404)
        if not built:
            return HTMLResponse(NOT_BUILT, headers={"Cache-Control": "no-cache"})
        file = (dist / path).resolve()
        if path and file.is_file() and dist in file.parents:
            return FileResponse(file)
        # Asked for again each time (the assets it names are hashed), so a new
        # build shows on the next load instead of a cached page naming the old.
        return FileResponse(index, headers={"Cache-Control": "no-cache"})
