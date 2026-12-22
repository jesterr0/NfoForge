"""The desktop app's tests run in the same sandbox as the rest, and with Qt."""

from importlib.util import find_spec
from pathlib import Path
import re

from tests.conftest import (  # noqa: F401
    _clear_example_payload_analysis_caches,
    _sandbox_every_data_root,
    source_less_bundle,
)

QT_AVAILABLE = find_spec("PySide6") is not None
"""Whether the optional `gui` extra is installed."""

if QT_AVAILABLE:
    # bound here so pytest registers them for the whole suite
    from qt_fixtures import (  # noqa: F401
        _fresh_global_signals,
        _no_blocking_modals,
        qapp,
    )

_NEEDS_QT = re.compile(
    r"^\s*(?:from|import)\s+(?:PySide6|shiboken6|qtawesome|nfoforge_desktop|qt_fixtures)\b|\bqapp\b",
    re.MULTILINE,
)
"""A test file that imports Qt or the desktop app, or asks for the QApplication."""


def pytest_ignore_collect(collection_path: Path) -> bool | None:
    """Without Qt, skip every test file that needs it, rather than erroring.

    Decided by reading the file, not by a folder list: a Qt test outside
    this folder would still be found, and a Qt-free one inside it still runs.
    """
    if QT_AVAILABLE or collection_path.suffix != ".py":
        return None
    if not collection_path.name.startswith("test_"):
        return None
    source = collection_path.read_text(encoding="utf-8", errors="replace")
    return True if _NEEDS_QT.search(source) else None
