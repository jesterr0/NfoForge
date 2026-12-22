from collections.abc import Callable
import os
from pathlib import Path
import tempfile
import time

_BUSY_TRIES = 10
_BUSY_WAIT_SECONDS = 0.05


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
        _once_free(lambda: temp_path.replace(path))
    except Exception:
        temp_path.unlink(missing_ok=True)
        raise


def read_text(path: Path) -> str:
    """Read a UTF-8 text file that `atomic_write_text` may be replacing."""
    return _once_free(lambda: path.read_text(encoding="utf-8"))


def _once_free[T](act: Callable[[], T]) -> T:
    """Windows refuses to replace a file while anything reads it (a virus
    scanner included), and to read one being replaced. Either is over in a
    moment."""
    for left in reversed(range(_BUSY_TRIES)):
        try:
            return act()
        except PermissionError:
            if os.name != "nt" or not left:
                raise
            time.sleep(_BUSY_WAIT_SECONDS)
    raise AssertionError  # the last try returns or raises
