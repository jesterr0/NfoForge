"""`nfoforge config edit`: open a profile in the user's own editor, and make
sure it still loads afterwards.

The way `crontab -e` and `visudo` work: the file is backed up first, opened in
``$VISUAL`` or ``$EDITOR``, and loaded again when the editor closes. A profile
that no longer loads is never left behind silently: the user edits it again,
puts the backup back, or keeps it knowing it is broken.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
from typing import TextIO

from nfoforge.cli.app import PROGRAM, CliError

# tried in order when neither $VISUAL nor $EDITOR is set
_FALLBACK_EDITORS = ("nano", "vim", "vi")


def find_editor(
    environ: Mapping[str, str],
    windows: bool = sys.platform == "win32",
    which: Callable[[str], str | None] = shutil.which,
) -> list[str]:
    """The command that opens a file for editing, without the file.

    ``$VISUAL``, then ``$EDITOR``, may carry arguments (``code --wait``).
    Without either, Notepad on Windows, else the first of nano, vim and vi
    that is installed.
    """
    for name in ("VISUAL", "EDITOR"):
        if command := environ.get(name, "").strip():
            parts = shlex.split(command, posix=not windows)
            # Windows splitting keeps the quotes around a path with spaces
            return [part.strip('"') for part in parts] if windows else parts
    if windows:
        return ["notepad"]
    for editor in _FALLBACK_EDITORS:
        if which(editor):
            return [editor]
    raise CliError(
        f"No editor found. Set EDITOR, e.g.: EDITOR=nano {PROGRAM} config edit"
    )


class AfterEdit(StrEnum):
    """What to do with a profile that no longer loads."""

    EDIT = "e"
    RESTORE = "r"
    KEEP = "k"


@dataclass(slots=True)
class EditOutcome:
    changed: bool
    loads: bool
    backup: Path | None
    """The copy taken before editing, when the profile changed."""


def run_editor(command: Sequence[str], path: Path) -> None:
    """Open `path` with `command` and wait for it to close."""
    try:
        subprocess.run([*command, str(path)], check=False)  # noqa: S603 - the user's own editor
    except OSError as error:
        raise CliError(
            f"Could not start the editor {command[0]!r}: {error}. "
            "Set VISUAL or EDITOR to another one."
        ) from error


def edit_profile(
    path: Path,
    open_editor: Callable[[Path], None],
    load_problem: Callable[[], str | None],
    backup: Callable[[bytes], Path],
    ask: Callable[[str], str],
    out: TextIO,
) -> EditOutcome:
    """Edit the profile at `path` until it loads or the user settles it.

    `load_problem` loads the profile as a run would and says why it fails, or
    None when it loads. `backup` keeps the original's bytes somewhere safe and
    returns where. `ask` shows a prompt and returns the reply as read: "" once
    input is closed, which restores the original.
    """
    original = path.read_bytes()
    open_editor(path)
    if path.read_bytes() == original:
        if (problem := load_problem()) is not None:
            out.write(f"No changes, and the profile does not load: {problem}\n")
            return EditOutcome(changed=False, loads=False, backup=None)
        out.write("No changes.\n")
        return EditOutcome(changed=False, loads=True, backup=None)

    # kept only once there is something to keep it from
    copy = backup(original)

    while (problem := load_problem()) is not None:
        out.write(f"The profile no longer loads: {problem}\n")
        reply = ""
        while reply not in set(AfterEdit):
            raw = ask("[e]dit again, [r]estore the original, or [k]eep it as it is? ")
            # input closed (Ctrl+D, or nothing left to read): the safe answer
            reply = raw.strip().lower()[:1] if raw else AfterEdit.RESTORE
        if reply == AfterEdit.RESTORE:
            path.write_bytes(original)
            out.write("Restored the original.\n")
            return EditOutcome(changed=False, loads=True, backup=copy)
        if reply == AfterEdit.KEEP:
            out.write(
                f"Kept. Nothing will run with this profile until it is fixed; "
                f"the original is at {copy}\n"
            )
            return EditOutcome(changed=True, loads=False, backup=copy)
        open_editor(path)

    out.write(f"Saved. The original is at {copy}\n")
    return EditOutcome(changed=True, loads=True, backup=copy)
