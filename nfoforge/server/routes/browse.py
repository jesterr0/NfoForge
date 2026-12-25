"""Choosing a path on the server: the web UI's file browser.

The release, its source and its script are on the server, not on the computer
the page is open on, so they are picked from the server's folders. Read-only:
names, kinds, dates and sizes, never a file's contents but for the encoder's
statistics in a log that is picked. As open as the rest of the
API: the optional login is what guards it.

The folders last picked from and those pinned are kept in the data folder, so
every browser has the same.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import string
import sys
import threading
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from nfoforge.backend.utils.encode_log import EncodeLogError, read_encode_log
from nfoforge.config.persistence import atomic_write_text

router = APIRouter(prefix="/api")

FOLDERS_NAME = "folders.json"
MAX_RECENT = 10
_folders_lock = threading.Lock()


class FolderBody(BaseModel):
    path: str


class PinBody(FolderBody):
    pinned: bool


def _read_folders(request: Request) -> dict[str, list[str]]:
    try:
        saved = json.loads(_folders_file(request).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        saved = None
    folders: dict[str, list[str]] = {}
    for key in ("recent", "pinned"):
        paths = saved.get(key) if isinstance(saved, dict) else None
        folders[key] = (
            [path for path in paths if isinstance(path, str)]
            if isinstance(paths, list)
            else []
        )
    return folders


def _folders_file(request: Request) -> Path:
    return request.app.state.settings.data_dir / FOLDERS_NAME


def _without(paths: list[str], path: str) -> list[str]:
    return [one for one in paths if os.path.normcase(one) != os.path.normcase(path)]


def _existing(path: str) -> str:
    folder = Path(path)
    if not folder.is_absolute() or not folder.is_dir():
        raise HTTPException(404, f"No folder {path}")
    return str(folder)


def _save_folders(request: Request, folders: dict[str, list[str]]) -> None:
    try:
        atomic_write_text(_folders_file(request), json.dumps(folders, indent=2))
    except OSError as error:
        raise HTTPException(500, f"Could not save the folders: {error}") from None


@router.get("/folders")
def folders(request: Request) -> dict[str, list[str]]:
    """Those last picked from, newest first, and those pinned. One can be gone:
    looking for each would wait for a share that is off."""
    return _read_folders(request)


@router.post("/folders/recent")
def used_folder(request: Request, body: FolderBody) -> dict[str, list[str]]:
    path = _existing(body.path)
    with _folders_lock:
        saved = _read_folders(request)
        saved["recent"] = [path, *_without(saved["recent"], path)][:MAX_RECENT]
        _save_folders(request, saved)
    return saved


@router.put("/folders/pinned")
def pin_folder(request: Request, body: PinBody) -> dict[str, list[str]]:
    # one that is gone can still be unpinned
    path = _existing(body.path) if body.pinned else body.path
    with _folders_lock:
        saved = _read_folders(request)
        kept = _without(saved["pinned"], path)
        saved["pinned"] = [*kept, path] if body.pinned else kept
        _save_folders(request, saved)
    return saved


def _roots() -> list[dict[str, Any]]:
    """Where browsing starts: the drives on Windows, `/` elsewhere."""
    if sys.platform == "win32":
        drives = [f"{letter}:\\" for letter in string.ascii_uppercase]
        return [
            {"name": drive, "path": drive, "dir": True, "size": None, "modified": None}
            for drive in drives
            if os.path.exists(drive)
        ]
    return [{"name": "/", "path": "/", "dir": True, "size": None, "modified": None}]


@router.get("/encode-log")
def encode_log(path: str) -> dict[str, str]:
    """The encoder's statistics in a log or a VideoForge record, and nothing else
    of the file."""
    text = path.strip().strip("\"'")
    if not text:
        raise HTTPException(422, "Choose a log")
    try:
        return {"log": read_encode_log(Path(text).expanduser())}
    except EncodeLogError as error:
        raise HTTPException(422, f"{error}.") from None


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
        except OSError:
            continue
        try:
            stat = item.stat()
        except OSError:
            # a folder that can't be looked at is still a folder
            if not is_dir:
                continue
            stat = None
        entries.append(
            {
                "name": item.name,
                "path": item.path,
                "dir": is_dir,
                "size": None if is_dir or stat is None else stat.st_size,
                "modified": stat.st_mtime if stat else None,
            }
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
