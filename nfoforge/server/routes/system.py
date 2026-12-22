"""The server itself: whether it is up, and which NfoForge it is."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from nfoforge.version import __version__, program_name

router = APIRouter(prefix="/api")


@router.get("/health")
def health() -> dict[str, Any]:
    """Open without a login: Docker's health check and the page's first call."""
    return {"status": "ok", "name": program_name, "version": str(__version__)}
