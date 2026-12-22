"""Choosing a path on the server: the web UI's file browser.

The release, its source and its script are on the server, not on the computer
the page is open on, so they are picked from the server's folders. Read-only:
names, kinds and sizes, never a file's contents. As open as the rest of the
API: the optional login is what guards it.
"""

from __future__ import annotations

import os
from pathlib import Path
import string
import sys
from typing import Any

from fastapi import APIRouter, HTTPException

router = APIRouter(prefix="/api")


def _roots() -> list[dict[str, Any]]:
    """Where browsing starts: the drives on Windows, `/` elsewhere."""
    if sys.platform == "win32":
        drives = [f"{letter}:\\" for letter in string.ascii_uppercase]
        return [
            {"name": drive, "path": drive, "dir": True, "size": None}
            for drive in drives
            if os.path.exists(drive)
        ]
    return [{"name": "/", "path": "/", "dir": True, "size": None}]


@router.get("/browse")
def browse(path: str = "") -> dict[str, Any]:
    """The folders and files in `path`, folders first; the roots without one.
    A file's path shows the folder it is in."""
    text = path.strip().strip("\"'")
    if not text:
        return {
            "path": "",
            "parent": None,
            "entries": _roots(),
            "home": str(Path.home()),
        }
    folder = Path(text).expanduser()
    if folder.is_file():
        folder = folder.parent
    try:
        folder = folder.resolve()
        items = list(os.scandir(folder))
    except FileNotFoundError:
        raise HTTPException(404, f"No folder {text}") from None
    except OSError as error:
        raise HTTPException(
            403, f"Can't read {text}: {error.strerror or error}"
        ) from None
    entries: list[dict[str, Any]] = []
    for item in items:
        if item.name.startswith("."):
            continue
        try:
            is_dir = item.is_dir()
            size = None if is_dir else item.stat().st_size
        except OSError:
            continue
        entries.append(
            {"name": item.name, "path": item.path, "dir": is_dir, "size": size}
        )
    entries.sort(key=lambda entry: (not entry["dir"], entry["name"].lower()))
    parent = folder.parent
    return {
        "path": str(folder),
        # at a root, up goes to the list of roots
        "parent": str(parent) if parent != folder else "",
        "entries": entries,
        "home": str(Path.home()),
    }
