"""What the command renamed, so that it can be put back."""

from __future__ import annotations

from datetime import datetime
import json
import os
from pathlib import Path
import sys
from typing import Any

from nfotokens.errors import NfoTokensError
from nfotokens.rename_files import RenamePlan

KEPT = 50


def history_file() -> Path:
    if given := os.environ.get("NFOTOKENS_HISTORY"):
        return Path(given)
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData/Local")
    else:
        base = Path(os.environ.get("XDG_STATE_HOME") or Path.home() / ".local/state")
    return base / "nfotokens" / "renames.json"


def _read() -> list[dict[str, Any]]:
    path = history_file()
    try:
        entries = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    except (OSError, ValueError) as error:
        raise NfoTokensError(f"Cannot read {path}: {error}") from error
    if not isinstance(entries, list):
        raise NfoTokensError(f"{path} is not a history of renames")
    return entries


def _write(entries: list[dict[str, Any]]) -> None:
    path = history_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    part.write_text(json.dumps(entries[-KEPT:], indent=1), encoding="utf-8")
    part.replace(path)


def record(plan: RenamePlan) -> None:
    def text(paths: dict[Path, Path]) -> dict[str, str]:
        return {str(old.absolute()): str(new.absolute()) for old, new in paths.items()}

    entry = {
        "when": datetime.now().isoformat(timespec="seconds"),
        "files": text(plan.file_targets),
        "folders": text(plan.directory_targets),
    }
    _write([*_read(), entry])


def last() -> RenamePlan | None:
    """The plan that puts the last rename back, or None when there is none."""
    entries = _read()
    if not entries:
        return None
    entry = entries[-1]
    return RenamePlan(
        file_targets={Path(new): Path(old) for old, new in entry["files"].items()},
        directory_targets={
            Path(new): Path(old) for old, new in entry["folders"].items()
        },
        input_path=None,
    )


def forget_last() -> None:
    _write(_read()[:-1])
