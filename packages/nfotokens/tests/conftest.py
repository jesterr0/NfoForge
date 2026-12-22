from collections.abc import Callable
from pathlib import Path
import shutil

import pytest

SAMPLE = Path(__file__).parent / "fixtures" / "sample.mkv"
"""A frame or two of black in 1080p H.264, with silence in AC-3 5.1."""


@pytest.fixture
def make(tmp_path: Path) -> Callable[..., Path]:
    """A video of the given name; anything that is no video is a text file."""

    def make(name: str) -> Path:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.suffix == ".mkv":
            shutil.copy(SAMPLE, path)
        else:
            path.write_text("text", encoding="utf-8")
        return path

    return make


@pytest.fixture(autouse=True)
def own_history(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "state" / "renames.json"
    monkeypatch.setenv("NFOTOKENS_HISTORY", str(path))
    monkeypatch.delenv("TMDB_API_KEY", raising=False)
    return path
