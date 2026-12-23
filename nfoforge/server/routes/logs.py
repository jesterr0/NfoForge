"""The logs on the page, and a report to paste when something went wrong."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import PlainTextResponse

from nfoforge.config.paths import default_paths
from nfoforge.core.log_files import Redactor, log_files, read_log, report
from nfoforge.server.routes.profiles import _config

router = APIRouter(prefix="/api")


@router.get("/logs")
def listing() -> dict[str, Any]:
    folder = default_paths().logs
    return {"folder": str(folder), "files": [asdict(log) for log in log_files(folder)]}


@router.get("/logs/{name}")
def show(name: str, whole: bool = False) -> PlainTextResponse:
    """The end of a log, or all of it as a file to keep."""
    paths = default_paths()
    try:
        text = read_log(paths.logs, name, **({"limit": None} if whole else {}))
    except LookupError:
        raise HTTPException(404, "There is no such log") from None
    except OSError as error:
        raise HTTPException(409, f"The log can't be read: {error}") from None
    headers = {"Cache-Control": "no-store"}
    if whole:
        headers["Content-Disposition"] = f'attachment; filename="{name}"'
    return PlainTextResponse(Redactor(paths)(text), headers=headers)


@router.get("/profiles/{name}/report")
def make_report(request: Request, name: str) -> dict[str, str]:
    settings = request.app.state.settings
    login = "on" if request.app.state.auth.enabled else "off"
    reach = "this machine only" if settings.is_loopback else "other devices too"
    how = [f"Web UI, for {reach}, login {login}"]
    return {"text": report(_config(request, name), how)}
