import os
from pathlib import Path
import tempfile
import time

_REPLACE_TRIES = 10
_REPLACE_WAIT_SECONDS = 0.05


def atomic_write_text(path: Path, text: str) -> None:
    """Atomically replace a UTF-8 text file after flushing it to disk."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(
        dir=path.parent,
        prefix=f".{path.name}.",
        suffix=".tmp",
        text=True,
    )
    temp_path = Path(temp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as temp_file:
            temp_file.write(text)
            temp_file.flush()
            os.fsync(temp_file.fileno())
        _replace(temp_path, path)
    except Exception:
        temp_path.unlink(missing_ok=True)
        raise


def _replace(source: Path, target: Path) -> None:
    """Windows refuses to replace a file while anything is reading it, a
    virus scanner included, which is over in a moment."""
    for left in reversed(range(_REPLACE_TRIES)):
        try:
            source.replace(target)
            return
        except PermissionError:
            if os.name != "nt" or not left:
                raise
            time.sleep(_REPLACE_WAIT_SECONDS)
