"""The server itself: whether it is up, which NfoForge it is, and a newer one."""

from __future__ import annotations

import secrets
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from nfoforge.server.profiles import ProfileNotFound, ProfileUnavailable
from nfoforge.server.routes.plugins import Changing, may_change
from nfoforge.server.updates import UpdateError, as_public
from nfoforge.version import __version__, program_name

router = APIRouter(prefix="/api")

_STARTED = secrets.token_hex(4)
"""Tells a page that asked for a restart that this is the next one."""


@router.get("/health")
def health() -> dict[str, Any]:
    """Open without a login: Docker's health check and the page's first call."""
    return {
        "status": "ok",
        "name": program_name,
        "version": str(__version__),
        "started": _STARTED,
    }


@router.get("/update")
def update(request: Request, profile: str = "") -> dict[str, Any]:
    """The latest release if it is newer, and how far installing it is. Asks
    GitHub only when `profile` looks for new versions."""
    state = request.app.state
    try:
        look = state.profiles.load(profile).settings.general.check_for_updates
    except (ProfileNotFound, ProfileUnavailable):
        look = False
    return as_public(state.updates, wanted=look, may_change=may_change(request))


class Wanted(BaseModel):
    version: str


@router.post("/update/install", dependencies=[Changing])
def install_update(request: Request, body: Wanted) -> dict[str, Any]:
    """Replace this NfoForge with the version its page showed."""
    updates = request.app.state.updates
    try:
        updates.install(body.version)
    except UpdateError as error:
        raise HTTPException(409, str(error)) from None
    return as_public(updates, wanted=True, may_change=True)
