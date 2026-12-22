"""Replacing a file that something else is reading."""

import os
from pathlib import Path
import threading

import pytest

from nfoforge.config.persistence import atomic_write_text


@pytest.mark.skipif(os.name != "nt", reason="only Windows refuses it")
def test_a_file_being_read_is_replaced_once_it_is_free(tmp_path: Path) -> None:
    path = tmp_path / "job.json"
    atomic_write_text(path, "old")
    reader = path.open(encoding="utf-8")
    closing = threading.Timer(0.15, reader.close)
    closing.start()
    atomic_write_text(path, "new")
    closing.join()
    assert path.read_text(encoding="utf-8") == "new"
    assert [item.name for item in tmp_path.iterdir()] == ["job.json"]
